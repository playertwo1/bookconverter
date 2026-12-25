"""Pure non-Tk command building, artifact cleanup, and Google Drive upload helpers."""

from dataclasses import dataclass, field
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import time

from book_maker import pdf_epub_job as pej
from book_maker.pdf_epub_job import (
    redact_command as redact_command,
    redact_proxy_url as redact_proxy_url,
)
from book_maker.gui_state import (
    BASE_DIR,
    ENGINE_MODELS,
    PARALLEL_WORKERS_DEFAULT,
    PROVIDER_DEFAULT_LABEL,
    SOURCE_LANG_DEFAULT,
    checkpoint_path_for,
    clamp_test_num,
    engine_capabilities,
    normalize_context_mode,
    resolve_context_mode_for_engine,
    resolve_prompt_arg,
    validate_api_base_url,
    validate_html_tag_csv,
    validate_parallel_workers,
    validate_proxy_url,
    validate_source_lang,
    validate_temperature,
    validate_translation_color,
    validate_translation_style,
)

GDRIVE_FOLDER_ID_ENV = "BOOKCONVERTER_GDRIVE_FOLDER_ID"
GDRIVE_BIN_ENV = "BOOKCONVERTER_GDRIVE_BIN"
GDRIVE_FOLDER_ID = ""
GDRIVE_UPLOAD_TIMEOUT = 300


def _open_file_in_os(path):
    """Abre um arquivo no aplicativo padrao do sistema operacional."""
    norm = os.path.normpath(path)
    if hasattr(os, "startfile"):
        os.startfile(norm)
    elif sys.platform == "darwin":
        subprocess.run(["open", norm], check=False)
    else:
        subprocess.run(["xdg-open", norm], check=False)


def _open_folder_in_os(path):
    """Abre a pasta do arquivo (selecionando o item no Windows Explorer)."""
    norm = os.path.normpath(path)
    if sys.platform.startswith("win"):
        if os.path.exists(norm):
            subprocess.run(["explorer", f"/select,{norm}"], check=False)
        else:
            subprocess.run(["explorer", os.path.dirname(norm)], check=False)
    elif sys.platform == "darwin":
        subprocess.run(["open", "-R", norm], check=False)
    else:
        folder = norm if os.path.isdir(norm) else os.path.dirname(norm)
        subprocess.run(["xdg-open", folder], check=False)


def find_python(base_dir=None):
    """Prefer console python in local .venv; pythonw.exe cannot capture output."""
    root = base_dir or BASE_DIR
    for cand in (
        os.path.join(root, ".venv", "Scripts", "python.exe"),
        os.path.join(root, ".venv", "bin", "python"),
    ):
        if os.path.exists(cand):
            return cand
    exe = sys.executable
    if os.path.basename(exe).lower() == "pythonw.exe":
        console = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.exists(console):
            return console
    return exe


def _is_engine_preset_model(model_name):
    """Retorna True se o modelo pertence a alguma lista padrao de ENGINE_MODELS."""
    return any(model_name in models for models in ENGINE_MODELS.values())


def build_translate_command(
    python_exe,
    book_path,
    engine,
    lang,
    api_key=None,
    test_mode=False,
    single_mode=False,
    has_checkpoint=False,
    resume_wanted=True,
    model=None,
    effort=None,
    optimize_batches=True,
    parallel_workers=None,
    test_num=None,
    glossary_path=None,
    glossary_auto=False,
    prompt_arg=None,
    batch_api=False,
    api_base=None,
    proxy=None,
    provider=None,
    translation_color=None,
    translation_style=None,
    only_filelist=None,
    exclude_filelist=None,
    translate_tags=None,
    exclude_translate_tags=None,
    context_mode=None,
    source_lang=None,
    temperature=None,
    base_dir=None,
):
    """Monta a linha de comando do make_book.py para um unico livro.

    Funcao pura (sem Tk) para ser testada isoladamente: dado o motor
    escolhido na combobox, o idioma e as flags, retorna a lista de
    argumentos exatamente como seria passada ao subprocess.Popen.
    """
    root = base_dir or BASE_DIR
    cmd = [
        python_exe,
        os.path.join(root, "make_book.py"),
        "--book_name",
        book_path,
        "--language",
        lang or "pt-br",
    ]

    use_resume = has_checkpoint and resume_wanted
    caps = engine_capabilities(engine)
    ext = os.path.splitext(book_path)[1].lower()

    key_value = str(api_key or "").strip()
    cleaned_model = str(model or "").strip()

    cleaned_provider = str(provider or "").strip()
    if cleaned_provider == PROVIDER_DEFAULT_LABEL:
        cleaned_provider = ""

    if cleaned_provider:
        if key_value:
            cmd.extend(["--key", key_value])
        if cleaned_model and not _is_engine_preset_model(cleaned_model):
            cmd.extend(["--model", cleaned_model])
    else:
        if "Codex" in engine:
            cmd.extend(["--api_format", "codex"])
        elif "Gemini" in engine:
            cmd.extend(["--api_format", "gemini"])
            if key_value:
                cmd.extend(["--key", key_value])
        elif "Grátis" in engine or "Gratis" in engine:
            cmd.extend(["--api_format", "google"])
        elif "OpenAI" in engine:
            cmd.extend(["--api_format", "openai"])
            if key_value:
                cmd.extend(["--key", key_value])
        elif "Claude" in engine:
            cmd.extend(["--api_format", "anthropic"])
            if key_value:
                cmd.extend(["--key", key_value])
            if not cleaned_model:
                cleaned_model = "claude-sonnet-5"

        if cleaned_model and not ("Grátis" in engine or "Gratis" in engine):
            cmd.extend(["--model", cleaned_model])

    cleaned_api_base, api_base_err = validate_api_base_url(api_base)
    if api_base_err:
        raise ValueError(api_base_err)
    if cleaned_api_base:
        cmd.extend(["--api_base", cleaned_api_base])

    cleaned_proxy, proxy_err = validate_proxy_url(proxy)
    if proxy_err:
        raise ValueError(proxy_err)
    if cleaned_proxy:
        cmd.extend(["--proxy", cleaned_proxy])

    if cleaned_provider:
        cmd.extend(["--provider", cleaned_provider])

    cleaned_color, color_err = validate_translation_color(translation_color)
    if color_err:
        raise ValueError(color_err)
    if cleaned_color:
        cmd.extend(["--translation_color", cleaned_color])

    cleaned_style, style_err = validate_translation_style(translation_style)
    if style_err:
        raise ValueError(style_err)
    if cleaned_style:
        cmd.extend(["--translation_style", cleaned_style])

    cleaned_source_lang, source_lang_err = validate_source_lang(source_lang)
    if source_lang_err:
        raise ValueError(source_lang_err)
    if cleaned_source_lang and cleaned_source_lang != SOURCE_LANG_DEFAULT:
        cmd.extend(["--source_lang", cleaned_source_lang])

    cleaned_temp, temp_err = validate_temperature(temperature)
    if temp_err:
        raise ValueError(temp_err)
    if cleaned_temp and caps["temperature"]:
        cmd.extend(["--temperature", cleaned_temp])

    if effort and ("none" in effort.lower() or "no-thinking" in effort.lower()):
        if any(x in engine for x in ("OpenAI", "Claude")):
            cmd.append("--no-thinking")
        elif "Codex" in engine:
            cmd.extend(["--effort", "low"])
    elif (
        effort
        and effort != "(Padrão)"
        and any(x in engine for x in ("Codex", "OpenAI"))
    ):
        cmd.extend(["--effort", effort])

    glossary_val = str(glossary_path or "").strip()
    if glossary_val and caps["glossary"]:
        cmd.extend(["--glossary", glossary_val])
    if glossary_auto and caps["glossary_auto"]:
        cmd.extend(["--glossary-auto", "on"])

    resolved_prompt = resolve_prompt_arg(prompt_arg, base_dir=root)
    if resolved_prompt and caps["prompt"]:
        cmd.extend(["--prompt", resolved_prompt])

    use_batch_api = bool(
        batch_api and caps["batch_api"] and not test_mode and ext in (".epub", ".md")
    )
    if use_batch_api:
        cmd.append("--batch-api")

    cleaned_translate_tags, translate_tags_err = validate_html_tag_csv(translate_tags)
    if translate_tags_err:
        raise ValueError(translate_tags_err)
    cleaned_exclude_tags, exclude_tags_err = validate_html_tag_csv(
        exclude_translate_tags
    )
    if exclude_tags_err:
        raise ValueError(exclude_tags_err)

    if ext == ".epub":
        only_csv = _normalize_csv_arg(only_filelist)
        if only_csv:
            cmd.extend(["--only_filelist", only_csv])
        exclude_csv = _normalize_csv_arg(exclude_filelist)
        if exclude_csv:
            cmd.extend(["--exclude_filelist", exclude_csv])
        if cleaned_translate_tags:
            cmd.extend(["--translate-tags", cleaned_translate_tags])
        if cleaned_exclude_tags:
            cmd.extend(["--exclude-translate-tags", cleaned_exclude_tags])

    resolved_ctx = (
        "" if use_batch_api else resolve_context_mode_for_engine(engine, context_mode)
    )
    if resolved_ctx:
        cmd.extend(["--use_context", resolved_ctx])

    if use_resume:
        cmd.append("--resume")
    elif test_mode:
        cmd.append("--test")
        if test_num is not None:
            cmd.extend(["--test_num", str(clamp_test_num(test_num))])

    if single_mode:
        cmd.append("--single_translate")

    resolved_workers = PARALLEL_WORKERS_DEFAULT
    if parallel_workers is not None:
        parsed_workers, workers_err = validate_parallel_workers(parallel_workers)
        if workers_err:
            raise ValueError(workers_err)
        resolved_workers = parsed_workers

    if optimize_batches and not test_mode:
        is_llm = any(x in engine for x in ("Codex", "OpenAI", "Gemini", "Claude"))
        is_parallel_api = (
            caps["parallel_workers"] and not use_batch_api and resolved_ctx != "session"
        )
        if is_llm:
            if ext == ".epub":
                cmd.extend(["--max-batch-units", "32"])
                if "Codex" in engine:
                    cmd.extend(["--accumulated_num", "2400"])
                elif is_parallel_api:
                    cmd.extend(["--parallel-workers", str(resolved_workers)])
            elif ext == ".md":
                cmd.extend(["--batch_size", "20"])
                if is_parallel_api:
                    cmd.extend(["--parallel-workers", str(resolved_workers)])
            elif ext in (".txt", ".pdf"):
                cmd.extend(["--batch_size", "20"])

    return cmd


_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_PLAN_HEADER_RE = re.compile(
    r"Translation plan:\s*(\d+)\s+documents?,\s*(\d+)\s+chars,\s*coverage\s+([\d.]+)%",
    re.IGNORECASE,
)
_PLAN_SKIPPED_RE = re.compile(r"skipped characters:\s*(.+)", re.IGNORECASE)
_PLAN_BATCHES_RE = re.compile(
    r"batches:\s*(\d+)\s+unit\(s\)\s+in\s+(\d+)\s+request\(s\)(?:\s*\((.+)\))?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PlanDryRunSummary:
    """Resumo estruturado da saida do CLI --plan-dry-run."""

    raw_output: str
    documents: int | None = None
    total_chars: int | None = None
    coverage_pct: float | None = None
    skipped_summary: str = ""
    skipped_totals: dict[str, int] = field(default_factory=dict)
    batched_units: int | None = None
    estimated_requests: int | None = None
    batch_limit: str = ""
    fixed_layout_warning: str = ""
    plan_table: str = ""


def _normalize_csv_arg(value):
    if value is None:
        return ""
    if isinstance(value, str):
        parts = [part.strip() for part in value.split(",") if part.strip()]
    else:
        parts = [str(part).strip() for part in value if str(part).strip()]
    return ",".join(parts)


def build_plan_dry_run_command(
    python_exe,
    book_path,
    engine="",
    lang="pt-br",
    model=None,
    prompt_arg=None,
    batch_api=False,
    optimize_batches=True,
    only_filelist=None,
    exclude_filelist=None,
    translate_tags=None,
    exclude_translate_tags=None,
    context_mode=None,
    source_lang=None,
    accumulated_num=None,
    max_batch_units=None,
    poetry_group_size=None,
    base_dir=None,
):
    """Monta a linha de comando sem custo (--plan-dry-run) para um EPUB.

    Nunca inclui credenciais (--key) e repassa filtros, tags excluidas, modo
    de contexto e configuracoes de lote da GUI.
    """
    root = base_dir or BASE_DIR
    cmd = [
        python_exe,
        os.path.join(root, "make_book.py"),
        "--book_name",
        book_path,
        "--plan-dry-run",
        "--language",
        lang or "pt-br",
    ]

    eng = str(engine or "")
    caps = engine_capabilities(eng)
    ext = os.path.splitext(str(book_path or ""))[1].lower()
    resolved_model = str(model or "").strip()

    if "Codex" in eng:
        cmd.extend(["--api_format", "codex"])
    elif "Gemini" in eng:
        cmd.extend(["--api_format", "gemini"])
    elif "Gr\u00e1tis" in eng or "Gratis" in eng:
        cmd.extend(["--api_format", "google"])
    elif "OpenAI" in eng:
        cmd.extend(["--api_format", "openai"])
    elif "Claude" in eng:
        cmd.extend(["--api_format", "anthropic"])
        if not resolved_model:
            resolved_model = "claude-sonnet-5"

    if resolved_model and not ("Gr\u00e1tis" in eng or "Gratis" in eng):
        cmd.extend(["--model", resolved_model])

    cleaned_source_lang, source_lang_err = validate_source_lang(source_lang)
    if source_lang_err:
        raise ValueError(source_lang_err)
    if cleaned_source_lang and cleaned_source_lang != SOURCE_LANG_DEFAULT:
        cmd.extend(["--source_lang", cleaned_source_lang])

    resolved_prompt = resolve_prompt_arg(prompt_arg, base_dir=root)
    if resolved_prompt and caps["prompt"]:
        cmd.extend(["--prompt", resolved_prompt])

    use_batch_api = bool(batch_api and caps["batch_api"] and ext == ".epub")
    if use_batch_api:
        cmd.append("--batch-api")

    only_csv = _normalize_csv_arg(only_filelist)
    if only_csv:
        cmd.extend(["--only_filelist", only_csv])

    exclude_csv = _normalize_csv_arg(exclude_filelist)
    if exclude_csv:
        cmd.extend(["--exclude_filelist", exclude_csv])

    cleaned_translate_tags, translate_tags_err = validate_html_tag_csv(translate_tags)
    if translate_tags_err:
        raise ValueError(translate_tags_err)
    cleaned_exclude_tags, exclude_tags_err = validate_html_tag_csv(
        exclude_translate_tags
    )
    if exclude_tags_err:
        raise ValueError(exclude_tags_err)

    if ext == ".epub":
        if cleaned_translate_tags:
            cmd.extend(["--translate-tags", cleaned_translate_tags])
        if cleaned_exclude_tags:
            cmd.extend(["--exclude-translate-tags", cleaned_exclude_tags])

    if use_batch_api:
        ctx = ""
    elif eng.strip():
        ctx = resolve_context_mode_for_engine(eng, context_mode)
    else:
        ctx = normalize_context_mode(context_mode)
    if ctx:
        cmd.extend(["--use_context", ctx])

    if poetry_group_size is not None and str(poetry_group_size).strip():
        cmd.extend(["--poetry-group-size", str(poetry_group_size).strip()])

    has_explicit_batch_units = (
        max_batch_units is not None and str(max_batch_units).strip() != ""
    )
    has_explicit_accumulated = (
        accumulated_num is not None and str(accumulated_num).strip() != ""
    )

    if has_explicit_batch_units:
        cmd.extend(["--max-batch-units", str(max_batch_units).strip()])
    if has_explicit_accumulated:
        cmd.extend(["--accumulated_num", str(accumulated_num).strip()])

    if optimize_batches and ext == ".epub":
        is_llm = any(x in eng for x in ("Codex", "OpenAI", "Gemini", "Claude"))
        if is_llm:
            if not has_explicit_batch_units:
                cmd.extend(["--max-batch-units", "32"])
            if not has_explicit_accumulated and "Codex" in eng:
                cmd.extend(["--accumulated_num", "2400"])

    return cmd


def parse_plan_dry_run_output(output_text):
    """Extrai metricas e avisos da saida textual de --plan-dry-run."""
    clean = _ANSI_ESCAPE_RE.sub("", str(output_text or "")).replace("\r\n", "\n")
    lines = clean.splitlines()

    documents = None
    total_chars = None
    coverage_pct = None
    skipped_summary = ""
    skipped_totals = {}
    batched_units = None
    estimated_requests = None
    batch_limit = ""
    fixed_layout_lines = []

    idx = 0
    while idx < len(lines):
        line = lines[idx]
        stripped = line.strip()

        if not fixed_layout_lines and (
            "fixed-layout" in stripped.lower() or "pre-paginated" in stripped.lower()
        ):
            fixed_layout_lines.append(stripped)
            # Junta linhas de continuacao caso o rich tenha quebrado o aviso em 80 colunas.
            look = idx + 1
            while look < len(lines):
                nxt = lines[look].strip()
                if not nxt or nxt.lower().startswith(
                    (
                        "plan grouping:",
                        "translation plan:",
                        "note:",
                        "warning:",
                        "signature",
                        "batches:",
                    )
                ):
                    break
                fixed_layout_lines.append(nxt)
                look += 1
            idx = look
            continue

        header_match = _PLAN_HEADER_RE.search(stripped)
        if header_match:
            documents = int(header_match.group(1))
            total_chars = int(header_match.group(2))
            coverage_pct = float(header_match.group(3))
            idx += 1
            continue

        skipped_match = _PLAN_SKIPPED_RE.search(stripped)
        if skipped_match:
            skipped_summary = skipped_match.group(1).strip()
            for part in skipped_summary.split(","):
                if "=" in part:
                    key, val = part.split("=", 1)
                    key = key.strip()
                    try:
                        skipped_totals[key] = int(val.strip())
                    except ValueError:
                        pass
            idx += 1
            continue

        batches_match = _PLAN_BATCHES_RE.search(stripped)
        if batches_match:
            batched_units = int(batches_match.group(1))
            estimated_requests = int(batches_match.group(2))
            batch_limit = (batches_match.group(3) or "").strip()
            idx += 1
            continue

        idx += 1

    fixed_layout_warning = " ".join(fixed_layout_lines).strip()

    # Extrai o bloco principal do plano (a partir de "Translation plan:" se existir).
    table_start = next(
        (i for i, ln in enumerate(lines) if ln.strip().startswith("Translation plan:")),
        0,
    )
    plan_table = "\n".join(lines[table_start:]).strip() or clean.strip()

    return PlanDryRunSummary(
        raw_output=clean.strip(),
        documents=documents,
        total_chars=total_chars,
        coverage_pct=coverage_pct,
        skipped_summary=skipped_summary,
        skipped_totals=skipped_totals,
        batched_units=batched_units,
        estimated_requests=estimated_requests,
        batch_limit=batch_limit,
        fixed_layout_warning=fixed_layout_warning,
        plan_table=plan_table,
    )


def build_pdf_epub_translate_command(
    python_exe,
    book_path,
    engine,
    lang,
    settings,
    api_key=None,
    model=None,
    effort=None,
    glossary_path=None,
    glossary_auto=False,
    prompt_arg=None,
    batch_api=False,
    api_base=None,
    proxy=None,
    provider=None,
    translation_color=None,
    translation_style=None,
    source_lang=None,
    temperature=None,
    base_dir=None,
):
    """Comando da rota --to-epub (EPUB bilingue) para um PDF da fila.

    Reaproveita build_translate_command e acrescenta so as flags da rota de
    PDF. Nunca "apenas traducao" e sem checkpoint do carregador antigo: a
    retomada e a do bundle, feita pela propria rota.
    """
    cmd = build_translate_command(
        python_exe,
        book_path,
        engine,
        lang,
        api_key=api_key,
        test_mode=False,
        single_mode=False,
        has_checkpoint=False,
        resume_wanted=False,
        model=model,
        effort=effort,
        optimize_batches=False,
        glossary_path=glossary_path,
        glossary_auto=glossary_auto,
        prompt_arg=prompt_arg,
        batch_api=False,
        api_base=api_base,
        proxy=proxy,
        provider=provider,
        translation_color=translation_color,
        translation_style=translation_style,
        source_lang=source_lang,
        temperature=temperature,
        base_dir=base_dir,
    )
    if batch_api and engine_capabilities(engine)["batch_api"]:
        cmd.append("--batch-api")
    return cmd + pej.pdf_route_args(settings)


def validate_retranslate_inputs(source_epub, translated_epub, start_str, end_str=""):
    """Valida entradas da retraducao seletiva de EPUB antes de abrir o subprocesso.

    Retorna lista de mensagens de erro em portugues (vazia quando valido).
    """
    errors = []
    src = str(source_epub or "").strip()
    trans = str(translated_epub or "").strip()
    start = str(start_str or "").strip()
    _ = str(end_str or "").strip()

    if not src:
        errors.append("Selecione o arquivo EPUB original (fonte).")
    elif not src.lower().endswith(".epub"):
        errors.append("O arquivo original deve ter extensão .epub.")
    elif not os.path.isfile(src):
        errors.append(f"Arquivo EPUB original não encontrado: {src}")

    if not trans:
        errors.append("Selecione o arquivo EPUB traduzido (bilíngue).")
    elif not trans.lower().endswith(".epub"):
        errors.append("O arquivo traduzido deve ter extensão .epub.")
    elif not os.path.isfile(trans):
        errors.append(f"Arquivo EPUB traduzido não encontrado: {trans}")

    if (
        src
        and trans
        and src.lower().endswith(".epub")
        and trans.lower().endswith(".epub")
        and os.path.normcase(os.path.abspath(src))
        == os.path.normcase(os.path.abspath(trans))
    ):
        errors.append(
            "O EPUB traduzido deve ser um arquivo diferente do EPUB original."
        )

    if not start:
        errors.append("Informe o texto inicial do trecho que deseja retraduzir.")

    return errors


def build_retranslate_command(
    python_exe,
    book_path,
    translated_epub_path,
    chapter_file="",
    start_str="",
    end_str="",
    engine="",
    lang="pt-br",
    api_key=None,
    model=None,
    effort=None,
    glossary_path=None,
    glossary_auto=False,
    prompt_arg=None,
    api_base=None,
    proxy=None,
    provider=None,
    translation_color=None,
    translation_style=None,
    context_mode=None,
    batch_api=False,
    test_mode=False,
    test_num=None,
    has_checkpoint=False,
    resume_wanted=False,
    base_dir=None,
):
    """Monta a linha de comando make_book.py --retranslate para um EPUB bilingue.

    Funcao pura (sem Tk e sem acesso ao disco) que preserva o contrato de 4
    argumentos do CLI (--retranslate TRANSLATED_EPUB CHAPTER_FILE START_STR
    END_STR) e omite automaticamente flags incompativeis (--batch-api, --test,
    --test_num, --resume, --single_translate).
    """
    src = str(book_path or "").strip()
    trans = str(translated_epub_path or "").strip()
    chapter = str(chapter_file or "").strip()
    start = str(start_str or "").strip()
    end = str(end_str or "").strip()

    if not src or not src.lower().endswith(".epub"):
        raise ValueError("O arquivo EPUB original deve ter extensão .epub.")
    if not trans or not trans.lower().endswith(".epub"):
        raise ValueError("O arquivo EPUB traduzido deve ter extensão .epub.")
    if not start:
        raise ValueError("Informe o texto inicial do trecho para retraduzir.")

    # Flags incompativeis com --retranslate sao ignoradas de proposito.
    _ = (batch_api, test_mode, test_num, has_checkpoint, resume_wanted)

    cmd = build_translate_command(
        python_exe,
        src,
        engine,
        lang,
        api_key=api_key,
        test_mode=False,
        single_mode=False,
        has_checkpoint=False,
        resume_wanted=False,
        model=model,
        effort=effort,
        optimize_batches=False,
        glossary_path=glossary_path,
        glossary_auto=glossary_auto,
        prompt_arg=prompt_arg,
        batch_api=False,
        api_base=api_base,
        proxy=proxy,
        provider=provider,
        translation_color=translation_color,
        translation_style=translation_style,
        only_filelist=None,
        exclude_filelist=None,
        context_mode=context_mode,
        base_dir=base_dir,
    )
    cmd.extend(["--retranslate", trans, chapter, start, end])
    return cmd


def _terminate_process(proc):
    """Termina um subprocesso ativo de forma segura em Windows e POSIX."""
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
    except Exception:
        pass


def _invoke_pdf_preflight(
    preflight_fn, python_exe, parser, *, cancel_event=None, on_process=None
):
    """Chama preflight_fn passando cancel_event/on_process quando suportado."""
    try:
        sig = inspect.signature(preflight_fn)
        params = sig.parameters
        has_varkw = any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
        )
        kwargs = {}
        if has_varkw or "cancel_event" in params:
            kwargs["cancel_event"] = cancel_event
        if has_varkw or "on_process" in params:
            kwargs["on_process"] = on_process
    except (TypeError, ValueError):
        kwargs = {}
    return preflight_fn(python_exe, parser, **kwargs)


def run_pdf_preflight(
    python_exe,
    parser,
    runner=None,
    *,
    cancel_event=None,
    on_process=None,
    timeout=120,
    base_dir=None,
):
    """Confere extra PDF, modelos e Pandoc no Python que fara a conversao.

    Nao instala nada. Falha ao conferir vira um item "faltando" explicito.
    Retorna None quando cancelado via ``cancel_event``.
    """
    root = base_dir or BASE_DIR
    argv = [
        python_exe,
        "-m",
        "book_maker.pipeline.pdf_convert",
        "--check",
        "--pdf-parser",
        parser,
    ]
    env = pej.child_environment(os.environ, pej.PdfEpubSettings(parser=parser))
    if cancel_event is not None and cancel_event.is_set():
        return None
    proc = None
    try:
        if runner is not None:
            result = runner(
                argv,
                cwd=root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=env,
            )
            if cancel_event is not None and cancel_event.is_set():
                return None
            stdout = result.stdout or ""
        else:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(
                argv,
                cwd=root,
                env=env,
                creationflags=flags,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if on_process is not None:
                on_process(proc)
            deadline = time.monotonic() + timeout
            stdout = ""
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    _terminate_process(proc)
                    try:
                        proc.communicate(timeout=1.0)
                    except Exception:
                        try:
                            proc.kill()
                            proc.communicate(timeout=1.0)
                        except Exception:
                            pass
                    return None
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    _terminate_process(proc)
                    try:
                        proc.communicate(timeout=1.0)
                    except Exception:
                        try:
                            proc.kill()
                            proc.communicate(timeout=1.0)
                        except Exception:
                            pass
                    raise subprocess.TimeoutExpired(argv, timeout)
                try:
                    stdout, _ = proc.communicate(timeout=min(0.1, remaining))
                    break
                except subprocess.TimeoutExpired:
                    continue
            if cancel_event is not None and cancel_event.is_set():
                return None
        lines = [ln for ln in (stdout or "").splitlines() if ln.strip().startswith("{")]
        return pej.PreflightReport.from_dict(json.loads(lines[-1]))
    except Exception as err:
        if cancel_event is not None and cancel_event.is_set():
            return None
        return pej.PreflightReport(
            missing=[
                pej.Missing(
                    "Verificacao dos requisitos", f"nao foi possivel executar: {err}"
                )
            ]
        )
    finally:
        if proc is not None and on_process is not None:
            on_process(None)


def _is_valid_epub(path):
    return bool(
        path
        and str(path).lower().endswith(".epub")
        and os.path.isfile(path)
        and os.path.getsize(path) > 0
    )


def find_translated_book(book_path, captured_path=None, pages=None):
    """Localiza o livro traduzido gerado no disco.

    Retorna o caminho absoluto do arquivo traduzido se ele existir e
    tiver tamanho > 0, ou None caso nao seja encontrado.
    """
    if captured_path:
        clean_captured = captured_path.strip().strip("'\"")
        if not os.path.isabs(clean_captured):
            clean_captured = os.path.join(os.path.dirname(book_path), clean_captured)
        if os.path.isfile(clean_captured) and os.path.getsize(clean_captured) > 0:
            return os.path.abspath(clean_captured)

    book_dir = os.path.dirname(os.path.abspath(book_path))
    stem, ext = os.path.splitext(os.path.basename(book_path))
    compact_pages = "".join(str(pages).split()) if pages else ""

    candidates = []
    if compact_pages:
        candidates.extend(
            [
                os.path.join(book_dir, f"{stem}_pages-{compact_pages}_bilingual.epub"),
                os.path.join(book_dir, f"{stem}_pages-{compact_pages}_converted.epub"),
            ]
        )
    candidates.extend(
        [
            os.path.join(book_dir, f"{stem}_bilingual{ext}"),
            os.path.join(book_dir, f"{stem}_bilingual.epub"),
            os.path.join(book_dir, f"{stem}_bilingual.txt"),
            os.path.join(book_dir, f"{stem}_bilingual.md"),
            os.path.join(book_dir, f"{stem}_bilingual.srt"),
            os.path.join(book_dir, f"{stem}_bilingual_top-bottom.pdf"),
            os.path.join(book_dir, f"{stem}_bilingual_left-right.pdf"),
            os.path.join(book_dir, f"{stem}_fix{ext}"),
            os.path.join(book_dir, f"{stem}_fix.epub"),
        ]
    )

    for cand in candidates:
        if os.path.isfile(cand) and os.path.getsize(cand) > 0:
            return os.path.abspath(cand)

    if os.path.isdir(book_dir):
        matched = []
        paged_prefix = f"{stem}_pages-"
        for fname in os.listdir(book_dir):
            is_bilingual = fname.startswith(f"{stem}_bilingual") or (
                fname.startswith(paged_prefix)
                and "_bilingual" in fname[len(paged_prefix) :]
            )
            if is_bilingual and "_temp" not in fname:
                full = os.path.join(book_dir, fname)
                if os.path.isfile(full) and os.path.getsize(full) > 0:
                    matched.append(full)
        if matched:
            matched.sort(key=lambda p: os.path.getmtime(p), reverse=True)
            return os.path.abspath(matched[0])

    return None


def get_artifacts_to_cleanup(book_path, translated_path, base_dir=None):
    """Lista todos os arquivos temporarios e o livro original para exclusao.

    Garante estritamente que o livro traduzido (e outras saidas finais)
    NUNCA sejam incluidos na lista de exclusao.
    """
    if not translated_path:
        return []

    root = base_dir or BASE_DIR
    abs_orig = os.path.abspath(book_path)
    abs_trans = os.path.abspath(translated_path)

    # Seguranca: se o original for o mesmo arquivo que o traduzido, nao apaga nada
    if abs_orig == abs_trans:
        return []

    book_dir = os.path.dirname(abs_orig)
    stem = os.path.splitext(os.path.basename(abs_orig))[0]
    to_delete = set()

    # 1. Livro original antigo
    if os.path.isfile(abs_orig):
        to_delete.add(abs_orig)

    # 2. Checkpoint e backups
    chk = checkpoint_path_for(abs_orig)
    if os.path.isfile(chk):
        to_delete.add(chk)
    if os.path.isfile(f"{chk}.bak"):
        to_delete.add(f"{chk}.bak")

    # 3. Arquivos conhecidos no diretorio do livro
    candidates = [
        os.path.join(book_dir, f"{stem}_plan.json"),
        os.path.join(book_dir, f".{stem}_plan.json"),
        os.path.join(book_dir, f"{stem}_plan.ledger"),
        os.path.join(book_dir, f"{stem}_ledger.json"),
        os.path.join(book_dir, f"{stem}_bilingual_temp.epub"),
        os.path.join(book_dir, f"{stem}_bilingual_temp.txt"),
        os.path.join(book_dir, f"{stem}_bilingual_temp.srt"),
        os.path.join(book_dir, f"{stem}_bilingual_temp.md"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            to_delete.add(os.path.abspath(c))

    # 4. Varredura no diretorio do livro por temporarios especificos
    if os.path.isdir(book_dir):
        try:
            for fname in os.listdir(book_dir):
                full = os.path.join(book_dir, fname)
                if not os.path.isfile(full):
                    continue
                if fname.startswith(f"{stem}_bilingual_temp"):
                    to_delete.add(os.path.abspath(full))
                elif fname.startswith(f".{stem}.temp."):
                    to_delete.add(os.path.abspath(full))
                elif fname in (f".{stem}.temp.bin", f".{stem}.temp.bin.bak"):
                    to_delete.add(os.path.abspath(full))
                elif fname in (
                    f"{stem}_plan.json",
                    f".{stem}_plan.json",
                    f"{stem}_plan.ledger",
                    f"{stem}_ledger.json",
                ):
                    to_delete.add(os.path.abspath(full))
        except Exception:
            pass

    # 5. Metadados de lote com nome exato deste livro
    batch_dir = os.path.join(root, "batch_files")
    if os.path.isdir(batch_dir):
        try:
            batch_stem = re.sub(r"[^\w\-\.]", "_", stem).strip("._")
            batch_info = os.path.join(batch_dir, f"{batch_stem}_info.json")
            if os.path.isfile(batch_info):
                to_delete.add(os.path.abspath(batch_info))
        except Exception:
            pass

    # Imunidade absoluta: remover o arquivo traduzido e qualquer saida final
    to_delete.discard(abs_trans)
    for p in list(to_delete):
        fname = os.path.basename(p)
        if fname.startswith(f"{stem}_bilingual") and "_temp" not in fname:
            to_delete.discard(p)
        elif fname.startswith(f"{stem}_fix") and "_temp" not in fname:
            to_delete.discard(p)

    return sorted(list(to_delete))


def get_gdrive_folder_id(default_folder_id=None):
    env_val = os.environ.get(GDRIVE_FOLDER_ID_ENV, "").strip()
    if env_val:
        return env_val
    fallback = GDRIVE_FOLDER_ID if default_folder_id is None else default_folder_id
    return (fallback or "").strip()


def find_gdrive_cmd():
    env_bin = os.environ.get(GDRIVE_BIN_ENV, "").strip()
    if env_bin:
        expanded = os.path.expanduser(env_bin)
        if os.path.isfile(expanded):
            return expanded
        found_env = shutil.which(expanded)
        if found_env:
            return found_env
        return None
    return shutil.which("gdrive")


def upload_to_gdrive(
    file_path,
    folder_id=None,
    log_callback=None,
    timeout=GDRIVE_UPLOAD_TIMEOUT,
    get_folder_id_fn=None,
    find_cmd_fn=None,
):
    """Envia o arquivo traduzido para a pasta especificada no Google Drive."""

    def _log(msg):
        if log_callback:
            log_callback(msg)
        else:
            print(msg, end="")

    if not file_path or not os.path.isfile(file_path):
        _log(f"[GDRIVE] Arquivo nao encontrado para envio: {file_path}\n")
        return False

    folder_resolver = get_folder_id_fn or get_gdrive_folder_id
    resolved_folder_id = (
        folder_resolver() if folder_id is None else str(folder_id).strip()
    )
    if not resolved_folder_id:
        _log(
            f"[AVISO GDRIVE] Pasta de destino nao configurada. Informe o ID em "
            f"'Pasta Google Drive (ID):' nas opcoes ou defina a variavel de ambiente {GDRIVE_FOLDER_ID_ENV}.\n"
        )
        return False

    cmd_finder = find_cmd_fn or find_gdrive_cmd
    gdrive_bin = cmd_finder()
    if not gdrive_bin:
        _log(
            f"[GDRIVE] Executavel 'gdrive' nao encontrado no PATH. Instale o gdrive CLI ou defina a variavel de ambiente {GDRIVE_BIN_ENV}.\n"
        )
        return False

    filename = os.path.basename(file_path)
    _log(
        f"\n[GDRIVE] Enviando '{filename}' para o Google Drive (pasta '{resolved_folder_id}')...\n"
    )

    try:
        proc = subprocess.run(
            [gdrive_bin, "mutate", "upload", file_path, "--parent", resolved_folder_id],
            shell=False,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
        if proc.returncode == 0:
            out = (proc.stdout or "").strip()
            _log(f"[GDRIVE SUCESSO] Livro salvo no Google Drive! {out}\n")
            return True
        else:
            err = (proc.stderr or proc.stdout or "").strip()
            _log(f"[AVISO GDRIVE] Nao foi possivel enviar para o Google Drive: {err}\n")
            return False
    except subprocess.TimeoutExpired:
        _log(
            f"[ERRO GDRIVE] Tempo limite excedido ({timeout}s) ao enviar '{filename}' para o Google Drive.\n"
        )
        return False
    except Exception as e:
        _log(f"[ERRO GDRIVE] Falha ao executar upload: {e}\n")
        return False


def cleanup_translation_artifacts(
    book_path,
    translated_path,
    log_callback=None,
    base_dir=None,
    get_artifacts_fn=None,
):
    """Executa a exclusao segura do livro original e arquivos temporarios.

    Retorna uma tupla (deleted_list, failed_list).
    """

    def _log(msg):
        if log_callback:
            log_callback(msg)

    if (
        not translated_path
        or not os.path.isfile(translated_path)
        or os.path.getsize(translated_path) == 0
    ):
        _log(
            "[AVISO LIMPEZA] O livro traduzido nao foi encontrado ou esta vazio. Nenhum arquivo foi apagado por seguranca.\n"
        )
        return [], []

    if get_artifacts_fn is not None:
        files_to_delete = get_artifacts_fn(book_path, translated_path)
    else:
        files_to_delete = get_artifacts_to_cleanup(
            book_path, translated_path, base_dir=base_dir
        )
    if not files_to_delete:
        _log("[LIMPEZA] Nenhum arquivo temporario ou original precisou ser removido.\n")
        return [], []

    deleted = []
    failed = []

    for fpath in files_to_delete:
        if not os.path.exists(fpath):
            continue
        try:
            os.remove(fpath)
            deleted.append(fpath)
        except Exception:
            time.sleep(0.2)
            try:
                os.remove(fpath)
                deleted.append(fpath)
            except Exception as err:
                failed.append((fpath, str(err)))

    abs_orig = os.path.abspath(book_path)
    if abs_orig in deleted:
        _log(f"[LIMPEZA] Livro antigo removido: {os.path.basename(abs_orig)}\n")
    for f in deleted:
        if f != abs_orig:
            _log(f"[LIMPEZA] Documento temporario removido: {os.path.basename(f)}\n")
    for f, err in failed:
        _log(f"[AVISO LIMPEZA] Nao foi possivel remover {os.path.basename(f)}: {err}\n")

    _log(
        f"[LIMPEZA] Concluido! Apenas o livro traduzido foi mantido: {os.path.basename(translated_path)}\n"
    )
    return deleted, failed
