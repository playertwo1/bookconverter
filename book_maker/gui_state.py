"""Pure non-Tk GUI state, persistence, queue formatting, and stop-status helpers.

All persistence writers route through ``book_maker.atomic.atomic_write_bytes``
so files are written to PID-scoped sibling temp paths, flushed and fsynced to
disk, atomically replaced, and cleaned up on failure with structured error
logging instead of silent swallowing.
"""

from dataclasses import dataclass
import datetime
import json
import os
import re

from book_maker import pdf_epub_job as pej
from book_maker.atomic import atomic_write_bytes
from book_maker.cli_metadata import (
    DEFAULT_MODELS,
    FORMAT_ENV_KEYS,
    MODEL_EXAMPLES,
    REASONING_EFFORT_CHOICES,
)
from book_maker.run_status import (
    STATUS_LABELS as _RUN_STATUS_LABELS,
    STATUS_PREFIX as _RUN_STATUS_PREFIX,
    parse_status_line as _parse_status_line,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERROR_LOG = os.path.join(BASE_DIR, "gui_error.log")

# Casa com a barra de progresso padrao do tqdm, com ou sem "desc:" na
# frente (ex.: "45%|###   | 90/200" ou "Extracting text:  45%|###|...").
PERCENT_RE = re.compile(r"(\d{1,3})%\|")

CONFIG_FILE = os.path.join(BASE_DIR, ".gui_config.txt")
KEYS_FILE = os.path.join(BASE_DIR, ".gui_keys.json")
DIR_CONFIG_FILE = os.path.join(BASE_DIR, ".gui_last_dir.txt")
QUEUE_FILE = os.path.join(BASE_DIR, ".gui_queue.json")
COMPLETED_FILE = os.path.join(BASE_DIR, ".gui_completed.json")
PREFS_FILE = os.path.join(BASE_DIR, ".gui_prefs.json")

API_KEY_PROVIDERS = ("gemini", "openai", "anthropic")


def _primary_vendor_env_key(api_format):
    """Return the vendor-specific env var for a provider from FORMAT_ENV_KEYS."""
    keys = FORMAT_ENV_KEYS.get(api_format, ())
    for name in keys:
        if not name.startswith("BBM_"):
            return name
    return keys[0] if keys else "BBM_API_KEY"


PROVIDER_PRIMARY_ENV = {
    provider: _primary_vendor_env_key(provider) for provider in API_KEY_PROVIDERS
}

VALID_EFFORTS = (
    "medium",
    *(effort for effort in REASONING_EFFORT_CHOICES if effort != "medium"),
    "none (--no-thinking)",
    "(Padrão)",
)

DEFAULT_GUI_PREFS = {
    "engine": "Codex CLI (ChatGPT Plus)",
    "model": "gpt-6.2-sol",
    "effort": "medium",
    "lang": "pt-br",
    "deliver_dir": "",
    "single_var": True,
    "resume_var": True,
    "continue_on_error_var": True,
    "cleanup_var": False,
    "gdrive_var": False,
    "gdrive_folder_id": "",
}

# Status possiveis de um item da fila
STATUS_PENDENTE = "pendente"
STATUS_TRADUZINDO = "traduzindo"
STATUS_PAUSADO = "pausado"
STATUS_CONCLUIDO = "concluido"
STATUS_ERRO = "erro"
STATUS_CANCELADO = "cancelado"

ACTION_BTN_DISABLED_BG = "#e2e2e2"
ACTION_BTN_DISABLED_FG = "#4a4a4a"
ACTION_BTN_RUN_BG = "#2e7d32"
ACTION_BTN_RUN_FG = "white"
ACTION_BTN_PAUSE_BG = "#f9a825"
ACTION_BTN_PAUSE_FG = "black"
ACTION_BTN_STOP_BG = "#c62828"
ACTION_BTN_STOP_FG = "white"


@dataclass(frozen=True)
class RunConfig:
    engine: str
    lang: str
    api_key: str
    model: str
    effort: str
    deliver_dir: str
    single_mode: bool
    resume_wanted: bool
    continue_on_error: bool
    cleanup: bool
    gdrive_upload: bool
    gdrive_folder_id: str = ""


_UNSET = object()


def _unique_models(*models):
    seen = set()
    ordered = []
    for model in models:
        if model and model not in seen:
            seen.add(model)
            ordered.append(model)
    return ordered


ENGINE_MODELS = {
    "Codex CLI (ChatGPT Plus)": [
        "gpt-6.2-sol",
        "gpt-6.2-astra",
        "gpt-6.1-sol",
        "gpt-6.1-terra",
        "gpt-6-sol",
        "gpt-6-astra",
        "gpt-6-luna",
        "gpt-5.6-sol",
        "gpt-5.6-terra",
        "gpt-5.6-luna",
        "gpt-5-mini",
        "o3-mini",
    ],
    "Antigravity CLI (Agent / bbm-plan)": [
        "gemini-3.8-flash-high",
        "gemini-4-argon-high",
        "claude-sonnet-5-5-high",
        "claude-opus-5-5-high",
        "gpt-oss-120b-medium",
    ],
    "Google Gemini API": _unique_models(
        "gemini-2.5-flash",
        DEFAULT_MODELS.get("gemini"),
        "gemini-2.5-pro",
        "gemini-1.5-flash",
        "gemini-1.5-pro",
    ),
    "Google Tradutor (Grátis / Sem API Key)": [],
    "OpenAI (API Key)": _unique_models(
        DEFAULT_MODELS.get("openai"),
        "gpt-5-mini",
        "o3-mini",
        "gpt-4o",
        "o1",
    ),
    "Claude (Anthropic API Key)": _unique_models(
        "claude-sonnet-5",
        MODEL_EXAMPLES.get("anthropic"),
        "claude-3-7-sonnet-20250219",
        "claude-3-5-sonnet-20241022",
        "claude-3-5-haiku-20241022",
    ),
}

STATUS_ICON = {
    STATUS_PENDENTE: "\u23f3",
    STATUS_TRADUZINDO: "\u25b6",
    STATUS_PAUSADO: "\u23f8",
    STATUS_CONCLUIDO: "\u2714",
    STATUS_ERRO: "\u2716",
    STATUS_CANCELADO: "\u23f9",
}

# Canonical stop-status contract imported from book_maker/run_status.py,
# extended only with the GUI-specific "edited" note for PDF -> EPUB bundles.
STOP_PREFIX = _RUN_STATUS_PREFIX
ENGINE_STOP_WORDS = tuple(_RUN_STATUS_LABELS.keys())
STOP_NOTES = {
    **_RUN_STATUS_LABELS,
    # Nao vem do motor: e o aviso local de PDF -> EPUB quando o source.md foi editado.
    "edited": "Pausado: source.md editado - escolha continuar com ele ou gerar bundle novo",
}
parse_stop_status = _parse_status_line


def _log_persistence_error(action, path, exc, error_callback=None, error_log_path=None):
    """Record a structured persistence error to error_callback or ERROR_LOG."""
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    message = f"[{timestamp}] ERROR {action} ({path}): {type(exc).__name__}: {exc}\n"
    if error_callback is not None:
        try:
            error_callback(message)
        except Exception:
            pass
        return
    log_path = error_log_path or ERROR_LOG
    try:
        with open(log_path, "a", encoding="utf-8") as handle:
            handle.write(message)
    except Exception:
        pass


def engine_to_api_format(engine):
    """Mapeia o rotulo da ferramenta na GUI para o formato de API que usa chave."""
    text = str(engine or "")
    if "Gemini" in text:
        return "gemini"
    if "OpenAI" in text:
        return "openai"
    if "Claude" in text:
        return "anthropic"
    return None


def active_env_key_name(api_format, environ=None):
    """Retorna o nome da primeira variavel de ambiente ativa para o provedor."""
    if not api_format:
        return None
    env_map = os.environ if environ is None else environ
    for name in FORMAT_ENV_KEYS.get(api_format, ()):
        if str(env_map.get(name) or "").strip():
            return name
    return None


def _infer_provider_from_key(key, default_provider="gemini"):
    cleaned = str(key or "").strip()
    if cleaned.startswith("sk-ant-"):
        return "anthropic"
    if cleaned.startswith("sk-"):
        return "openai"
    if cleaned.startswith("AIza"):
        return "gemini"
    return default_provider if default_provider in API_KEY_PROVIDERS else "gemini"


def load_saved_key(filepath=None):
    path = filepath or CONFIG_FILE
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read().strip()
        except Exception:
            pass
    return ""


def save_saved_keys(keys, filepath=None, error_callback=None, error_log_path=None):
    """Persiste chaves por provedor de forma atomica com permissao 0o600 no POSIX."""
    path = filepath or KEYS_FILE
    try:
        payload = {}
        if isinstance(keys, dict):
            for provider in API_KEY_PROVIDERS:
                val = keys.get(provider)
                if isinstance(val, str):
                    cleaned = val.strip()
                    if cleaned:
                        payload[provider] = cleaned
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        atomic_write_bytes(path, data, mode=0o600)
    except Exception as exc:
        _log_persistence_error(
            "save_saved_keys",
            path,
            exc,
            error_callback=error_callback,
            error_log_path=error_log_path,
        )


def load_saved_keys(
    filepath=None,
    legacy_filepath=None,
    default_provider="gemini",
    error_callback=None,
    error_log_path=None,
):
    """Carrega chaves por provedor de .gui_keys.json, migrando .gui_config.txt uma vez."""
    path = filepath or KEYS_FILE
    legacy_path = CONFIG_FILE if legacy_filepath is None else legacy_filepath
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return {}
            result = {}
            for provider in API_KEY_PROVIDERS:
                val = data.get(provider)
                if isinstance(val, str):
                    cleaned = val.strip()
                    if cleaned:
                        result[provider] = cleaned
            return result
        except Exception:
            return {}

    if legacy_path and os.path.exists(legacy_path):
        try:
            with open(legacy_path, "r", encoding="utf-8") as f:
                legacy_key = f.read().strip()
        except Exception:
            legacy_key = ""
        if legacy_key:
            provider = _infer_provider_from_key(
                legacy_key, default_provider=default_provider
            )
            migrated = {provider: legacy_key}
            save_saved_keys(
                migrated,
                filepath=path,
                error_callback=error_callback,
                error_log_path=error_log_path,
            )
            return migrated
    return {}


def load_saved_dir(filepath=None, base_dir=None):
    """Recupera o ultimo diretorio utilizado para abrir livros."""
    path = filepath or DIR_CONFIG_FILE
    root = base_dir or BASE_DIR
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                d = f.read().strip()
                if os.path.isdir(d):
                    return d
        except Exception:
            pass
    test_books = os.path.join(root, "test_books")
    if os.path.isdir(test_books):
        return test_books
    return root


def save_last_dir(directory, filepath=None, error_callback=None, error_log_path=None):
    """Salva o ultimo diretorio selecionado para as proximas aberturas."""
    path = filepath or DIR_CONFIG_FILE
    try:
        if directory and os.path.isdir(directory):
            atomic_write_bytes(path, directory.strip().encode("utf-8"))
    except Exception as exc:
        _log_persistence_error(
            "save_last_dir",
            path,
            exc,
            error_callback=error_callback,
            error_log_path=error_log_path,
        )


def load_saved_prefs(filepath=None):
    """Recupera as preferencias de opcoes da GUI salvas em disco.

    Cai de forma segura nos padroes caso o arquivo nao exista ou esteja corrompido.
    """
    prefs = dict(DEFAULT_GUI_PREFS)
    path = filepath or PREFS_FILE
    if not os.path.exists(path):
        return prefs
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return prefs
        engine = data.get("engine")
        if isinstance(engine, str):
            engine_clean = engine.strip()
            if engine_clean in ENGINE_MODELS:
                prefs["engine"] = engine_clean
        model = data.get("model")
        if isinstance(model, str):
            prefs["model"] = model.strip()
        effort = data.get("effort")
        if isinstance(effort, str):
            effort_clean = effort.strip()
            if effort_clean in VALID_EFFORTS:
                prefs["effort"] = effort_clean
        lang = data.get("lang")
        if isinstance(lang, str):
            lang_clean = lang.strip()
            if lang_clean:
                prefs["lang"] = lang_clean
        deliver_dir = data.get("deliver_dir")
        if isinstance(deliver_dir, str):
            prefs["deliver_dir"] = deliver_dir.strip()
        for key in (
            "single_var",
            "resume_var",
            "continue_on_error_var",
            "cleanup_var",
            "gdrive_var",
        ):
            val = data.get(key)
            if isinstance(val, bool):
                prefs[key] = val
        folder_id = data.get("gdrive_folder_id")
        if isinstance(folder_id, str):
            prefs["gdrive_folder_id"] = folder_id.strip()
        return prefs
    except Exception:
        return dict(DEFAULT_GUI_PREFS)


def save_prefs(prefs, filepath=None, error_callback=None, error_log_path=None):
    """Persiste as preferencias da GUI de forma atomica via arquivo temporario."""
    path = filepath or PREFS_FILE
    try:
        engine = prefs.get("engine", DEFAULT_GUI_PREFS["engine"])
        engine = (
            engine.strip()
            if isinstance(engine, str) and engine.strip() in ENGINE_MODELS
            else DEFAULT_GUI_PREFS["engine"]
        )
        model = prefs.get("model", DEFAULT_GUI_PREFS["model"])
        model = model.strip() if isinstance(model, str) else DEFAULT_GUI_PREFS["model"]
        effort = prefs.get("effort", DEFAULT_GUI_PREFS["effort"])
        effort = (
            effort.strip()
            if isinstance(effort, str) and effort.strip() in VALID_EFFORTS
            else DEFAULT_GUI_PREFS["effort"]
        )
        lang = prefs.get("lang", DEFAULT_GUI_PREFS["lang"])
        lang = (
            lang.strip()
            if isinstance(lang, str) and lang.strip()
            else DEFAULT_GUI_PREFS["lang"]
        )
        deliver_dir = prefs.get("deliver_dir", DEFAULT_GUI_PREFS["deliver_dir"])
        deliver_dir = deliver_dir.strip() if isinstance(deliver_dir, str) else ""
        payload = {
            "engine": engine,
            "model": model,
            "effort": effort,
            "lang": lang,
            "deliver_dir": deliver_dir,
            "single_var": bool(
                prefs.get("single_var", DEFAULT_GUI_PREFS["single_var"])
            ),
            "resume_var": bool(
                prefs.get("resume_var", DEFAULT_GUI_PREFS["resume_var"])
            ),
            "continue_on_error_var": bool(
                prefs.get(
                    "continue_on_error_var",
                    DEFAULT_GUI_PREFS["continue_on_error_var"],
                )
            ),
            "cleanup_var": bool(
                prefs.get("cleanup_var", DEFAULT_GUI_PREFS["cleanup_var"])
            ),
            "gdrive_var": bool(
                prefs.get("gdrive_var", DEFAULT_GUI_PREFS["gdrive_var"])
            ),
            "gdrive_folder_id": str(prefs.get("gdrive_folder_id") or "").strip(),
        }
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        atomic_write_bytes(path, data)
    except Exception as exc:
        _log_persistence_error(
            "save_prefs",
            path,
            exc,
            error_callback=error_callback,
            error_log_path=error_log_path,
        )


def runnable_statuses(paused=False):
    """Status elegiveis para execucao na fila (inclui erro/cancelado fora de pausa)."""
    if paused:
        return (STATUS_PENDENTE, STATUS_PAUSADO)
    return (STATUS_PENDENTE, STATUS_PAUSADO, STATUS_CANCELADO, STATUS_ERRO)


def _format_error_note(message, max_len=120):
    """Normaliza um motivo de erro em uma linha curta para exibir na fila."""
    text = " ".join(str(message or "").split())
    if not text:
        return ""
    if len(text) > max_len:
        return text[: max_len - 3].rstrip() + "..."
    return text


def format_queue_summary(summary):
    """Formata o resumo final da fila para exibicao persistente em progress_lbl."""
    if not isinstance(summary, dict):
        return ""
    completed = int(summary.get("completed", 0) or 0)
    failed = int(summary.get("failed", 0) or 0)
    canceled = int(summary.get("canceled", 0) or 0)
    if completed == 0 and failed == 0 and canceled == 0:
        return "Fila finalizada."
    return (
        f"Conclu\u00eddo: {completed} sucesso(s), "
        f"{failed} erro(s), {canceled} cancelado(s)"
    )


def queue_item_label(item):
    """Texto auxiliar de um item pausado, com erro ou cancelado."""
    note = item.get("note")
    if note and item.get("status") in (
        STATUS_PAUSADO,
        STATUS_ERRO,
        STATUS_CANCELADO,
    ):
        return note
    return None


def pdf_epub_item_settings(item):
    """Os parametros PDF -> EPUB do item da fila, ou None (job antigo / nao PDF)."""
    if not isinstance(item, dict) or not pej.is_pdf(item.get("path", "")):
        return None
    return pej.PdfEpubSettings.from_dict(item.get("pdf_epub"))


def pdf_epub_label(settings):
    if settings is None:
        return ""
    if settings.mode == pej.MODE_TRANSLATE:
        return " [EPUB bilingue]"
    if settings.mode == pej.MODE_SAMPLE:
        return " [amostra]"
    return " [EPUB sem traduzir]"


def format_queue_item(item):
    icon = STATUS_ICON.get(item["status"], "?")
    name = os.path.basename(item["path"])
    percent = item.get("percent")
    if item.get("status") == STATUS_CONCLUIDO and item.get("translated_path"):
        trans_name = os.path.basename(item["translated_path"])
        return f"{icon}  {trans_name} (conclu\u00eddo)"
    if queue_item_label(item):
        suffix = (
            f" \u2014 {percent}%"
            if percent is not None and item.get("status") == STATUS_PAUSADO
            else ""
        )
        return f"{icon}  {name}{suffix} \u2014 {queue_item_label(item)}"
    if percent is not None and item["status"] in (
        STATUS_TRADUZINDO,
        STATUS_PAUSADO,
    ):
        return f"{icon}  {name} \u2014 {percent}%"
    return f"{icon}  {name}{pdf_epub_label(pdf_epub_item_settings(item))}"


def load_saved_queue(filepath=None):
    """Recupera a fila de livros salva anteriormente.

    Itens com status 'traduzindo' sao convertidos para 'pausado',
    e arquivos que nao existem mais no disco sao ignorados.
    """
    path = filepath or QUEUE_FILE
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            return []
        loaded = []
        for item in data:
            if not isinstance(item, dict) or "path" not in item:
                continue
            book_path = item["path"]
            if not os.path.exists(book_path):
                continue
            status = item.get("status", STATUS_PENDENTE)
            if status == STATUS_TRADUZINDO:
                status = STATUS_PAUSADO
            percent = item.get("percent")
            entry = {
                "path": book_path,
                "status": status,
                "percent": percent,
            }
            if isinstance(item.get("note"), str) and item["note"]:
                entry["note"] = item["note"]
            # Parametros PDF -> EPUB do item; jobs antigos nao tem a chave.
            settings = pej.PdfEpubSettings.from_dict(item.get("pdf_epub"))
            if settings is not None:
                entry["pdf_epub"] = settings.to_dict()
            loaded.append(entry)
        return loaded
    except Exception:
        return []


def save_queue_state(items, filepath=None, error_callback=None, error_log_path=None):
    """Persiste a fila atual no disco em formato JSON."""
    path = filepath or QUEUE_FILE
    try:
        serialized = []
        for item in items:
            st = item.get("status", STATUS_PENDENTE)
            if st == STATUS_TRADUZINDO:
                st = STATUS_PAUSADO
            entry = {
                "path": item.get("path"),
                "status": st,
                "percent": item.get("percent"),
            }
            if item.get("note"):
                entry["note"] = item["note"]
            # So os campos tipados vao para o disco: nunca chave, consentimento
            # ou marcadores de execucao (os que comecam com "_").
            settings = pej.PdfEpubSettings.from_dict(item.get("pdf_epub"))
            if settings is not None:
                entry["pdf_epub"] = settings.to_dict()
            serialized.append(entry)
        data = json.dumps(serialized, ensure_ascii=False, indent=2).encode("utf-8")
        atomic_write_bytes(path, data)
    except Exception as exc:
        _log_persistence_error(
            "save_queue_state",
            path,
            exc,
            error_callback=error_callback,
            error_log_path=error_log_path,
        )


def load_saved_completed(filepath=None):
    """Recupera o historico de livros concluidos salvo no disco."""
    path = filepath or COMPLETED_FILE
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            return []
        return [item for item in data if isinstance(item, dict) and "path" in item]
    except Exception:
        return []


def save_completed_state(
    items, filepath=None, error_callback=None, error_log_path=None
):
    """Persiste a lista de livros concluidos no disco."""
    path = filepath or COMPLETED_FILE
    try:
        data = json.dumps(items, ensure_ascii=False, indent=2).encode("utf-8")
        atomic_write_bytes(path, data)
    except Exception as exc:
        _log_persistence_error(
            "save_completed_state",
            path,
            exc,
            error_callback=error_callback,
            error_log_path=error_log_path,
        )


def checkpoint_path_for(book_path):
    """Caminho do arquivo de checkpoint (.temp.bin) associado a um livro."""
    dirname = os.path.dirname(book_path)
    stem = os.path.splitext(os.path.basename(book_path))[0]
    return os.path.join(dirname, f".{stem}.temp.bin")


def parse_progress_percent(line):
    """Extrai a porcentagem de uma linha de barra de progresso do tqdm.

    Retorna um int 0-100, ou None se a linha nao contiver progresso.
    Funcao pura, sem dependencia do Tk, para poder ser testada isoladamente.
    """
    match = PERCENT_RE.search(line)
    if not match:
        return None
    try:
        value = int(match.group(1))
    except ValueError:
        return None
    return max(0, min(100, value))
