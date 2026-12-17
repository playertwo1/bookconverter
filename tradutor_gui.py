import os
import re
import sys
import json
import inspect
import shutil
import signal
import string
import datetime
import subprocess
import threading
import queue
import traceback
from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# Logica pura (sem Tk, sem docling) do fluxo PDF -> EPUB; ver book_maker/pdf_epub_job.py
from book_maker import pdf_epub_job as pej  # noqa: E402
from book_maker.glossary import Glossary  # noqa: E402
from book_maker.prompt_file import parse_prompt_markdown  # noqa: E402

_FALLBACK_FORMAT_ENV_KEYS = {
    "openai": ("BBM_API_KEY", "OPENAI_API_KEY", "BBM_OPENAI_API_KEY"),
    "anthropic": ("BBM_API_KEY", "ANTHROPIC_API_KEY", "BBM_CLAUDE_API_KEY"),
    "gemini": ("BBM_API_KEY", "BBM_GOOGLE_GEMINI_KEY", "GEMINI_API_KEY"),
}
try:
    from book_maker.cli import FORMAT_ENV_KEYS as _CLI_FORMAT_ENV_KEYS  # noqa: E402
    from book_maker.cli import parse_prompt_arg as _CLI_PARSE_PROMPT_ARG  # noqa: E402
except Exception:
    _CLI_FORMAT_ENV_KEYS = None
    _CLI_PARSE_PROMPT_ARG = None

FORMAT_ENV_KEYS = _CLI_FORMAT_ENV_KEYS or _FALLBACK_FORMAT_ENV_KEYS

ERROR_LOG = os.path.join(BASE_DIR, "gui_error.log")

# Casa com a barra de progresso padrao do tqdm, com ou sem "desc:" na
# frente (ex.: "45%|###   | 90/200" ou "Extracting text:  45%|###|...").
PERCENT_RE = re.compile(r"(\d{1,3})%\|")


def find_python():
    # Prefere python.exe (console) do .venv local; pythonw.exe nao serve para subprocessos com saida
    for cand in (
        os.path.join(BASE_DIR, ".venv", "Scripts", "python.exe"),
        os.path.join(BASE_DIR, ".venv", "bin", "python"),
    ):
        if os.path.exists(cand):
            return cand
    exe = sys.executable
    if os.path.basename(exe).lower() == "pythonw.exe":
        console = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.exists(console):
            return console
    return exe


VENV_PYTHON = find_python()

CONFIG_FILE = os.path.join(BASE_DIR, ".gui_config.txt")
KEYS_FILE = os.path.join(BASE_DIR, ".gui_keys.json")
DIR_CONFIG_FILE = os.path.join(BASE_DIR, ".gui_last_dir.txt")
QUEUE_FILE = os.path.join(BASE_DIR, ".gui_queue.json")
COMPLETED_FILE = os.path.join(BASE_DIR, ".gui_completed.json")
PREFS_FILE = os.path.join(BASE_DIR, ".gui_prefs.json")

API_KEY_PROVIDERS = ("gemini", "openai", "anthropic")
PROVIDER_PRIMARY_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
}
VALID_EFFORTS = (
    "medium",
    "low",
    "high",
    "max",
    "none (--no-thinking)",
    "(Padrão)",
)

PROMPT_DEFAULT_LABEL = "(Padrão)"
PROMPT_PRESETS = (
    PROMPT_DEFAULT_LABEL,
    "prompt_template.json",
    "prompt_md.prompt.md",
    "prompt_template_sample.txt",
)
SAMPLE_PARAGRAPHS_MIN = 1
SAMPLE_PARAGRAPHS_MAX = 50
SAMPLE_PARAGRAPHS_DEFAULT = 10

_PROMPT_SECTIONS = ("user", "system", "style")
_USER_TEMPLATE_PLACEHOLDERS = ("text", "language", "crlf")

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
    "glossary_path": "",
    "glossary_auto": False,
    "prompt_arg": "",
    "test_num": SAMPLE_PARAGRAPHS_DEFAULT,
    "batch_api": False,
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
ACTION_BTN_SAMPLE_BG = "#ffffff"
ACTION_BTN_SAMPLE_FG = "#005cba"

CLOSE_WAIT_TIMEOUT_S = 5.0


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
    glossary_path: str = ""
    glossary_auto: bool = False
    prompt_arg: str = ""
    test_num: int = SAMPLE_PARAGRAPHS_DEFAULT
    batch_api: bool = False


_UNSET = object()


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
    "Google Gemini API": [
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-1.5-flash",
        "gemini-1.5-pro",
    ],
    "Google Tradutor (Grátis / Sem API Key)": [],
    "OpenAI (API Key)": ["gpt-6-luna", "gpt-5-mini", "o3-mini", "gpt-4o", "o1"],
    "Claude (Anthropic API Key)": [
        "claude-sonnet-5",
        "claude-3-7-sonnet-20250219",
        "claude-3-5-sonnet-20241022",
        "claude-3-5-haiku-20241022",
    ],
}

STATUS_ICON = {
    STATUS_PENDENTE: "\u23f3",
    STATUS_TRADUZINDO: "\u25b6",
    STATUS_PAUSADO: "\u23f8",
    STATUS_CONCLUIDO: "\u2714",
    STATUS_ERRO: "\u2716",
    STATUS_CANCELADO: "\u23f9",
}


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


def load_saved_key():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return f.read().strip()
        except Exception:
            pass
    return ""


def save_saved_keys(keys, filepath=None):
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
        tmp_path = f"{path}.tmp"
        if os.name == "posix":
            fd = os.open(
                tmp_path,
                os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                0o600,
            )
            try:
                os.chmod(tmp_path, 0o600)
            except Exception:
                pass
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        else:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
        if os.name == "posix":
            try:
                os.chmod(path, 0o600)
            except Exception:
                pass
    except Exception:
        pass


def load_saved_keys(filepath=None, legacy_filepath=None, default_provider="gemini"):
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
            save_saved_keys(migrated, filepath=path)
            return migrated
    return {}


def load_saved_dir():
    """Recupera o ultimo diretorio utilizado para abrir livros."""
    if os.path.exists(DIR_CONFIG_FILE):
        try:
            with open(DIR_CONFIG_FILE, "r", encoding="utf-8") as f:
                d = f.read().strip()
                if os.path.isdir(d):
                    return d
        except Exception:
            pass
    test_books = os.path.join(BASE_DIR, "test_books")
    if os.path.isdir(test_books):
        return test_books
    return BASE_DIR


def save_last_dir(directory):
    """Salva o ultimo diretorio selecionado para as proximas aberturas."""
    try:
        if directory and os.path.isdir(directory):
            with open(DIR_CONFIG_FILE, "w", encoding="utf-8") as f:
                f.write(directory.strip())
    except Exception:
        pass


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
            "glossary_auto",
            "batch_api",
        ):
            val = data.get(key)
            if isinstance(val, bool):
                prefs[key] = val
        folder_id = data.get("gdrive_folder_id")
        if isinstance(folder_id, str):
            prefs["gdrive_folder_id"] = folder_id.strip()
        glossary_path = data.get("glossary_path")
        if isinstance(glossary_path, str):
            prefs["glossary_path"] = glossary_path.strip()
        prompt_arg = data.get("prompt_arg")
        if isinstance(prompt_arg, str):
            cleaned_prompt = prompt_arg.strip()
            prefs["prompt_arg"] = (
                "" if cleaned_prompt == PROMPT_DEFAULT_LABEL else cleaned_prompt
            )
        if "test_num" in data:
            prefs["test_num"] = clamp_test_num(data.get("test_num"))
        return prefs
    except Exception:
        return dict(DEFAULT_GUI_PREFS)


def save_prefs(prefs, filepath=None):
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
        glossary_path = prefs.get("glossary_path", DEFAULT_GUI_PREFS["glossary_path"])
        glossary_path = glossary_path.strip() if isinstance(glossary_path, str) else ""
        prompt_arg = prefs.get("prompt_arg", DEFAULT_GUI_PREFS["prompt_arg"])
        prompt_arg = prompt_arg.strip() if isinstance(prompt_arg, str) else ""
        if prompt_arg == PROMPT_DEFAULT_LABEL:
            prompt_arg = ""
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
            "glossary_path": glossary_path,
            "glossary_auto": bool(
                prefs.get("glossary_auto", DEFAULT_GUI_PREFS["glossary_auto"])
            ),
            "prompt_arg": prompt_arg,
            "test_num": clamp_test_num(
                prefs.get("test_num", DEFAULT_GUI_PREFS["test_num"])
            ),
            "batch_api": bool(prefs.get("batch_api", DEFAULT_GUI_PREFS["batch_api"])),
        }
        tmp_path = f"{path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        pass


def clamp_test_num(value, default=SAMPLE_PARAGRAPHS_DEFAULT):
    """Normaliza a quantidade de paragrafos da amostra para [1, 50]."""
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return max(SAMPLE_PARAGRAPHS_MIN, min(SAMPLE_PARAGRAPHS_MAX, parsed))


def engine_capabilities(engine):
    """Capacidades de qualidade e lote suportadas por cada motor da GUI.

    Alinhado com book_maker/cli.py:
    - glossary / glossary_auto: rotas OpenAI e Codex (SUPPORTS_GLOSSARY)
    - prompt: rotas LLM via make_book.py (Codex, OpenAI, Gemini, Claude)
    - batch_api: apenas Claude / Anthropic (SUPPORTS_MESSAGE_BATCHES)
    - sample_preview: qualquer rota executada via make_book.py (exceto Antigravity)
    """
    eng = str(engine or "")
    is_codex = "Codex" in eng
    is_openai = "OpenAI" in eng
    is_claude = "Claude" in eng
    is_gemini = "Gemini" in eng
    is_google = "Grátis" in eng or "Gratis" in eng
    is_antigravity = "Antigravity" in eng
    return {
        "glossary": is_codex or is_openai,
        "glossary_auto": is_codex or is_openai,
        "prompt": is_codex or is_openai or is_gemini or is_claude,
        "batch_api": is_claude,
        "sample_preview": not is_antigravity,
        "is_google": is_google,
        "is_antigravity": is_antigravity,
    }


def resolve_prompt_arg(prompt_value, base_dir=BASE_DIR):
    """Resolve preset ou caminho de prompt; retorna '' quando padrao/vazio."""
    raw = str(prompt_value or "").strip()
    if not raw or raw == PROMPT_DEFAULT_LABEL:
        return ""
    lowered = raw.lower()
    if lowered.endswith((".json", ".txt", ".md")) and not os.path.isabs(raw):
        if os.path.exists(raw):
            return raw
        candidate = os.path.join(base_dir, raw)
        if os.path.exists(candidate):
            return candidate
    return raw


def _fallback_parse_prompt_arg(prompt_arg, announce=False):
    """Fallback stdlib com a mesma validacao de book_maker.cli.parse_prompt_arg."""
    if prompt_arg is None:
        return None
    lowered = prompt_arg.lower()
    is_path_shaped = lowered.endswith((".json", ".txt", ".md"))
    if lowered.endswith(".md") and os.path.exists(prompt_arg):
        with open(prompt_arg, encoding="utf-8") as f:
            prompt = parse_prompt_markdown(f.read(), prompt_arg)
    elif not is_path_shaped:
        try:
            prompt = json.loads(prompt_arg)
        except json.JSONDecodeError:
            prompt = {"user": prompt_arg}
    elif os.path.exists(prompt_arg):
        if lowered.endswith(".txt"):
            with open(prompt_arg, encoding="utf-8") as f:
                prompt = {"user": f.read()}
        else:
            with open(prompt_arg, encoding="utf-8") as f:
                prompt = json.load(f)
    else:
        raise FileNotFoundError(f"{prompt_arg} not found")

    if prompt is None or not isinstance(prompt, dict):
        raise ValueError("prompt must be an object carrying a `user` key")
    if not prompt.get("user"):
        raise ValueError("prompt must contain the key of `user`")
    if (prompt.keys() - set(_PROMPT_SECTIONS)) != set():
        raise ValueError(
            "prompt can only contain the keys of `user`, `system` and `style`"
        )
    if "{text}" not in prompt["user"]:
        raise ValueError("prompt must contain `{text}`")

    template = prompt["user"]
    try:
        fields = [
            f for _, f, _, _ in string.Formatter().parse(template) if f is not None
        ]
    except ValueError as err:
        raise ValueError(
            f"prompt's `user` template is not a usable format string ({err})"
        ) from err
    for field in fields:
        root = field.split(".")[0].split("[")[0]
        if field != root or root not in _USER_TEMPLATE_PLACEHOLDERS:
            raise ValueError(
                f"prompt's `user` template names {{{field}}}, which no run can fill."
            )
    try:
        template.format(**dict.fromkeys(_USER_TEMPLATE_PLACEHOLDERS, ""))
    except Exception as err:
        raise ValueError(
            f"prompt's `user` template is not a usable format string ({err})"
        ) from err
    return prompt


def validate_glossary_file(glossary_path):
    """Valida arquivo de glossario via Glossary.from_file().

    Retorna (Glossary|None, mensagem_erro_pt_br|None).
    """
    path = str(glossary_path or "").strip()
    if not path:
        return None, None
    if not os.path.isfile(path):
        return None, f"Arquivo de glossário não encontrado:\n{path}"
    try:
        glossary = Glossary.from_file(path)
    except ValueError as err:
        return (
            None,
            "Glossário inválido: cada linha deve usar o formato 'termo -> tradução' "
            f"(ou 'termo → tradução').\nDetalhe: {err}",
        )
    except (OSError, UnicodeDecodeError) as err:
        return None, f"Não foi possível ler o arquivo de glossário:\n{err}"
    return glossary, None


def validate_prompt_input(prompt_value, base_dir=BASE_DIR):
    """Valida prompt via parse_prompt_arg(..., announce=False).

    Retorna (dict|None, mensagem_erro_pt_br|None).
    """
    resolved = resolve_prompt_arg(prompt_value, base_dir=base_dir)
    if not resolved:
        return None, None
    parser_fn = _CLI_PARSE_PROMPT_ARG or _fallback_parse_prompt_arg
    try:
        parsed = parser_fn(resolved, announce=False)
    except FileNotFoundError:
        return None, f"Arquivo de prompt não encontrado:\n{resolved}"
    except json.JSONDecodeError as err:
        return None, f"Arquivo ou JSON de prompt inválido:\n{err}"
    except ValueError as err:
        detail = str(err)
        if "`{text}`" in detail or "{text}" in detail:
            return (
                None,
                "Prompt inválido: o campo `user` precisa conter o marcador obrigatório {text}.\n"
                f"Detalhe: {detail}",
            )
        return None, f"Prompt personalizado inválido:\n{detail}"
    except (OSError, UnicodeDecodeError) as err:
        return None, f"Não foi possível ler o arquivo de prompt:\n{err}"
    return parsed, None


def validate_quality_inputs(
    engine, glossary_path="", prompt_value="", base_dir=BASE_DIR
):
    """Valida glossario e prompt apenas quando suportados pelo motor ativo.

    Retorna lista de mensagens de erro em portugues (vazia se tudo estiver valido).
    """
    caps = engine_capabilities(engine)
    errors = []
    if caps["glossary"] and str(glossary_path or "").strip():
        _, err = validate_glossary_file(glossary_path)
        if err:
            errors.append(err)
    if caps["prompt"] and resolve_prompt_arg(prompt_value, base_dir=base_dir):
        _, err = validate_prompt_input(prompt_value, base_dir=base_dir)
        if err:
            errors.append(err)
    return errors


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


# A run que parou por causa do provedor (chave, modelo, permissao, conexao)
# ou por um trecho que nao voltou inteiro imprime uma linha estavel
# (book_maker/run_status.py). Aqui ela vira o rotulo da fila: nunca "sucesso".
STOP_PREFIX = "BBM_STATUS:"
STOP_NOTES = {
    "paused": "Pausado: reconecte ou ajuste o provedor",
    "incomplete": "Trecho incompleto",
    # Nao vem do motor: e o aviso local de PDF -> EPUB quando o source.md foi editado.
    "edited": "Pausado: source.md editado - escolha continuar com ele ou gerar bundle novo",
}
ENGINE_STOP_WORDS = ("paused", "incomplete")


def parse_stop_status(line):
    """'paused' ou 'incomplete' se a linha for o aviso de parada, senao None."""
    text = (line or "").strip()
    if not text.startswith(STOP_PREFIX):
        return None
    word = text[len(STOP_PREFIX) :].strip().split(" ", 1)[0]
    return word if word in ENGINE_STOP_WORDS else None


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


def save_queue_state(items, filepath=None):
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
        tmp_path = f"{path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(serialized, f, ensure_ascii=False, indent=2)
        if os.path.exists(path):
            os.replace(tmp_path, path)
        else:
            os.rename(tmp_path, path)
    except Exception:
        pass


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


def save_completed_state(items, filepath=None):
    """Persiste a lista de livros concluidos no disco."""
    path = filepath or COMPLETED_FILE
    try:
        tmp_path = f"{path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
        if os.path.exists(path):
            os.replace(tmp_path, path)
        else:
            os.rename(tmp_path, path)
    except Exception:
        pass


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
):
    """Monta a linha de comando do make_book.py para um unico livro.

    Funcao pura (sem Tk) para ser testada isoladamente: dado o motor
    escolhido na combobox, o idioma e as flags, retorna a lista de
    argumentos exatamente como seria passada ao subprocess.Popen.
    """
    cmd = [
        python_exe,
        os.path.join(BASE_DIR, "make_book.py"),
        "--book_name",
        book_path,
        "--language",
        lang or "pt-br",
    ]

    use_resume = has_checkpoint and resume_wanted
    caps = engine_capabilities(engine)
    ext = os.path.splitext(book_path)[1].lower()

    key_value = str(api_key or "").strip()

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
        if not model:
            model = "claude-sonnet-5"

    if model and not ("Grátis" in engine or "Gratis" in engine):
        cmd.extend(["--model", model])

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

    resolved_prompt = resolve_prompt_arg(prompt_arg)
    if resolved_prompt and caps["prompt"]:
        cmd.extend(["--prompt", resolved_prompt])

    use_batch_api = bool(
        batch_api and caps["batch_api"] and not test_mode and ext in (".epub", ".md")
    )
    if use_batch_api:
        cmd.append("--batch-api")

    if use_resume:
        cmd.append("--resume")
    elif test_mode:
        cmd.append("--test")
        if test_num is not None:
            cmd.extend(["--test_num", str(clamp_test_num(test_num))])

    if single_mode:
        cmd.append("--single_translate")

    if optimize_batches and not test_mode:
        is_llm = any(x in engine for x in ("Codex", "OpenAI", "Gemini", "Claude"))
        is_parallel_api = (
            any(x in engine for x in ("OpenAI", "Gemini", "Claude"))
            and not use_batch_api
        )
        if is_llm:
            if ext == ".epub":
                cmd.extend(["--max-batch-units", "32"])
                if "Codex" in engine:
                    cmd.extend(["--accumulated_num", "2400"])
                elif is_parallel_api:
                    cmd.extend(["--parallel-workers", str(parallel_workers or 4)])
            elif ext == ".md":
                cmd.extend(["--batch_size", "20"])
                if is_parallel_api:
                    cmd.extend(["--parallel-workers", str(parallel_workers or 4)])
            elif ext in (".txt", ".pdf"):
                cmd.extend(["--batch_size", "20"])

    return cmd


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
    )
    if batch_api and engine_capabilities(engine)["batch_api"]:
        cmd.append("--batch-api")
    return cmd + pej.pdf_route_args(settings)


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


def run_pdf_preflight(python_exe, parser, runner=subprocess.run):
    """Confere extra PDF, modelos e Pandoc no Python que fara a conversao.

    Nao instala nada. Falha ao conferir vira um item "faltando" explicito.
    """
    try:
        result = runner(
            [
                python_exe,
                "-m",
                "book_maker.pipeline.pdf_convert",
                "--check",
                "--pdf-parser",
                parser,
            ],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            env=pej.child_environment(os.environ, pej.PdfEpubSettings(parser=parser)),
        )
        lines = [
            ln
            for ln in (result.stdout or "").splitlines()
            if ln.strip().startswith("{")
        ]
        return pej.PreflightReport.from_dict(json.loads(lines[-1]))
    except Exception as err:
        return pej.PreflightReport(
            missing=[
                pej.Missing(
                    "Verificacao dos requisitos", f"nao foi possivel executar: {err}"
                )
            ]
        )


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


def get_artifacts_to_cleanup(book_path, translated_path):
    """Lista todos os arquivos temporarios e o livro original para exclusao.

    Garante estritamente que o livro traduzido (e outras saidas finais)
    NUNCA sejam incluidos na lista de exclusao.
    """
    if not translated_path:
        return []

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
    batch_dir = os.path.join(BASE_DIR, "batch_files")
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


GDRIVE_FOLDER_ID_ENV = "BOOKCONVERTER_GDRIVE_FOLDER_ID"
GDRIVE_BIN_ENV = "BOOKCONVERTER_GDRIVE_BIN"
GDRIVE_FOLDER_ID = ""
GDRIVE_UPLOAD_TIMEOUT = 300


def get_gdrive_folder_id():
    env_val = os.environ.get(GDRIVE_FOLDER_ID_ENV, "").strip()
    if env_val:
        return env_val
    return (GDRIVE_FOLDER_ID or "").strip()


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

    resolved_folder_id = (
        get_gdrive_folder_id() if folder_id is None else str(folder_id).strip()
    )
    if not resolved_folder_id:
        _log(
            f"[AVISO GDRIVE] Pasta de destino nao configurada. Informe o ID em "
            f"'Pasta Google Drive (ID):' nas opcoes ou defina a variavel de ambiente {GDRIVE_FOLDER_ID_ENV}.\n"
        )
        return False

    gdrive_bin = find_gdrive_cmd()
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


def cleanup_translation_artifacts(book_path, translated_path, log_callback=None):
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

    files_to_delete = get_artifacts_to_cleanup(book_path, translated_path)
    if not files_to_delete:
        _log("[LIMPEZA] Nenhum arquivo temporario ou original precisou ser removido.\n")
        return [], []

    import time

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


class PdfEpubDialog(tk.Toplevel):
    """Ficha 'Transformar em EPUB' de um PDF da fila. So le/grava parametros tipados."""

    def __init__(self, app, item):
        super().__init__(app)
        self.app = app
        self.item = item
        self._busy = False
        self.title("Transformar em EPUB")
        self.resizable(False, False)
        self.transient(app)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        current = (
            pej.PdfEpubSettings.from_dict(item.get("pdf_epub")) or pej.PdfEpubSettings()
        )
        self.mode_var = tk.StringVar(
            value=current.mode if current.mode != pej.MODE_SAMPLE else pej.MODE_CONVERT
        )
        self.parser_var = tk.StringVar(value=current.parser)
        self.pages_var = tk.StringVar(value=current.pages)
        self.ocr_var = tk.BooleanVar(value=current.ocr)
        self.ocr_lang_var = tk.StringVar(value=current.ocr_lang)
        self.src_lang_var = tk.StringVar(value=current.source_language)

        body = ttk.Frame(self, padding=12)
        body.pack(fill=tk.BOTH, expand=True)
        ttk.Label(
            body, text=os.path.basename(item["path"]), font=("Segoe UI", 9, "bold")
        ).pack(anchor=tk.W)
        ttk.Label(
            body,
            text="O texto e extraido localmente (Docling). OCR vem desligado.",
            foreground="gray",
        ).pack(anchor=tk.W, pady=(0, 6))

        for mode in (pej.MODE_CONVERT, pej.MODE_TRANSLATE):
            ttk.Radiobutton(
                body, text=pej.MODE_LABELS[mode], value=mode, variable=self.mode_var
            ).pack(anchor=tk.W)
        ttk.Label(
            body,
            text="Sem traduzir: EPUB no idioma original, sem chave e sem enviar nada a IA.",
            foreground="gray",
        ).pack(anchor=tk.W)

        prow = ttk.Frame(body)
        prow.pack(fill=tk.X, pady=(8, 2))
        ttk.Label(prow, text="Motor:", width=10).pack(side=tk.LEFT)
        ttk.Radiobutton(
            prow,
            text="Docling local (padrao)",
            value=pej.PARSER_DOCLING,
            variable=self.parser_var,
        ).pack(side=tk.LEFT)
        ttk.Radiobutton(
            prow,
            text="Datalab (envia o PDF; pago)",
            value=pej.PARSER_DATALAB,
            variable=self.parser_var,
        ).pack(side=tk.LEFT, padx=(8, 0))

        grow = ttk.Frame(body)
        grow.pack(fill=tk.X, pady=2)
        ttk.Label(grow, text="Paginas:", width=10).pack(side=tk.LEFT)
        ttk.Entry(grow, textvariable=self.pages_var, width=14).pack(side=tk.LEFT)
        ttk.Label(
            grow,
            text="  (vazio = livro todo; amostra: 1-2; numero real da pagina no arquivo)",
            foreground="gray",
        ).pack(side=tk.LEFT)

        orow = ttk.Frame(body)
        orow.pack(fill=tk.X, pady=2)
        self.ocr_check = ttk.Checkbutton(
            orow, text="Ativar OCR (paginas escaneadas)", variable=self.ocr_var
        )
        self.ocr_check.pack(side=tk.LEFT)
        ttk.Label(orow, text="  Idioma do OCR:").pack(side=tk.LEFT)
        self.ocr_lang_entry = ttk.Entry(orow, textvariable=self.ocr_lang_var, width=12)
        self.ocr_lang_entry.pack(side=tk.LEFT)

        lrow = ttk.Frame(body)
        lrow.pack(fill=tk.X, pady=2)
        ttk.Label(lrow, text="Idioma do livro:", width=14).pack(side=tk.LEFT)
        ttk.Entry(lrow, textvariable=self.src_lang_var, width=12).pack(side=tk.LEFT)
        ttk.Label(
            lrow,
            text="  (opcional, ex.: en; vai no metadado do EPUB)",
            foreground="gray",
        ).pack(side=tk.LEFT)

        self.status_lbl = ttk.Label(body, text="", foreground="gray")
        self.status_lbl.pack(anchor=tk.W, pady=(8, 0))

        brow = ttk.Frame(body)
        brow.pack(fill=tk.X, pady=(8, 0))
        self.btn_sample = ttk.Button(
            brow, text="Testar ate 2 paginas", command=self._sample
        )
        self.btn_sample.pack(side=tk.LEFT)
        self.btn_check = ttk.Button(
            brow, text="Verificar requisitos", command=self._check
        )
        self.btn_check.pack(side=tk.LEFT, padx=(6, 0))
        self.btn_save = ttk.Button(brow, text="Salvar na fila", command=self._save)
        self.btn_save.pack(side=tk.RIGHT)
        self.btn_clear = ttk.Button(brow, text="Remover ficha", command=self._clear)
        self.btn_clear.pack(side=tk.RIGHT, padx=(0, 6))
        self._action_buttons = [
            self.btn_sample,
            self.btn_check,
            self.btn_save,
            self.btn_clear,
        ]

        self.parser_var.trace_add("write", self._on_parser_change)
        self._on_parser_change()

    def _on_close(self):
        if getattr(self, "_busy", False) or getattr(self.app, "sample_running", False):
            return
        self.destroy()

    def destroy(self):
        if getattr(self.app, "_pdf_epub_dialog", None) is self:
            self.app._pdf_epub_dialog = None
        try:
            self.grab_release()
        except Exception:
            pass
        super().destroy()

    def _on_parser_change(self, *_args):
        if self.parser_var.get() == pej.PARSER_DATALAB:
            self.ocr_var.set(False)
            self.ocr_lang_var.set("")
            self.ocr_check.configure(state=tk.DISABLED)
            self.ocr_lang_entry.configure(state=tk.DISABLED)
        else:
            self.ocr_check.configure(state=tk.NORMAL)
            self.ocr_lang_entry.configure(state=tk.NORMAL)

    def set_busy(self, busy, status_text=""):
        self._busy = bool(busy)
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        state = tk.DISABLED if self._busy else tk.NORMAL
        for btn in getattr(self, "_action_buttons", ()):
            btn.configure(state=state)
        status_lbl = getattr(self, "status_lbl", None)
        if status_lbl is not None:
            status_lbl.configure(text=status_text if self._busy else "")

    def _settings(self, mode=None):
        return pej.PdfEpubSettings(
            mode=mode or self.mode_var.get(),
            parser=self.parser_var.get(),
            pages=self.pages_var.get().strip(),
            ocr=self.ocr_var.get(),
            ocr_lang=self.ocr_lang_var.get().strip(),
            source_language=self.src_lang_var.get().strip(),
        )

    def _save(self):
        settings = self._settings()
        problems = pej.validate_settings(
            settings,
            page_count=pej.pdf_page_count(self.item["path"]),
            environ=os.environ,
            datalab_confirmed=True,
        )
        if problems:
            messagebox.showerror(
                "Parametros invalidos", "\n".join(problems), parent=self
            )
            return
        self.item["pdf_epub"] = settings.to_dict()
        save_queue_state(self.app.book_queue)
        self.app._refresh_queue_view()
        self.destroy()

    def _clear(self):
        self.item.pop("pdf_epub", None)
        save_queue_state(self.app.book_queue)
        self.app._refresh_queue_view()
        self.destroy()

    def _check(self):
        if getattr(self, "_busy", False):
            return
        parser = self.parser_var.get()
        self.set_busy(True, "Verificando requisitos do PDF...")

        def work():
            report = run_pdf_preflight(VENV_PYTHON, parser)
            log_queue = getattr(self.app, "log_queue", None)
            if log_queue is not None:
                log_queue.put(("pdf_preflight_done", self, report))
            else:
                try:
                    self.after(0, self._on_preflight_done, report)
                except Exception:
                    pass

        threading.Thread(target=work, daemon=True).start()

    def _on_preflight_done(self, report):
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        self.set_busy(False)
        notes = "\n".join(report.notes)
        body = report.text() + (f"\n\n{notes}" if notes else "")
        messagebox.showinfo("Requisitos do PDF", body, parent=self)

    def _sample(self):
        self.app.run_sample(self.item["path"], self._settings(pej.MODE_SAMPLE))


class PromptEditorDialog(tk.Toplevel):
    """Dialogo rapido para editar secoes system, style e user de um prompt personalizado."""

    DEFAULT_USER_TEMPLATE = (
        "Translate the following paragraphs into {language}.\n\n{text}"
    )

    def __init__(self, app, initial_prompt=""):
        super().__init__(app)
        self.app = app
        self.result_prompt = None
        self.title("Editar Prompt Personalizado")
        self.geometry("560x440")
        self.minsize(460, 360)
        self.transient(app)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        parsed = {}
        if initial_prompt:
            cfg, _ = validate_prompt_input(initial_prompt)
            if isinstance(cfg, dict):
                parsed = cfg

        body = ttk.Frame(self, padding=12)
        body.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            body,
            text="Edite as instruções do prompt. O campo Usuário precisa conter {text}.",
            foreground="gray",
        ).pack(anchor=tk.W, pady=(0, 8))

        ttk.Label(body, text="System (papel do tradutor — opcional):").pack(anchor=tk.W)
        self.system_text = tk.Text(body, height=3, wrap=tk.WORD, font=("Segoe UI", 9))
        self.system_text.pack(fill=tk.X, pady=(2, 8))
        if parsed.get("system"):
            self.system_text.insert("1.0", str(parsed["system"]))

        ttk.Label(body, text="Style (tom/estilo — opcional):").pack(anchor=tk.W)
        self.style_text = tk.Text(body, height=3, wrap=tk.WORD, font=("Segoe UI", 9))
        self.style_text.pack(fill=tk.X, pady=(2, 8))
        if parsed.get("style"):
            self.style_text.insert("1.0", str(parsed["style"]))

        ttk.Label(
            body, text="User (obrigatório — use {text} e opcionalmente {language}):"
        ).pack(anchor=tk.W)
        self.user_text = tk.Text(body, height=5, wrap=tk.WORD, font=("Consolas", 9))
        self.user_text.pack(fill=tk.BOTH, expand=True, pady=(2, 8))
        self.user_text.insert(
            "1.0", str(parsed.get("user") or self.DEFAULT_USER_TEMPLATE)
        )

        self.error_lbl = ttk.Label(body, text="", foreground="#b00020", wraplength=520)
        self.error_lbl.pack(anchor=tk.W, fill=tk.X, pady=(0, 6))

        btn_row = ttk.Frame(body)
        btn_row.pack(fill=tk.X)
        ttk.Button(
            btn_row, text="Salvar como JSON...", command=self._save_to_file
        ).pack(side=tk.LEFT)
        ttk.Button(btn_row, text="Cancelar", command=self.destroy).pack(side=tk.RIGHT)
        ttk.Button(btn_row, text="Aplicar", command=self._apply).pack(
            side=tk.RIGHT, padx=(0, 6)
        )

    def _build_payload(self):
        payload = {}
        sys_val = self.system_text.get("1.0", "end-1c").strip()
        style_val = self.style_text.get("1.0", "end-1c").strip()
        user_val = self.user_text.get("1.0", "end-1c").strip()
        if sys_val:
            payload["system"] = sys_val
        if style_val:
            payload["style"] = style_val
        payload["user"] = user_val
        serialized = json.dumps(payload, ensure_ascii=False)
        _, err = validate_prompt_input(serialized)
        if err:
            self.error_lbl.configure(text=err)
            return None, None
        self.error_lbl.configure(text="")
        return payload, serialized

    def _apply(self):
        _, serialized = self._build_payload()
        if not serialized:
            return
        self.result_prompt = serialized
        self.destroy()

    def _save_to_file(self):
        payload, _ = self._build_payload()
        if payload is None:
            return
        target = filedialog.asksaveasfilename(
            parent=self,
            title="Salvar arquivo de prompt JSON",
            defaultextension=".json",
            filetypes=[("Prompt JSON (*.json)", "*.json"), ("Todos (*.*)", "*.*")],
            initialdir=getattr(self.app, "last_dir", BASE_DIR),
        )
        if not target:
            return
        try:
            with open(target, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
                f.write("\n")
        except OSError as err:
            self.error_lbl.configure(text=f"Erro ao salvar arquivo: {err}")
            return
        self.result_prompt = target
        self.destroy()


class SamplePreviewDialog(tk.Toplevel):
    """Resumo somente leitura exibido ao concluir uma amostra (--test --test_num)."""

    def __init__(self, app, output_path, paragraph_count, source_path=""):
        super().__init__(app)
        self.app = app
        self.output_path = str(output_path or "")
        self.paragraph_count = clamp_test_num(paragraph_count)
        self.source_path = str(source_path or "")

        self.title("Prévia da Amostra Concluída")
        self.resizable(False, False)
        self.transient(app)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        body = ttk.Frame(self, padding=14)
        body.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            body,
            text="Amostra traduzida com sucesso!",
            font=("Segoe UI", 10, "bold"),
            foreground="#1b6e2d",
        ).pack(anchor=tk.W, pady=(0, 6))

        if self.source_path:
            ttk.Label(
                body,
                text=f"Livro original: {os.path.basename(self.source_path)}",
            ).pack(anchor=tk.W, pady=(0, 2))

        self.count_lbl = ttk.Label(
            body,
            text=f"Parágrafos traduzidos na amostra: {self.paragraph_count}",
            font=("Segoe UI", 9, "bold"),
        )
        self.count_lbl.pack(anchor=tk.W, pady=(0, 8))

        ttk.Label(body, text="Arquivo da amostra gerado:").pack(anchor=tk.W)
        self.path_var = tk.StringVar(
            value=self.output_path or "(Arquivo não localizado no disco)"
        )
        self.path_entry = ttk.Entry(
            body, textvariable=self.path_var, width=62, state="readonly"
        )
        self.path_entry.pack(fill=tk.X, pady=(2, 8))

        ttk.Label(
            body,
            text=(
                "A fila permaneceu intacta, nenhum arquivo original foi apagado "
                "e nada foi enviado ao Google Drive."
            ),
            foreground="gray",
            wraplength=460,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 12))

        btn_row = ttk.Frame(body)
        btn_row.pack(fill=tk.X)
        has_file = bool(self.output_path and os.path.exists(self.output_path))
        self.btn_open_file = ttk.Button(
            btn_row,
            text="Abrir Arquivo",
            command=self._open_file,
            state=tk.NORMAL if has_file else tk.DISABLED,
        )
        self.btn_open_file.pack(side=tk.LEFT)
        self.btn_open_folder = ttk.Button(
            btn_row,
            text="Abrir Pasta",
            command=self._open_folder,
            state=tk.NORMAL if self.output_path else tk.DISABLED,
        )
        self.btn_open_folder.pack(side=tk.LEFT, padx=(8, 0))
        self.btn_close = ttk.Button(btn_row, text="Fechar", command=self.destroy)
        self.btn_close.pack(side=tk.RIGHT)

    def _open_file(self):
        if not self.output_path or not os.path.exists(self.output_path):
            messagebox.showerror(
                "Erro",
                f"Arquivo não encontrado no disco:\n{self.output_path}",
                parent=self,
            )
            return
        try:
            _open_file_in_os(self.output_path)
        except Exception as err:
            messagebox.showerror(
                "Erro", f"Não foi possível abrir o arquivo:\n{err}", parent=self
            )

    def _open_folder(self):
        if not self.output_path:
            return
        try:
            _open_folder_in_os(self.output_path)
        except Exception as err:
            messagebox.showerror(
                "Erro", f"Não foi possível abrir a pasta:\n{err}", parent=self
            )


class TranslatorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Bilingual Book Maker - Tradutor com IA (Fila de Livros)")
        self.geometry("820x700")
        self.minsize(700, 580)

        # Style
        self.style = ttk.Style(self)
        try:
            self.style.theme_use("vista")
        except Exception:
            pass
        try:
            self.style.configure(
                "Green.Horizontal.TProgressbar",
                background="#2e7d32",
                troughcolor="#e1e2e4",
            )
        except Exception:
            pass

        self.log_queue = queue.Queue()
        self.running_proc = None
        self.stop_requested = False
        self.pause_requested = False
        self.queue_running = False
        self.queue_checking = False
        self.sample_running = False
        self.gdrive_uploading = False
        self._controls_locked = False
        self._pdf_epub_dialog = None
        self._active_run_config = None
        self.paused = False
        # Cada item: {"path": str, "status": str, "percent": int|None}
        self.book_queue = load_saved_queue()
        self.completed_books = load_saved_completed()
        self.last_dir = load_saved_dir()

        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self._drain_after_id = None
        self._sash_initialized = False
        self._log_min_height = 120
        self._upper_min_height = 180

        self.create_widgets()
        self._refresh_queue_view()
        self._refresh_completed_view()
        self._update_run_button_label()
        self._drain_after_id = self.after(100, self._drain_log_queue)
        self.log(f"Python usado para traduzir: {VENV_PYTHON}\n")

    def _bind_dynamic_wrap(self, container, label, padding=16, min_wrap=120):
        def _update_wrap(event):
            width = max(min_wrap, event.width - padding)
            if int(label.cget("wraplength") or 0) != width:
                label.configure(wraplength=width)

        container.bind("<Configure>", _update_wrap, add="+")

    def _is_descendant(self, widget, ancestor):
        current = widget
        while current is not None:
            if current == ancestor:
                return True
            current = getattr(current, "master", None)
        return False

    def _on_upper_mousewheel(self, event):
        widget = getattr(event, "widget", None)
        if widget in (
            getattr(self, "queue_listbox", None),
            getattr(self, "completed_listbox", None),
            getattr(self, "log_text", None),
        ):
            return
        if not self._is_descendant(widget, self.upper_container):
            return
        if not hasattr(self, "upper_canvas"):
            return
        bbox = self.upper_canvas.bbox("all")
        if not bbox or bbox[3] <= self.upper_canvas.winfo_height():
            return
        if getattr(event, "num", None) == 4:
            delta = -1
        elif getattr(event, "num", None) == 5:
            delta = 1
        else:
            delta = -1 if event.delta > 0 else 1
        self.upper_canvas.yview_scroll(delta, "units")

    def _on_upper_focus_in(self, event=None):
        widget = getattr(event, "widget", None)
        if not isinstance(widget, tk.Misc):
            return
        upper_canvas = getattr(self, "upper_canvas", None)
        upper_frame = getattr(self, "upper_frame", None)
        if upper_canvas is None or upper_frame is None or widget == upper_frame:
            return
        if not self._is_descendant(widget, upper_frame):
            return
        try:
            bbox = upper_canvas.bbox("all")
            if not bbox:
                return
            total_h = bbox[3] - bbox[1]
            canvas_h = upper_canvas.winfo_height()
            if total_h <= canvas_h or canvas_h <= 1 or total_h <= 1:
                return
            widget_top = widget.winfo_rooty() - upper_frame.winfo_rooty()
            widget_h = widget.winfo_height() or widget.winfo_reqheight()
            widget_bottom = widget_top + widget_h
            y0, y1 = upper_canvas.yview()
            view_top = y0 * total_h
            view_bottom = y1 * total_h
            pad = 12
            if widget_top - pad < view_top:
                target_top = max(0.0, widget_top - pad)
                upper_canvas.yview_moveto(target_top / total_h)
            elif widget_bottom + pad > view_bottom:
                target_top = max(
                    0.0, min(total_h - canvas_h, widget_bottom + pad - canvas_h)
                )
                upper_canvas.yview_moveto(target_top / total_h)
        except tk.TclError:
            pass

    def _clamp_sash(self, event=None):
        if not hasattr(self, "paned") or len(self.paned.panes()) < 2:
            return
        total_h = self.paned.winfo_height()
        if total_h <= 1:
            return
        sash_pad = 8
        min_upper = min(
            self._upper_min_height,
            max(80, total_h - self._log_min_height - sash_pad),
        )
        max_sash = max(min_upper, total_h - self._log_min_height - sash_pad)
        try:
            if not self._sash_initialized:
                preferred_log = max(150, int(total_h * 0.28))
                target = max(
                    min_upper, min(max_sash, total_h - preferred_log - sash_pad)
                )
                self.paned.sashpos(0, target)
                self._sash_initialized = True
                return
            current = self.paned.sashpos(0)
            clamped = max(min_upper, min(max_sash, current))
            if clamped != current:
                self.paned.sashpos(0, clamped)
        except tk.TclError:
            pass

    def _is_log_at_bottom(self):
        log_text = getattr(self, "log_text", None)
        if log_text is None or not hasattr(log_text, "yview"):
            return True
        try:
            _, y1 = log_text.yview()
            return y1 >= 0.99
        except (tk.TclError, ValueError, TypeError):
            return True

    def _on_log_autoscroll_toggle(self):
        autoscroll_var = getattr(self, "log_autoscroll_var", None)
        if autoscroll_var is not None and autoscroll_var.get():
            log_text = getattr(self, "log_text", None)
            if log_text is not None:
                log_text.see(tk.END)

    def scroll_log_to_bottom(self):
        autoscroll_var = getattr(self, "log_autoscroll_var", None)
        if autoscroll_var is not None:
            autoscroll_var.set(True)
        log_text = getattr(self, "log_text", None)
        if log_text is not None:
            log_text.see(tk.END)

    def _append_log_text(self, text):
        if not text:
            return
        autoscroll_var = getattr(self, "log_autoscroll_var", None)
        autoscroll_enabled = (
            bool(autoscroll_var.get()) if autoscroll_var is not None else True
        )
        should_scroll = autoscroll_enabled and self._is_log_at_bottom()
        self.log_text.configure(state=tk.NORMAL)
        try:
            self.log_text.insert(tk.END, text)
            total_lines = int(self.log_text.index("end-1c").split(".")[0])
            if total_lines > 1500:
                self.log_text.delete("1.0", f"{total_lines - 1200}.0")
            if should_scroll:
                self.log_text.see(tk.END)
        finally:
            self.log_text.configure(state=tk.DISABLED)

    def clear_log(self):
        self.log_text.configure(state=tk.NORMAL)
        try:
            self.log_text.delete("1.0", tk.END)
        finally:
            self.log_text.configure(state=tk.DISABLED)

    def copy_log(self):
        content = self.log_text.get("1.0", "end-1c")
        self.clipboard_clear()
        if content:
            self.clipboard_append(content)
        self.update_idletasks()

    def create_widgets(self):
        main_frame = ttk.Frame(self, padding="10 10 10 10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        self.paned = ttk.PanedWindow(main_frame, orient=tk.VERTICAL)
        self.paned.pack(fill=tk.BOTH, expand=True)

        # Painel superior com rolagem vertical para caber em 700x580 e 150% DPI
        self.upper_container = ttk.Frame(self.paned)
        upper_scroll_area = ttk.Frame(self.upper_container)
        upper_scroll_area.pack(fill=tk.BOTH, expand=True)

        canvas_bg = self.style.lookup("TFrame", "background") or self.cget("bg")
        self.upper_canvas = tk.Canvas(
            upper_scroll_area,
            highlightthickness=0,
            borderwidth=0,
            bg=canvas_bg,
            height=320,
        )
        self.upper_scrollbar = ttk.Scrollbar(
            upper_scroll_area,
            orient=tk.VERTICAL,
            command=self.upper_canvas.yview,
        )
        self.upper_canvas.configure(yscrollcommand=self.upper_scrollbar.set)
        self.upper_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.upper_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.upper_frame = ttk.Frame(self.upper_canvas, padding="0 0 6 4")
        self._upper_window_id = self.upper_canvas.create_window(
            (0, 0), window=self.upper_frame, anchor="nw"
        )

        def _on_upper_frame_configure(_event):
            self.upper_canvas.configure(scrollregion=self.upper_canvas.bbox("all"))

        def _on_upper_canvas_configure(event):
            self.upper_canvas.itemconfigure(self._upper_window_id, width=event.width)

        self.upper_frame.bind("<Configure>", _on_upper_frame_configure, add="+")
        self.upper_canvas.bind("<Configure>", _on_upper_canvas_configure, add="+")
        self.bind("<FocusIn>", self._on_upper_focus_in, add="+")
        self.bind("<MouseWheel>", self._on_upper_mousewheel, add="+")
        self.bind("<Button-4>", self._on_upper_mousewheel, add="+")
        self.bind("<Button-5>", self._on_upper_mousewheel, add="+")

        # Abas: Fila de Tradu\u00e7\u00e3o e Livros Conclu\u00eddos
        self.notebook = ttk.Notebook(self.upper_frame)
        self.notebook.pack(fill=tk.X, pady=(0, 8))

        # Aba 1: Fila de Tradu\u00e7\u00e3o
        self.tab_queue = ttk.Frame(self.notebook, padding="8")
        self.notebook.add(
            self.tab_queue, text=" \U0001f4d6 Fila de Tradu\u00e7\u00e3o "
        )

        list_row = ttk.Frame(self.tab_queue)
        list_row.pack(fill=tk.X)

        self.queue_listbox = tk.Listbox(
            list_row, height=5, font=("Consolas", 9), selectmode=tk.EXTENDED
        )
        queue_scroll = ttk.Scrollbar(
            list_row, orient=tk.VERTICAL, command=self.queue_listbox.yview
        )
        self.queue_listbox.configure(yscrollcommand=queue_scroll.set)
        queue_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.queue_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.queue_listbox.bind(
            "<<ListboxSelect>>", lambda _e: self._sync_queue_toolbar_state()
        )
        self.queue_listbox.bind("<Double-Button-1>", self._on_queue_item_activate)
        self.queue_listbox.bind("<Return>", self._on_queue_item_activate)
        self.queue_listbox.bind(
            "<Delete>", lambda _e: (self.remove_selected(), "break")[1]
        )
        self.queue_listbox.bind("<Alt-Up>", lambda _e: (self.move_up(), "break")[1])
        self.queue_listbox.bind("<Alt-Down>", lambda _e: (self.move_down(), "break")[1])

        queue_btns = ttk.Frame(self.tab_queue)
        queue_btns.pack(fill=tk.X, pady=(6, 0))
        self.queue_btns = queue_btns
        for col in range(3):
            queue_btns.columnconfigure(col, weight=1, uniform="queue_btns")

        self.btn_add_files = ttk.Button(
            queue_btns, text="+ Adicionar Livros...", command=self.add_files
        )
        self.btn_add_files.grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=(0, 4))
        self.btn_remove_selected = ttk.Button(
            queue_btns, text="Remover Selecionado(s)", command=self.remove_selected
        )
        self.btn_remove_selected.grid(row=0, column=1, sticky="ew", padx=2, pady=(0, 4))
        self.btn_clear_queue = ttk.Button(
            queue_btns, text="Limpar Fila", command=self.clear_queue
        )
        self.btn_clear_queue.grid(
            row=0, column=2, sticky="ew", padx=(4, 0), pady=(0, 4)
        )
        self.btn_pdf_epub = ttk.Button(
            queue_btns, text="Transformar em EPUB...", command=self.open_pdf_epub_dialog
        )
        self.btn_pdf_epub.grid(row=1, column=0, sticky="ew", padx=(0, 4))
        self.btn_move_up = ttk.Button(
            queue_btns, text="\u25b2 Subir", command=self.move_up
        )
        self.btn_move_up.grid(row=1, column=1, sticky="ew", padx=2)
        self.btn_move_down = ttk.Button(
            queue_btns, text="\u25bc Descer", command=self.move_down
        )
        self.btn_move_down.grid(row=1, column=2, sticky="ew", padx=(4, 0))
        self._queue_action_buttons = [
            self.btn_add_files,
            self.btn_remove_selected,
            self.btn_clear_queue,
            self.btn_pdf_epub,
            self.btn_move_up,
            self.btn_move_down,
        ]

        self.queue_summary_lbl = ttk.Label(
            self.tab_queue, text="Fila vazia.", foreground="gray"
        )
        self.queue_summary_lbl.pack(anchor=tk.W, pady=(6, 0))

        # Aba 2: Livros Conclu\u00eddos
        self.tab_completed = ttk.Frame(self.notebook, padding="8")
        self.notebook.add(self.tab_completed, text=" \u2705 Livros Conclu\u00eddos ")

        comp_row = ttk.Frame(self.tab_completed)
        comp_row.pack(fill=tk.X)

        self.completed_listbox = tk.Listbox(
            comp_row, height=5, font=("Consolas", 9), selectmode=tk.SINGLE
        )
        comp_scroll = ttk.Scrollbar(
            comp_row, orient=tk.VERTICAL, command=self.completed_listbox.yview
        )
        self.completed_listbox.configure(yscrollcommand=comp_scroll.set)
        comp_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.completed_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.completed_listbox.bind(
            "<<ListboxSelect>>", lambda _e: self._sync_completed_toolbar_state()
        )
        self.completed_listbox.bind(
            "<Double-Button-1>", lambda _e: (self.open_completed_file(), "break")[1]
        )
        self.completed_listbox.bind(
            "<Return>", lambda _e: (self.open_completed_file(), "break")[1]
        )
        self.completed_listbox.bind(
            "<Delete>", lambda _e: (self.remove_completed_selected(), "break")[1]
        )

        comp_btns = ttk.Frame(self.tab_completed)
        comp_btns.pack(fill=tk.X, pady=(6, 0))
        self.comp_btns = comp_btns
        for col in range(3):
            comp_btns.columnconfigure(col, weight=1, uniform="comp_btns")

        self.btn_open_completed_folder = ttk.Button(
            comp_btns, text="\U0001f4c1 Abrir Pasta", command=self.open_completed_folder
        )
        self.btn_open_completed_folder.grid(
            row=0, column=0, sticky="ew", padx=(0, 4), pady=(0, 4)
        )
        self.btn_open_completed_file = ttk.Button(
            comp_btns, text="\U0001f4d6 Abrir Arquivo", command=self.open_completed_file
        )
        self.btn_open_completed_file.grid(
            row=0, column=1, sticky="ew", padx=2, pady=(0, 4)
        )
        self.btn_gdrive_upload = ttk.Button(
            comp_btns,
            text="\u2601\ufe0f Enviar para Google Drive",
            command=self.upload_selected_completed_to_gdrive,
        )
        self.btn_gdrive_upload.grid(
            row=0, column=2, sticky="ew", padx=(4, 0), pady=(0, 4)
        )
        self.btn_deliver_completed = ttk.Button(
            comp_btns,
            text="Entregar em pasta...",
            command=self.deliver_selected_completed,
        )
        self.btn_deliver_completed.grid(row=1, column=0, sticky="ew", padx=(0, 4))
        self.btn_remove_completed = ttk.Button(
            comp_btns,
            text="Remover do Hist\u00f3rico",
            command=self.remove_completed_selected,
        )
        self.btn_remove_completed.grid(row=1, column=1, sticky="ew", padx=2)
        self.btn_clear_completed = ttk.Button(
            comp_btns, text="Limpar Hist\u00f3rico", command=self.clear_completed
        )
        self.btn_clear_completed.grid(row=1, column=2, sticky="ew", padx=(4, 0))
        self._completed_action_buttons = [
            self.btn_open_completed_folder,
            self.btn_open_completed_file,
            self.btn_gdrive_upload,
            self.btn_deliver_completed,
            self.btn_remove_completed,
            self.btn_clear_completed,
        ]

        self.completed_summary_lbl = ttk.Label(
            self.tab_completed,
            text="Nenhum livro conclu\u00eddo ainda.",
            foreground="gray",
        )
        self.completed_summary_lbl.pack(anchor=tk.W, pady=(6, 0))

        # Options Frame (grade compacta de duas colunas)
        opts_frame = ttk.LabelFrame(
            self.upper_frame,
            text="Configura\u00e7\u00f5es de Tradu\u00e7\u00e3o (aplicadas a toda a fila)",
            padding="8",
        )
        opts_frame.pack(fill=tk.X, pady=(0, 8))
        self.opts_frame = opts_frame
        opts_frame.columnconfigure(0, weight=1, uniform="opts")
        opts_frame.columnconfigure(1, weight=1, uniform="opts")

        self._loading_prefs = True
        self._swapping_key = False
        self._key_visible = False
        self._active_key_provider = None
        saved_prefs = load_saved_prefs()
        saved_engine = saved_prefs["engine"]
        if saved_engine not in ENGINE_MODELS:
            saved_engine = DEFAULT_GUI_PREFS["engine"]
        self._provider_keys = load_saved_keys(
            default_provider=engine_to_api_format(saved_engine) or "gemini"
        )

        # Linha 0: Ferramenta de IA (esquerda) e Chave de API (direita)
        row1 = ttk.Frame(opts_frame)
        row1.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 6))
        ttk.Label(row1, text="Ferramenta de IA:").pack(anchor=tk.W)
        self.engine_var = tk.StringVar(value=saved_engine)
        self.engine_combo = ttk.Combobox(
            row1,
            textvariable=self.engine_var,
            values=[
                "Codex CLI (ChatGPT Plus)",
                "Antigravity CLI (Agent / bbm-plan)",
                "Google Gemini API",
                "Google Tradutor (Gr\u00e1tis / Sem API Key)",
                "OpenAI (API Key)",
                "Claude (Anthropic API Key)",
            ],
            state="readonly",
            width=28,
        )
        self.engine_combo.pack(fill=tk.X, pady=(2, 0))
        self.engine_combo.bind("<<ComboboxSelected>>", self.on_engine_change)

        self.key_frame = ttk.Frame(opts_frame)
        self.key_frame.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 6))
        ttk.Label(self.key_frame, text="Chave de API (Key):").pack(anchor=tk.W)
        key_input_row = ttk.Frame(self.key_frame)
        key_input_row.pack(fill=tk.X, pady=(2, 0))
        self.key_var = tk.StringVar(value="")
        self.key_entry = ttk.Entry(
            key_input_row, textvariable=self.key_var, show="*", width=18
        )
        self.key_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_toggle_key = ttk.Button(
            key_input_row, text="Mostrar", command=self._toggle_key_visibility
        )
        self.btn_toggle_key.pack(side=tk.LEFT, padx=(4, 0))
        self.key_status_lbl = ttk.Label(
            self.key_frame,
            text="",
            foreground="gray",
            wraplength=260,
            justify=tk.LEFT,
        )
        self.key_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(self.key_frame, self.key_status_lbl)
        self.key_var.trace_add("write", self._on_key_var_change)

        # Linha 1: Modelo de IA (esquerda) e Idioma de Destino (direita)
        self.model_frame = ttk.Frame(opts_frame)
        self.model_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(0, 6))
        ttk.Label(self.model_frame, text="Modelo de IA:").pack(anchor=tk.W)
        initial_models = ENGINE_MODELS.get(saved_engine, [])
        initial_model = saved_prefs["model"] or (
            initial_models[0] if initial_models else ""
        )
        self.model_var = tk.StringVar(value=initial_model)
        self.model_combo = ttk.Combobox(
            self.model_frame,
            textvariable=self.model_var,
            values=initial_models,
            width=28,
        )
        self.model_combo.pack(fill=tk.X, pady=(2, 0))
        self.model_var.trace_add("write", self._on_pref_var_change)

        row3 = ttk.Frame(opts_frame)
        row3.grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=(0, 6))
        ttk.Label(row3, text="Idioma de Destino:").pack(anchor=tk.W)
        self.lang_var = tk.StringVar(value=saved_prefs["lang"])
        self.lang_entry = ttk.Entry(row3, textvariable=self.lang_var, width=18)
        self.lang_entry.pack(fill=tk.X, pady=(2, 0))
        self.lang_var.trace_add("write", self._on_pref_var_change)
        self.lang_hint_lbl = ttk.Label(
            row3,
            text="(ex: pt-br, Portuguese, en, es, fr)",
            foreground="gray",
            wraplength=260,
            justify=tk.LEFT,
        )
        self.lang_hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(row3, self.lang_hint_lbl)

        # Linha 2: Esforco (esquerda) e Entregar EPUB de PDF em (direita)
        self.effort_frame = ttk.Frame(opts_frame)
        self.effort_frame.grid(row=2, column=0, sticky="nsew", padx=(0, 8), pady=(0, 6))
        ttk.Label(self.effort_frame, text="Esforço (Reasoning):").pack(anchor=tk.W)
        self.effort_var = tk.StringVar(value=saved_prefs["effort"])
        self.effort_combo = ttk.Combobox(
            self.effort_frame,
            textvariable=self.effort_var,
            values=list(VALID_EFFORTS),
            state="readonly",
            width=22,
        )
        self.effort_combo.pack(fill=tk.X, pady=(2, 0))
        self.effort_var.trace_add("write", self._on_pref_var_change)
        self.effort_hint_lbl = ttk.Label(
            self.effort_frame,
            text="(medium = equilibrado, low/none = rápido, high/max = profundo)",
            foreground="gray",
            wraplength=260,
            justify=tk.LEFT,
        )
        self.effort_hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(self.effort_frame, self.effort_hint_lbl)

        row9 = ttk.Frame(opts_frame)
        row9.grid(row=2, column=1, sticky="nsew", padx=(8, 0), pady=(0, 6))
        ttk.Label(row9, text="Entregar EPUB de PDF em:").pack(anchor=tk.W)
        deliver_input_row = ttk.Frame(row9)
        deliver_input_row.pack(fill=tk.X, pady=(2, 0))
        self.deliver_dir = tk.StringVar(value=saved_prefs["deliver_dir"])
        self.deliver_entry = ttk.Entry(
            deliver_input_row, textvariable=self.deliver_dir, width=18
        )
        self.deliver_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.deliver_dir.trace_add("write", self._on_pref_var_change)
        self.btn_deliver_dir = ttk.Button(
            deliver_input_row, text="Escolher...", command=self._choose_deliver_dir
        )
        self.btn_deliver_dir.pack(side=tk.LEFT, padx=(4, 0))
        self.deliver_hint_lbl = ttk.Label(
            row9,
            text="(opcional; copia segura, sem upload)",
            foreground="gray",
            wraplength=260,
            justify=tk.LEFT,
        )
        self.deliver_hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(row9, self.deliver_hint_lbl)

        # Secao compacta "Qualidade e Previa" (glossario, prompt, amostra e batch-api)
        ttk.Separator(opts_frame, orient=tk.HORIZONTAL).grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=(2, 6)
        )

        quality_frame = ttk.Frame(opts_frame)
        quality_frame.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        self.quality_frame = quality_frame
        quality_frame.columnconfigure(0, weight=1, uniform="quality")
        quality_frame.columnconfigure(1, weight=1, uniform="quality")

        ttk.Label(
            quality_frame,
            text="Qualidade e Pr\u00e9via",
            font=("Segoe UI", 9, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))

        # Coluna esquerda: Glossario + Auto-glossario + Anthropic Batch API
        glossary_col = ttk.Frame(quality_frame)
        glossary_col.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        ttk.Label(glossary_col, text="Gloss\u00e1rio (--glossary):").pack(anchor=tk.W)
        self.glossary_path_var = tk.StringVar(value=saved_prefs["glossary_path"])
        self.glossary_entry = ttk.Entry(
            glossary_col, textvariable=self.glossary_path_var, width=10
        )
        self.glossary_entry.pack(fill=tk.X, pady=(2, 0))
        glossary_btn_row = ttk.Frame(glossary_col)
        glossary_btn_row.pack(fill=tk.X, pady=(3, 0))
        self.btn_glossary_browse = ttk.Button(
            glossary_btn_row,
            text="Escolher...",
            command=self._choose_glossary_file,
        )
        self.btn_glossary_browse.pack(side=tk.LEFT)
        self.btn_glossary_clear = ttk.Button(
            glossary_btn_row,
            text="Limpar",
            command=self._clear_glossary_file,
        )
        self.btn_glossary_clear.pack(side=tk.LEFT, padx=(4, 0))

        self.glossary_status_lbl = ttk.Label(
            glossary_col,
            text="",
            foreground="gray",
            wraplength=260,
            justify=tk.LEFT,
        )
        self.glossary_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(glossary_col, self.glossary_status_lbl)

        self.glossary_auto_var = tk.BooleanVar(value=saved_prefs["glossary_auto"])
        self.glossary_auto_chk = tk.Checkbutton(
            glossary_col,
            text="Auto-gloss\u00e1rio (--glossary-auto)",
            variable=self.glossary_auto_var,
            command=self._save_prefs,
            anchor="w",
            justify=tk.LEFT,
            wraplength=260,
            bg=canvas_bg,
            activebackground=canvas_bg,
            highlightthickness=1,
            highlightbackground=canvas_bg,
            highlightcolor="#0d631b",
            takefocus=True,
            bd=0,
        )
        self.glossary_auto_chk.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(
            glossary_col, self.glossary_auto_chk, padding=28, min_wrap=140
        )

        self.batch_api_var = tk.BooleanVar(value=saved_prefs["batch_api"])
        self.batch_api_chk = tk.Checkbutton(
            glossary_col,
            text="Anthropic Batch API (--batch-api, -50%)",
            variable=self.batch_api_var,
            command=self._save_prefs,
            anchor="w",
            justify=tk.LEFT,
            wraplength=260,
            bg=canvas_bg,
            activebackground=canvas_bg,
            highlightthickness=1,
            highlightbackground=canvas_bg,
            highlightcolor="#0d631b",
            takefocus=True,
            bd=0,
        )
        self.batch_api_chk.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(
            glossary_col, self.batch_api_chk, padding=28, min_wrap=140
        )

        # Coluna direita: Prompt Personalizado + Amostra (paragrafos)
        prompt_col = ttk.Frame(quality_frame)
        prompt_col.grid(row=1, column=1, sticky="nsew", padx=(8, 0))
        ttk.Label(prompt_col, text="Prompt Personalizado (--prompt):").pack(anchor=tk.W)
        initial_prompt = saved_prefs["prompt_arg"] or PROMPT_DEFAULT_LABEL
        self.prompt_var = tk.StringVar(value=initial_prompt)
        self.prompt_combo = ttk.Combobox(
            prompt_col,
            textvariable=self.prompt_var,
            values=list(PROMPT_PRESETS),
            width=10,
        )
        self.prompt_combo.pack(fill=tk.X, pady=(2, 0))
        prompt_btn_row = ttk.Frame(prompt_col)
        prompt_btn_row.pack(fill=tk.X, pady=(3, 0))
        self.btn_prompt_browse = ttk.Button(
            prompt_btn_row,
            text="Escolher...",
            command=self._choose_prompt_file,
        )
        self.btn_prompt_browse.pack(side=tk.LEFT)
        self.btn_prompt_edit = ttk.Button(
            prompt_btn_row,
            text="Editar...",
            command=self._edit_prompt_dialog,
        )
        self.btn_prompt_edit.pack(side=tk.LEFT, padx=(4, 0))

        self.prompt_status_lbl = ttk.Label(
            prompt_col,
            text="",
            foreground="gray",
            wraplength=260,
            justify=tk.LEFT,
        )
        self.prompt_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(prompt_col, self.prompt_status_lbl)

        sample_row = ttk.Frame(prompt_col)
        sample_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(sample_row, text="Amostra (par\u00e1grafos):").pack(side=tk.LEFT)
        self.sample_count_var = tk.StringVar(value=str(saved_prefs["test_num"]))
        self.sample_count_spin = ttk.Spinbox(
            sample_row,
            from_=SAMPLE_PARAGRAPHS_MIN,
            to=SAMPLE_PARAGRAPHS_MAX,
            textvariable=self.sample_count_var,
            width=5,
        )
        self.sample_count_spin.pack(side=tk.LEFT, padx=(6, 0))

        self.quality_compat_lbl = ttk.Label(
            quality_frame,
            text="",
            foreground="gray",
            wraplength=520,
            justify=tk.LEFT,
        )
        self.quality_compat_lbl.grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0)
        )
        self._bind_dynamic_wrap(quality_frame, self.quality_compat_lbl)

        self.glossary_path_var.trace_add("write", self._on_glossary_var_change)
        self.prompt_var.trace_add("write", self._on_prompt_var_change)
        self.sample_count_var.trace_add("write", self._on_sample_count_change)

        # Separador e 5 checkboxes em grade de duas colunas
        ttk.Separator(opts_frame, orient=tk.HORIZONTAL).grid(
            row=5, column=0, columnspan=2, sticky="ew", pady=(4, 6)
        )

        checks_frame = ttk.Frame(opts_frame)
        checks_frame.grid(row=6, column=0, columnspan=2, sticky="ew")
        checks_frame.columnconfigure(0, weight=1, uniform="checks")
        checks_frame.columnconfigure(1, weight=1, uniform="checks")

        self.single_var = tk.BooleanVar(value=True)
        self.resume_var = tk.BooleanVar(value=True)
        self.continue_on_error_var = tk.BooleanVar(value=True)
        self.cleanup_var = tk.BooleanVar(value=False)
        self.gdrive_var = tk.BooleanVar(value=False)
        self.gdrive_folder_id_var = tk.StringVar(value="")

        self.single_var.set(saved_prefs["single_var"])
        self.resume_var.set(saved_prefs["resume_var"])
        self.continue_on_error_var.set(saved_prefs["continue_on_error_var"])
        self.cleanup_var.set(saved_prefs["cleanup_var"])
        self.gdrive_var.set(saved_prefs["gdrive_var"])
        self.gdrive_folder_id_var.set(saved_prefs["gdrive_folder_id"])
        self._cleanup_warning_shown = bool(saved_prefs["cleanup_var"])

        left_checks = ttk.Frame(checks_frame)
        left_checks.grid(row=0, column=0, sticky="nwes", padx=(0, 8))
        right_checks = ttk.Frame(checks_frame)
        right_checks.grid(row=0, column=1, sticky="nwes", padx=(8, 0))

        self._option_checkbuttons = []

        def _add_option_check(parent, var, label_text, command):
            chk = tk.Checkbutton(
                parent,
                text=label_text,
                variable=var,
                command=command,
                anchor="w",
                justify=tk.LEFT,
                wraplength=260,
                bg=canvas_bg,
                activebackground=canvas_bg,
                highlightthickness=1,
                highlightbackground=canvas_bg,
                highlightcolor="#0d631b",
                takefocus=True,
                bd=0,
            )
            chk.pack(anchor=tk.W, fill=tk.X, pady=(0, 3))
            self._bind_dynamic_wrap(parent, chk, padding=28, min_wrap=140)
            self._option_checkbuttons.append(chk)
            return chk

        _add_option_check(
            left_checks,
            self.single_var,
            "Apenas tradu\u00e7\u00e3o (n\u00e3o bil\u00edngue)",
            self._save_prefs,
        )
        _add_option_check(
            left_checks,
            self.continue_on_error_var,
            "Continuar a fila mesmo se um livro falhar",
            self._save_prefs,
        )
        _add_option_check(
            left_checks,
            self.resume_var,
            "Continuar de onde parou (--resume)",
            self._save_prefs,
        )

        _add_option_check(
            right_checks,
            self.gdrive_var,
            "Salvar automaticamente no Google Drive",
            self._save_prefs,
        )

        gdrive_folder_row = ttk.Frame(right_checks)
        gdrive_folder_row.pack(fill=tk.X, padx=(20, 0), pady=(0, 4))
        self.gdrive_folder_lbl = ttk.Label(
            gdrive_folder_row, text="Pasta Google Drive (ID):"
        )
        self.gdrive_folder_lbl.pack(side=tk.LEFT, padx=(0, 6))
        self.gdrive_folder_entry = ttk.Entry(
            gdrive_folder_row, textvariable=self.gdrive_folder_id_var, width=16
        )
        self.gdrive_folder_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.gdrive_folder_id_var.trace_add("write", self._on_gdrive_folder_id_change)

        _add_option_check(
            right_checks,
            self.cleanup_var,
            "Apagar livro original e arquivos tempor\u00e1rios ao concluir (permanente)",
            self._on_cleanup_toggle,
        )

        # Buttons Frame (fixo no rodape do painel superior em duas linhas fixas)
        btn_frame = ttk.Frame(self.upper_container)
        btn_frame.pack(fill=tk.X, pady=(6, 4))
        btn_frame.columnconfigure(0, weight=1)
        self.btn_frame = btn_frame

        action_buttons_row = ttk.Frame(btn_frame)
        action_buttons_row.grid(row=0, column=0, sticky="ew")
        self.action_buttons_row = action_buttons_row

        self.btn_run = tk.Button(
            action_buttons_row,
            text="\u25b6 INICIAR FILA DE TRADU\u00c7\u00c3O",
            command=self.start_queue,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=6,
            relief=tk.FLAT,
        )
        self.btn_run.pack(side=tk.LEFT)

        self.btn_sample = tk.Button(
            action_buttons_row,
            text=f"Testar Amostra ({saved_prefs['test_num']})",
            command=self.start_sample_preview,
            bg=ACTION_BTN_SAMPLE_BG,
            fg=ACTION_BTN_SAMPLE_FG,
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=5,
            relief=tk.SOLID,
            bd=1,
            highlightthickness=0,
            cursor="hand2",
        )
        self.btn_sample.pack(side=tk.LEFT, padx=(6, 0))

        self.btn_pause = tk.Button(
            action_buttons_row,
            text="\u23f8 Pausar",
            command=self.pause_queue,
            font=("Segoe UI", 9),
            padx=8,
            pady=6,
            relief=tk.FLAT,
        )
        self.btn_pause.pack(side=tk.LEFT, padx=(6, 0))

        self.btn_stop = tk.Button(
            action_buttons_row,
            text="\u23f9 Cancelar Fila",
            command=self.stop_translation,
            font=("Segoe UI", 9),
            padx=8,
            pady=6,
            relief=tk.FLAT,
        )
        self.btn_stop.pack(side=tk.LEFT, padx=(6, 0))

        self._set_action_button_state(
            self.btn_run,
            True,
            active_bg=ACTION_BTN_RUN_BG,
            active_fg=ACTION_BTN_RUN_FG,
        )
        self._set_action_button_state(
            self.btn_pause,
            False,
            active_bg=ACTION_BTN_PAUSE_BG,
            active_fg=ACTION_BTN_PAUSE_FG,
        )
        self._set_action_button_state(
            self.btn_stop,
            False,
            active_bg=ACTION_BTN_STOP_BG,
            active_fg=ACTION_BTN_STOP_FG,
        )

        status_frame = ttk.Frame(btn_frame)
        status_frame.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.status_frame = status_frame

        self.progress_lbl = ttk.Label(
            status_frame,
            text="",
            font=("Segoe UI", 9, "bold"),
            justify=tk.LEFT,
            wraplength=200,
        )
        self.progress_lbl.pack(anchor=tk.W, fill=tk.X)

        self.progress_bar = ttk.Progressbar(
            status_frame,
            orient=tk.HORIZONTAL,
            mode="determinate",
            maximum=100,
            value=0,
            style="Green.Horizontal.TProgressbar",
        )
        self.progress_bar.pack(fill=tk.X, pady=(3, 0))

        def _on_btn_frame_configure(event):
            avail = max(120, event.width - 8)
            if int(self.progress_lbl.cget("wraplength") or 0) != avail:
                self.progress_lbl.configure(wraplength=avail)

        btn_frame.bind("<Configure>", _on_btn_frame_configure, add="+")

        # Log Console Frame (painel inferior redimensionavel com altura minima)
        log_frame = ttk.LabelFrame(self.paned, text="Progresso / Terminal", padding="6")
        self.log_frame = log_frame

        log_header = ttk.Frame(log_frame)
        log_header.pack(fill=tk.X, pady=(0, 4))

        self.btn_clear_log = ttk.Button(
            log_header, text="Limpar", command=self.clear_log
        )
        self.btn_clear_log.pack(side=tk.RIGHT)
        self.btn_copy_log = ttk.Button(log_header, text="Copiar", command=self.copy_log)
        self.btn_copy_log.pack(side=tk.RIGHT, padx=(0, 6))
        self.btn_log_jump_bottom = ttk.Button(
            log_header, text="Ir ao fim", command=self.scroll_log_to_bottom
        )
        self.btn_log_jump_bottom.pack(side=tk.RIGHT, padx=(0, 6))
        self.log_autoscroll_var = tk.BooleanVar(value=True)
        self.chk_log_autoscroll = ttk.Checkbutton(
            log_header,
            text="Auto-rolar",
            variable=self.log_autoscroll_var,
            command=self._on_log_autoscroll_toggle,
        )
        self.chk_log_autoscroll.pack(side=tk.RIGHT, padx=(0, 8))

        log_body = ttk.Frame(log_frame)
        log_body.pack(fill=tk.BOTH, expand=True)

        self.log_text = tk.Text(
            log_body,
            wrap=tk.WORD,
            height=6,
            font=("Consolas", 9),
            bg="#1e1e1e",
            fg="#d4d4d4",
            state=tk.DISABLED,
        )
        scrollbar = ttk.Scrollbar(
            log_body, orient=tk.VERTICAL, command=self.log_text.yview
        )
        self.log_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.paned.add(self.upper_container, weight=3)
        self.paned.add(self.log_frame, weight=1)
        self.paned.bind("<Configure>", self._clamp_sash, add="+")
        self.paned.bind("<ButtonRelease-1>", self._clamp_sash, add="+")

        self.on_engine_change()
        self._loading_prefs = False

    def _toggle_key_visibility(self):
        self._key_visible = not getattr(self, "_key_visible", False)
        self.key_entry.configure(show="" if self._key_visible else "*")
        if getattr(self, "btn_toggle_key", None) is not None:
            self.btn_toggle_key.configure(
                text="Ocultar" if self._key_visible else "Mostrar"
            )

    def _persist_active_key(self):
        provider = getattr(self, "_active_key_provider", None)
        if not provider or not hasattr(self, "_provider_keys"):
            return
        key_var = getattr(self, "key_var", None)
        if key_var is None or not hasattr(key_var, "get"):
            return
        val = str(key_var.get() or "").strip()
        prev = self._provider_keys.get(provider, "")
        if val == prev:
            return
        if val:
            self._provider_keys[provider] = val
        else:
            self._provider_keys.pop(provider, None)
        save_saved_keys(self._provider_keys)

    def _on_key_var_change(self, *_args):
        if getattr(self, "_loading_prefs", False) or getattr(
            self, "_swapping_key", False
        ):
            return
        self._persist_active_key()
        self._update_key_status()

    def _on_pref_var_change(self, *_args):
        TranslatorApp._save_prefs(self)

    def _update_key_status(self):
        lbl = getattr(self, "key_status_lbl", None)
        if lbl is None:
            return
        engine = self.engine_var.get() if hasattr(self, "engine_var") else ""
        api_format = engine_to_api_format(engine)
        if api_format is None:
            lbl.configure(
                text="N\u00e3o requer API Key para esta ferramenta",
                foreground="gray",
            )
            return
        explicit = (
            str(self.key_var.get() or "").strip() if hasattr(self, "key_var") else ""
        )
        if explicit:
            lbl.configure(
                text="Chave salva para este provedor",
                foreground="#1b6e2d",
            )
            return
        env_name = active_env_key_name(api_format)
        if env_name:
            lbl.configure(
                text=f"Vari\u00e1vel de ambiente ativa: {env_name} (campo opcional)",
                foreground="#1b6e2d",
            )
            return
        primary_env = PROVIDER_PRIMARY_ENV.get(api_format, "BBM_API_KEY")
        lbl.configure(
            text=f"Nenhuma chave configurada (digite ou defina {primary_env})",
            foreground="gray",
        )

    def on_engine_change(self, event=None):
        engine = self.engine_var.get()
        if not getattr(self, "_loading_prefs", False):
            self._persist_active_key()

        new_provider = engine_to_api_format(engine)
        self._active_key_provider = new_provider

        self._swapping_key = True
        try:
            if new_provider is None:
                self.key_var.set("")
            else:
                self.key_var.set(
                    getattr(self, "_provider_keys", {}).get(new_provider, "")
                )
        finally:
            self._swapping_key = False

        if new_provider is None:
            self._key_visible = False
            self.key_entry.configure(show="*", state=tk.DISABLED)
            if getattr(self, "btn_toggle_key", None) is not None:
                self.btn_toggle_key.configure(text="Mostrar", state=tk.DISABLED)
        else:
            self.key_entry.configure(state=tk.NORMAL)
            if getattr(self, "btn_toggle_key", None) is not None:
                self.btn_toggle_key.configure(state=tk.NORMAL)

        self._update_key_status()

        # Atualizar lista de modelos
        models = ENGINE_MODELS.get(engine, [])
        if models:
            self.model_combo.configure(state="normal", values=models)
            current_model = self.model_var.get().strip()
            belongs_to_other = any(
                current_model in mlist
                for eng, mlist in ENGINE_MODELS.items()
                if eng != engine
            )
            if not current_model or (
                current_model not in models
                and (not getattr(self, "_loading_prefs", False) or belongs_to_other)
            ):
                self.model_var.set(models[0])
        else:
            self.model_combo.configure(state=tk.DISABLED, values=[])
            self.model_var.set("")

        # Atualizar selecao de esforco de raciocinio
        if any(x in engine for x in ("Codex", "Antigravity", "OpenAI", "Claude")):
            self.effort_combo.configure(state="readonly")
            if not self.effort_var.get() or self.effort_var.get() == "(Padrão)":
                if any(x in engine for x in ("Codex", "Antigravity", "OpenAI")):
                    self.effort_var.set("medium")
        else:
            self.effort_combo.configure(state=tk.DISABLED)
            self.effort_var.set("(Padrão)")

        TranslatorApp._update_quality_controls_for_engine(self, engine)

        if not getattr(self, "_loading_prefs", False):
            TranslatorApp._save_prefs(self)

    def _choose_glossary_file(self):
        if (
            self.queue_running
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
        ):
            return
        chosen = filedialog.askopenfilename(
            title="Escolher arquivo de gloss\u00e1rio",
            filetypes=[
                ("Gloss\u00e1rio (*.txt)", "*.txt"),
                ("Todos os Arquivos (*.*)", "*.*"),
            ],
            initialdir=self.last_dir,
        )
        if not chosen:
            return
        self.glossary_path_var.set(chosen)
        _, err = validate_glossary_file(chosen)
        if err:
            messagebox.showerror("Gloss\u00e1rio inv\u00e1lido", err)

    def _clear_glossary_file(self):
        if (
            self.queue_running
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
        ):
            return
        self.glossary_path_var.set("")

    def _choose_prompt_file(self):
        if (
            self.queue_running
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
        ):
            return
        chosen = filedialog.askopenfilename(
            title="Escolher arquivo de prompt personalizado",
            filetypes=[
                ("Prompts (*.json;*.txt;*.md)", "*.json;*.txt;*.md"),
                ("JSON (*.json)", "*.json"),
                ("Markdown (*.md)", "*.md"),
                ("Texto (*.txt)", "*.txt"),
                ("Todos os Arquivos (*.*)", "*.*"),
            ],
            initialdir=self.last_dir,
        )
        if not chosen:
            return
        self.prompt_var.set(chosen)
        _, err = validate_prompt_input(chosen)
        if err:
            messagebox.showerror("Prompt inv\u00e1lido", err)

    def _edit_prompt_dialog(self):
        if (
            self.queue_running
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
        ):
            return
        current = self.prompt_var.get() if hasattr(self, "prompt_var") else ""
        dlg = PromptEditorDialog(self, initial_prompt=current)
        self.wait_window(dlg)
        if dlg.result_prompt:
            self.prompt_var.set(dlg.result_prompt)

    def _on_glossary_var_change(self, *_args):
        self._update_glossary_status()
        TranslatorApp._save_prefs(self)

    def _on_prompt_var_change(self, *_args):
        self._update_prompt_status()
        TranslatorApp._save_prefs(self)

    def _on_sample_count_change(self, *_args):
        self._update_sample_button_label()
        TranslatorApp._save_prefs(self)

    def _update_sample_button_label(self):
        btn = getattr(self, "btn_sample", None)
        if btn is None:
            return
        raw = (
            self.sample_count_var.get()
            if hasattr(self, "sample_count_var")
            else SAMPLE_PARAGRAPHS_DEFAULT
        )
        count = clamp_test_num(raw)
        btn.configure(text=f"Testar Amostra ({count})")

    def _update_glossary_status(self):
        lbl = getattr(self, "glossary_status_lbl", None)
        if lbl is None:
            return
        engine = self.engine_var.get() if hasattr(self, "engine_var") else ""
        caps = engine_capabilities(engine)
        path = (
            self.glossary_path_var.get().strip()
            if hasattr(self, "glossary_path_var")
            else ""
        )
        if not caps["glossary"]:
            lbl.configure(
                text="Dispon\u00edvel em OpenAI e Codex CLI", foreground="gray"
            )
            return
        if not path:
            lbl.configure(
                text="Opcional: arquivo 'termo -> tradu\u00e7\u00e3o'",
                foreground="gray",
            )
            return
        glossary, err = validate_glossary_file(path)
        if err:
            lbl.configure(text="Gloss\u00e1rio inv\u00e1lido", foreground="#b00020")
            return
        count = len(glossary) if glossary is not None else 0
        suffix = "termo v\u00e1lido" if count == 1 else "termos v\u00e1lidos"
        lbl.configure(text=f"{count} {suffix}", foreground="#1b6e2d")

    def _update_prompt_status(self):
        lbl = getattr(self, "prompt_status_lbl", None)
        if lbl is None:
            return
        engine = self.engine_var.get() if hasattr(self, "engine_var") else ""
        caps = engine_capabilities(engine)
        val = self.prompt_var.get().strip() if hasattr(self, "prompt_var") else ""
        if not caps["prompt"]:
            lbl.configure(text="Indispon\u00edvel neste motor", foreground="gray")
            return
        if not val or val == PROMPT_DEFAULT_LABEL:
            lbl.configure(
                text="Usando prompt padr\u00e3o do tradutor", foreground="gray"
            )
            return
        parsed, err = validate_prompt_input(val)
        if err:
            lbl.configure(
                text="Prompt inv\u00e1lido (requer {text})", foreground="#b00020"
            )
            return
        user_tpl = (parsed or {}).get("user", "")
        if "{language}" in user_tpl:
            msg = "Placeholders {text} e {language} v\u00e1lidos"
        else:
            msg = "Placeholder {text} v\u00e1lido"
        lbl.configure(text=msg, foreground="#1b6e2d")

    def _update_quality_controls_for_engine(self, engine=None):
        if engine is None:
            engine = self.engine_var.get() if hasattr(self, "engine_var") else ""
        caps = engine_capabilities(engine)
        locked = bool(
            getattr(self, "queue_running", False)
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
        )

        glossary_state = tk.NORMAL if (caps["glossary"] and not locked) else tk.DISABLED
        for attr in (
            "glossary_entry",
            "btn_glossary_browse",
            "btn_glossary_clear",
            "glossary_auto_chk",
        ):
            widget = getattr(self, attr, None)
            if widget is not None:
                widget.configure(state=glossary_state)

        prompt_state = tk.NORMAL if (caps["prompt"] and not locked) else tk.DISABLED
        for attr in ("prompt_combo", "btn_prompt_browse", "btn_prompt_edit"):
            widget = getattr(self, attr, None)
            if widget is not None:
                widget.configure(state=prompt_state)

        batch_chk = getattr(self, "batch_api_chk", None)
        if batch_chk is not None:
            batch_chk.configure(
                state=tk.NORMAL if (caps["batch_api"] and not locked) else tk.DISABLED
            )

        sample_spin = getattr(self, "sample_count_spin", None)
        if sample_spin is not None:
            sample_spin.configure(
                state=(
                    tk.NORMAL
                    if (caps["sample_preview"] and not locked)
                    else tk.DISABLED
                )
            )

        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_sample", None),
            caps["sample_preview"] and not locked,
            active_bg=ACTION_BTN_SAMPLE_BG,
            active_fg=ACTION_BTN_SAMPLE_FG,
        )

        compat_lbl = getattr(self, "quality_compat_lbl", None)
        if compat_lbl is not None:
            if caps["is_antigravity"]:
                compat_lbl.configure(
                    text="Antigravity CLI n\u00e3o suporta gloss\u00e1rio, prompt personalizado nem pr\u00e9via de amostra."
                )
            elif caps["is_google"]:
                compat_lbl.configure(
                    text="Google Tradutor n\u00e3o suporta gloss\u00e1rio nem prompt personalizado."
                )
            elif caps["batch_api"]:
                compat_lbl.configure(
                    text="Claude suporta prompt personalizado e Anthropic Batch API (50% de desconto); gloss\u00e1rio dispon\u00edvel em OpenAI e Codex."
                )
            elif not caps["glossary"]:
                compat_lbl.configure(
                    text="Este motor suporta prompt personalizado; gloss\u00e1rio dispon\u00edvel em OpenAI e Codex."
                )
            else:
                compat_lbl.configure(
                    text="Gloss\u00e1rio e prompt personalizado dispon\u00edveis para este motor."
                )

        TranslatorApp._update_glossary_status(self)
        TranslatorApp._update_prompt_status(self)
        TranslatorApp._update_sample_button_label(self)

    def _set_action_button_state(self, btn, enabled, *, active_bg, active_fg):
        if btn is None:
            return
        if enabled:
            btn.configure(
                state=tk.NORMAL,
                bg=active_bg,
                fg=active_fg,
                cursor="hand2",
            )
        else:
            btn.configure(
                state=tk.DISABLED,
                bg=ACTION_BTN_DISABLED_BG,
                fg=ACTION_BTN_DISABLED_FG,
                disabledforeground=ACTION_BTN_DISABLED_FG,
                cursor="arrow",
            )

    def _sync_queue_toolbar_state(self):
        if not getattr(self, "_queue_action_buttons", None):
            return
        locked = bool(
            getattr(self, "_controls_locked", False)
            or getattr(self, "queue_running", False)
            or getattr(self, "queue_checking", False)
        )
        if locked:
            for btn in self._queue_action_buttons:
                btn.configure(state=tk.DISABLED)
            return

        if getattr(self, "btn_add_files", None) is None:
            for btn in self._queue_action_buttons:
                btn.configure(state=tk.NORMAL)
            return

        queue_items = getattr(self, "book_queue", ())
        total = len(queue_items)
        listbox = getattr(self, "queue_listbox", None)
        raw_sel = (
            listbox.curselection()
            if listbox is not None and hasattr(listbox, "curselection")
            else ()
        )
        sel = tuple(i for i in raw_sel if 0 <= i < total)
        single_idx = sel[0] if len(sel) == 1 else None
        is_single_pdf = single_idx is not None and pej.is_pdf(
            queue_items[single_idx].get("path", "")
        )

        self.btn_add_files.configure(state=tk.NORMAL)
        self.btn_remove_selected.configure(
            state=tk.NORMAL if len(sel) >= 1 else tk.DISABLED
        )
        self.btn_clear_queue.configure(state=tk.NORMAL if total > 0 else tk.DISABLED)
        self.btn_pdf_epub.configure(state=tk.NORMAL if is_single_pdf else tk.DISABLED)
        self.btn_move_up.configure(
            state=(
                tk.NORMAL
                if (single_idx is not None and single_idx > 0)
                else tk.DISABLED
            )
        )
        self.btn_move_down.configure(
            state=(
                tk.NORMAL
                if (single_idx is not None and single_idx < total - 1)
                else tk.DISABLED
            )
        )

    def _sync_completed_toolbar_state(self):
        if not getattr(self, "_completed_action_buttons", None):
            return
        items = getattr(self, "completed_books", ())
        total = len(items)
        listbox = getattr(self, "completed_listbox", None)
        raw_sel = (
            listbox.curselection()
            if listbox is not None and hasattr(listbox, "curselection")
            else ()
        )
        sel = tuple(i for i in raw_sel if 0 <= i < total)
        has_sel = len(sel) >= 1
        uploading = bool(getattr(self, "gdrive_uploading", False))

        self.btn_open_completed_folder.configure(
            state=tk.NORMAL if has_sel else tk.DISABLED
        )
        self.btn_open_completed_file.configure(
            state=tk.NORMAL if has_sel else tk.DISABLED
        )
        self.btn_gdrive_upload.configure(
            state=tk.NORMAL if (has_sel and not uploading) else tk.DISABLED
        )
        self.btn_deliver_completed.configure(
            state=tk.NORMAL if has_sel else tk.DISABLED
        )
        self.btn_remove_completed.configure(state=tk.NORMAL if has_sel else tk.DISABLED)
        self.btn_clear_completed.configure(
            state=tk.NORMAL if total > 0 else tk.DISABLED
        )

    def _on_queue_item_activate(self, _event=None):
        if (
            self.queue_running
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
        ):
            return "break"
        sel = self.queue_listbox.curselection()
        if len(sel) != 1:
            return "break"
        idx = sel[0]
        if not (0 <= idx < len(self.book_queue)):
            return "break"
        if not pej.is_pdf(self.book_queue[idx].get("path", "")):
            return "break"
        self.open_pdf_epub_dialog()
        return "break"

    def _set_controls_locked(self, locked):
        self._controls_locked = bool(locked)
        state = tk.DISABLED if locked else tk.NORMAL
        if getattr(self, "_queue_action_buttons", None):
            TranslatorApp._sync_queue_toolbar_state(self)
        engine_combo = getattr(self, "engine_combo", None)
        if engine_combo is not None:
            engine_combo.configure(state=tk.DISABLED if locked else "readonly")
        for attr in (
            "lang_entry",
            "deliver_entry",
            "btn_deliver_dir",
            "gdrive_folder_entry",
        ):
            widget = getattr(self, attr, None)
            if widget is not None:
                widget.configure(state=state)
        for chk in getattr(self, "_option_checkbuttons", ()):
            chk.configure(state=state)
        if locked:
            for attr in (
                "key_entry",
                "btn_toggle_key",
                "model_combo",
                "effort_combo",
                "glossary_entry",
                "btn_glossary_browse",
                "btn_glossary_clear",
                "glossary_auto_chk",
                "prompt_combo",
                "btn_prompt_browse",
                "btn_prompt_edit",
                "batch_api_chk",
                "sample_count_spin",
            ):
                widget = getattr(self, attr, None)
                if widget is not None:
                    widget.configure(state=tk.DISABLED)
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_sample", None),
                False,
                active_bg=ACTION_BTN_SAMPLE_BG,
                active_fg=ACTION_BTN_SAMPLE_FG,
            )
        else:
            on_engine_change = getattr(self, "on_engine_change", None)
            if callable(on_engine_change):
                on_engine_change()

    def _set_progress_bar(self, *, mode="determinate", value=0, running=False):
        bar = getattr(self, "progress_bar", None)
        if bar is None:
            return
        if mode == "indeterminate":
            bar.configure(mode="indeterminate")
            if running:
                bar.start(12)
            else:
                bar.stop()
        else:
            bar.stop()
            clamped = max(0, min(100, value))
            bar.configure(mode="determinate", maximum=100, value=clamped)

    def _build_run_config(self) -> RunConfig:
        def _get_str(attr, default=""):
            var = getattr(self, attr, None)
            if var is None:
                return default
            val = var.get() if hasattr(var, "get") else var
            return str(val).strip() if val is not None else default

        def _get_bool(attr, default=False):
            var = getattr(self, attr, None)
            if var is None:
                return default
            val = var.get() if hasattr(var, "get") else var
            return bool(val)

        engine_var = getattr(self, "engine_var", None)
        engine = (
            engine_var.get()
            if engine_var is not None and hasattr(engine_var, "get")
            else str(engine_var or "")
        )
        raw_prompt = _get_str("prompt_var", "")
        if raw_prompt == PROMPT_DEFAULT_LABEL:
            raw_prompt = ""
        return RunConfig(
            engine=engine,
            lang=_get_str("lang_var", "pt-br") or "pt-br",
            api_key=_get_str("key_var", ""),
            model=_get_str("model_var", ""),
            effort=_get_str("effort_var", ""),
            deliver_dir=_get_str("deliver_dir", ""),
            single_mode=_get_bool("single_var", False),
            resume_wanted=_get_bool("resume_var", False),
            continue_on_error=_get_bool("continue_on_error_var", True),
            cleanup=_get_bool("cleanup_var", False),
            gdrive_upload=_get_bool("gdrive_var", False),
            gdrive_folder_id=TranslatorApp._get_gdrive_folder_id(self),
            glossary_path=_get_str("glossary_path_var", ""),
            glossary_auto=_get_bool("glossary_auto_var", False),
            prompt_arg=raw_prompt,
            test_num=clamp_test_num(_get_str("sample_count_var", "")),
            batch_api=_get_bool("batch_api_var", False),
        )

    # ------------------------------------------------------------------
    # Gerenciamento da fila
    # ------------------------------------------------------------------
    def add_files(self):
        if self.queue_running or getattr(self, "queue_checking", False):
            return
        types = [
            (
                "Livros e Documentos (*.epub;*.pdf;*.txt;*.md;*.srt)",
                "*.epub;*.pdf;*.txt;*.md;*.srt",
            ),
            ("ePub (*.epub)", "*.epub"),
            ("PDF (*.pdf)", "*.pdf"),
            ("Texto / Markdown (*.txt;*.md)", "*.txt;*.md"),
            ("Legendas (*.srt)", "*.srt"),
            ("Todos os Arquivos (*.*)", "*.*"),
        ]
        chosen = filedialog.askopenfilenames(
            title="Escolha um ou mais livros para traduzir em sequ\u00eancia",
            filetypes=types,
            initialdir=self.last_dir,
        )
        if not chosen:
            return
        first_chosen_dir = os.path.dirname(chosen[0])
        if os.path.isdir(first_chosen_dir):
            self.last_dir = first_chosen_dir
            save_last_dir(self.last_dir)
        existing = {item["path"] for item in self.book_queue}
        for path in chosen:
            if path in existing:
                continue
            self.book_queue.append(
                {"path": path, "status": STATUS_PENDENTE, "percent": None}
            )
            existing.add(path)
        save_queue_state(self.book_queue)
        self._refresh_queue_view()

    def _sync_pause_state(self):
        has_paused = any(
            item.get("status") == STATUS_PAUSADO for item in self.book_queue
        )
        if not has_paused:
            self.paused = False

    def remove_selected(self):
        if self.queue_running or getattr(self, "queue_checking", False):
            return
        selected = set(self.queue_listbox.curselection())
        if not selected:
            return
        selected_items = [
            item for i, item in enumerate(self.book_queue) if i in selected
        ]
        if not selected_items:
            return
        has_paused = any(
            item.get("status") == STATUS_PAUSADO for item in selected_items
        )
        has_pdf_settings = any(
            pdf_epub_item_settings(item) is not None for item in selected_items
        )
        if has_paused or has_pdf_settings:
            count = len(selected_items)
            if has_paused and has_pdf_settings:
                detail = (
                    "O progresso pausado e as configura\u00e7\u00f5es de PDF "
                    "ser\u00e3o descartados."
                )
            elif has_paused:
                detail = "O progresso pausado ser\u00e1 descartado."
            else:
                detail = "As configura\u00e7\u00f5es de PDF ser\u00e3o descartadas."
            if count == 1:
                prompt = f"Deseja remover 1 livro selecionado da fila? {detail}"
            else:
                prompt = f"Deseja remover {count} livros selecionados da fila? {detail}"
            if not messagebox.askyesno("Confirmar", prompt, default=messagebox.NO):
                return
            if self.queue_running or getattr(self, "queue_checking", False):
                return
        self.book_queue = [
            item for i, item in enumerate(self.book_queue) if i not in selected
        ]
        self.queue_listbox.selection_clear(0, tk.END)
        TranslatorApp._sync_pause_state(self)
        save_queue_state(self.book_queue)
        self._refresh_queue_view()
        update_label = getattr(self, "_update_run_button_label", None)
        if callable(update_label):
            update_label()

    def _get_gdrive_folder_id(self):
        var = getattr(self, "gdrive_folder_id_var", None)
        if var is not None and hasattr(var, "get"):
            val = str(var.get() or "").strip()
            if val:
                return val
        return get_gdrive_folder_id()

    def _current_prefs(self):
        def _str_val(attr, default):
            var = getattr(self, attr, None)
            if var is not None and hasattr(var, "get"):
                return str(var.get() or "").strip()
            return default

        prompt_val = _str_val("prompt_var", "")
        if prompt_val == PROMPT_DEFAULT_LABEL:
            prompt_val = ""
        return {
            "engine": _str_val("engine_var", DEFAULT_GUI_PREFS["engine"]),
            "model": _str_val("model_var", DEFAULT_GUI_PREFS["model"]),
            "effort": _str_val("effort_var", DEFAULT_GUI_PREFS["effort"]),
            "lang": _str_val("lang_var", DEFAULT_GUI_PREFS["lang"])
            or DEFAULT_GUI_PREFS["lang"],
            "deliver_dir": _str_val("deliver_dir", DEFAULT_GUI_PREFS["deliver_dir"]),
            "single_var": bool(self.single_var.get()),
            "resume_var": bool(self.resume_var.get()),
            "continue_on_error_var": bool(self.continue_on_error_var.get()),
            "cleanup_var": bool(self.cleanup_var.get()),
            "gdrive_var": bool(self.gdrive_var.get()),
            "gdrive_folder_id": _str_val("gdrive_folder_id_var", ""),
            "glossary_path": _str_val("glossary_path_var", ""),
            "glossary_auto": bool(
                self.glossary_auto_var.get()
                if hasattr(self, "glossary_auto_var")
                else False
            ),
            "prompt_arg": prompt_val,
            "test_num": clamp_test_num(
                _str_val("sample_count_var", str(SAMPLE_PARAGRAPHS_DEFAULT))
            ),
            "batch_api": bool(
                self.batch_api_var.get() if hasattr(self, "batch_api_var") else False
            ),
        }

    def _save_prefs(self):
        if getattr(self, "_loading_prefs", False):
            return
        if not all(
            hasattr(self, attr)
            for attr in (
                "single_var",
                "resume_var",
                "continue_on_error_var",
                "cleanup_var",
                "gdrive_var",
            )
        ):
            return
        save_prefs(TranslatorApp._current_prefs(self))

    def _on_gdrive_folder_id_change(self, *_args):
        TranslatorApp._save_prefs(self)

    def _on_cleanup_toggle(self):
        if self.cleanup_var.get() and not getattr(
            self, "_cleanup_warning_shown", False
        ):
            self._cleanup_warning_shown = True
            messagebox.showwarning(
                "Aviso — Exclus\u00e3o Permanente",
                "Aten\u00e7\u00e3o: ao concluir a tradu\u00e7\u00e3o, o livro original e os arquivos "
                "tempor\u00e1rios ser\u00e3o apagados permanentemente do disco via os.remove "
                "(sem enviar para a Lixeira).",
            )
        TranslatorApp._save_prefs(self)

    def clear_queue(self):
        if (
            self.queue_running
            or getattr(self, "queue_checking", False)
            or not self.book_queue
        ):
            return
        total = len(self.book_queue)
        if total == 1:
            prompt = (
                "Deseja limpar 1 livro da fila? "
                "O progresso pausado e as configura\u00e7\u00f5es de PDF ser\u00e3o descartados."
            )
        else:
            prompt = (
                f"Deseja limpar todos os {total} livros da fila? "
                "O progresso pausado e as configura\u00e7\u00f5es de PDF ser\u00e3o descartados."
            )
        if not messagebox.askyesno("Confirmar", prompt, default=messagebox.NO):
            return
        self.book_queue = []
        TranslatorApp._sync_pause_state(self)
        save_queue_state(self.book_queue)
        self._refresh_queue_view()
        self._update_run_button_label()

    def move_up(self):
        if self.queue_running or getattr(self, "queue_checking", False):
            return
        sel = self.queue_listbox.curselection()
        if len(sel) != 1 or sel[0] == 0:
            return
        i = sel[0]
        self.book_queue[i - 1], self.book_queue[i] = (
            self.book_queue[i],
            self.book_queue[i - 1],
        )
        save_queue_state(self.book_queue)
        self._refresh_queue_view()
        self.queue_listbox.selection_clear(0, tk.END)
        self.queue_listbox.selection_set(i - 1)
        self.queue_listbox.activate(i - 1)
        self.queue_listbox.see(i - 1)
        TranslatorApp._sync_queue_toolbar_state(self)

    def move_down(self):
        if self.queue_running or getattr(self, "queue_checking", False):
            return
        sel = self.queue_listbox.curselection()
        if len(sel) != 1 or sel[0] >= len(self.book_queue) - 1:
            return
        i = sel[0]
        self.book_queue[i + 1], self.book_queue[i] = (
            self.book_queue[i],
            self.book_queue[i + 1],
        )
        save_queue_state(self.book_queue)
        self._refresh_queue_view()
        self.queue_listbox.selection_clear(0, tk.END)
        self.queue_listbox.selection_set(i + 1)
        self.queue_listbox.activate(i + 1)
        self.queue_listbox.see(i + 1)
        TranslatorApp._sync_queue_toolbar_state(self)

    def _update_queue_row(self, idx):
        listbox = getattr(self, "queue_listbox", None)
        if listbox is None or not (0 <= idx < len(self.book_queue)):
            return
        if listbox.size() != len(self.book_queue):
            self._refresh_queue_view()
            return
        was_selected = listbox.selection_includes(idx)
        prev_yview = listbox.yview()
        item = self.book_queue[idx]
        text = format_queue_item(item)
        listbox.delete(idx)
        listbox.insert(idx, text)
        if hasattr(listbox, "itemconfig"):
            if item.get("status") == STATUS_ERRO:
                listbox.itemconfig(idx, fg="#ba1a1a")
            elif item.get("status") == STATUS_CANCELADO:
                listbox.itemconfig(idx, fg="#5f5e5e")
        if was_selected:
            listbox.selection_set(idx)
        if prev_yview:
            listbox.yview_moveto(prev_yview[0])

    def _refresh_queue_view(self):
        prev_selection = (
            self.queue_listbox.curselection()
            if hasattr(self.queue_listbox, "curselection")
            else ()
        )
        prev_yview = (
            self.queue_listbox.yview() if hasattr(self.queue_listbox, "yview") else None
        )
        self.queue_listbox.delete(0, tk.END)
        for item in self.book_queue:
            self.queue_listbox.insert(tk.END, format_queue_item(item))
            if hasattr(self.queue_listbox, "itemconfig") and hasattr(
                self.queue_listbox, "size"
            ):
                idx = self.queue_listbox.size() - 1
                if item.get("status") == STATUS_ERRO:
                    self.queue_listbox.itemconfig(idx, fg="#ba1a1a")
                elif item.get("status") == STATUS_CANCELADO:
                    self.queue_listbox.itemconfig(idx, fg="#5f5e5e")
        total = len(self.book_queue)
        if hasattr(self.queue_listbox, "selection_set"):
            for idx in prev_selection:
                if 0 <= idx < total:
                    self.queue_listbox.selection_set(idx)
        if prev_yview and hasattr(self.queue_listbox, "yview_moveto"):
            self.queue_listbox.yview_moveto(prev_yview[0])
        if total == 0:
            self.queue_summary_lbl.configure(text="Fila vazia.")
        else:
            self.queue_summary_lbl.configure(text=f"{total} livro(s) na fila.")
        try:
            self.notebook.tab(
                self.tab_queue,
                text=f" \U0001f4d6 Fila de Tradu\u00e7\u00e3o ({total}) ",
            )
        except Exception:
            pass
        TranslatorApp._sync_queue_toolbar_state(self)

    def _update_run_button_label(self):
        has_paused = any(
            item.get("status") == STATUS_PAUSADO for item in self.book_queue
        )
        if self.paused or has_paused:
            self.btn_run.configure(text="\u23f5 CONTINUAR FILA")
        else:
            self.btn_run.configure(text="\u25b6 INICIAR FILA DE TRADU\u00c7\u00c3O")

    def _refresh_completed_view(self):
        self.completed_listbox.delete(0, tk.END)
        for item in self.completed_books:
            name = item.get("name") or os.path.basename(item.get("path", ""))
            date = item.get("completed_at", "")
            suffix = f"  [{date}]" if date else ""
            self.completed_listbox.insert(tk.END, f"\u2714  {name}{suffix}")
        total = len(self.completed_books)
        if total == 0:
            self.completed_summary_lbl.configure(
                text="Nenhum livro conclu\u00eddo ainda."
            )
        else:
            self.completed_summary_lbl.configure(
                text=f"{total} livro(s) traduzido(s) com sucesso."
            )
        try:
            self.notebook.tab(
                self.tab_completed, text=f" \u2705 Livros Conclu\u00eddos ({total}) "
            )
        except Exception:
            pass
        TranslatorApp._sync_completed_toolbar_state(self)

    def open_completed_folder(self):
        sel = self.completed_listbox.curselection()
        if not sel:
            messagebox.showinfo(
                "Aviso", "Selecione um livro na lista de conclu\u00eddos."
            )
            return
        item = self.completed_books[sel[0]]
        path = item.get("path")
        if path and os.path.exists(path):
            norm = os.path.normpath(path)
            subprocess.run(["explorer", f"/select,{norm}"], check=False)
        elif path and os.path.isdir(os.path.dirname(path)):
            subprocess.run(
                ["explorer", os.path.normpath(os.path.dirname(path))], check=False
            )
        else:
            messagebox.showerror(
                "Erro", f"Arquivo n\u00e3o encontrado no disco:\n{path}"
            )

    def upload_selected_completed_to_gdrive(self):
        if getattr(self, "gdrive_uploading", False):
            return
        sel = self.completed_listbox.curselection()
        if not sel:
            messagebox.showinfo(
                "Aviso",
                "Selecione um livro na lista de concluídos para enviar ao Google Drive.",
            )
            return
        folder_id = TranslatorApp._get_gdrive_folder_id(self)
        if not folder_id:
            msg = (
                "Configure o ID da pasta em 'Pasta Google Drive (ID):' nas op\u00e7\u00f5es "
                f"ou defina a vari\u00e1vel de ambiente {GDRIVE_FOLDER_ID_ENV} "
                "antes de enviar arquivos para o Google Drive."
            )
            self.log(f"\n[AVISO GDRIVE] {msg}\n")
            messagebox.showwarning("Google Drive n\u00e3o configurado", msg)
            return
        idx = int(sel[0])
        if 0 <= idx < len(self.completed_books):
            item = self.completed_books[idx]
            path = item.get("path") or item.get("translated_path")
            if path and os.path.isfile(path):
                log_queue = getattr(self, "log_queue", None)
                if log_queue is None:
                    ok = upload_to_gdrive(
                        path, folder_id=folder_id, log_callback=self.log
                    )
                    TranslatorApp._on_gdrive_upload_done(self, path, ok)
                    return

                self.gdrive_uploading = True
                if getattr(self, "_completed_action_buttons", None):
                    TranslatorApp._sync_completed_toolbar_state(self)
                else:
                    btn = getattr(self, "btn_gdrive_upload", None)
                    if btn is not None:
                        btn.configure(state=tk.DISABLED)
                summary_lbl = getattr(self, "completed_summary_lbl", None)
                if summary_lbl is not None:
                    summary_lbl.configure(
                        text=f"Enviando '{os.path.basename(path)}' para o Google Drive..."
                    )

                def work():
                    ok = False
                    try:
                        ok = upload_to_gdrive(
                            path, folder_id=folder_id, log_callback=self.log
                        )
                    finally:
                        log_queue.put(("gdrive_upload_done", path, ok))

                threading.Thread(target=work, daemon=True).start()
            else:
                messagebox.showerror(
                    "Erro", "Arquivo traduzido não encontrado no disco."
                )

    def _on_gdrive_upload_done(self, path, ok):
        self.gdrive_uploading = False
        if getattr(self, "_completed_action_buttons", None):
            TranslatorApp._sync_completed_toolbar_state(self)
        else:
            btn = getattr(self, "btn_gdrive_upload", None)
            if btn is not None:
                btn.configure(state=tk.NORMAL)
        refresh = getattr(self, "_refresh_completed_view", None)
        if callable(refresh):
            refresh()
        if ok:
            messagebox.showinfo(
                "Sucesso",
                f"Livro enviado com sucesso para o Google Drive!\n{os.path.basename(path)}",
            )
        else:
            messagebox.showwarning(
                "Aviso",
                "O upload não pôde ser concluído. Verifique o console de progresso.",
            )

    def open_completed_file(self):
        sel = self.completed_listbox.curselection()
        if not sel:
            messagebox.showinfo(
                "Aviso", "Selecione um livro na lista de conclu\u00eddos."
            )
            return
        item = self.completed_books[sel[0]]
        path = item.get("path")
        if path and os.path.exists(path):
            try:
                os.startfile(os.path.normpath(path))
            except Exception as err:
                messagebox.showerror(
                    "Erro", f"N\u00e3o foi poss\u00edvel abrir o arquivo:\n{err}"
                )
        else:
            messagebox.showerror(
                "Erro", f"Arquivo n\u00e3o encontrado no disco:\n{path}"
            )

    def remove_completed_selected(self):
        sel = self.completed_listbox.curselection()
        if not sel:
            return
        i = sel[0]
        if 0 <= i < len(self.completed_books):
            self.completed_books.pop(i)
            save_completed_state(self.completed_books)
            self._refresh_completed_view()

    def clear_completed(self):
        if not self.completed_books:
            return
        if messagebox.askyesno(
            "Confirmar",
            "Deseja limpar o hist\u00f3rico de livros conclu\u00eddos?\n(Os arquivos traduzidos no disco N\u00c3O ser\u00e3o apagados)",
            default=messagebox.NO,
        ):
            self.completed_books = []
            save_completed_state(self.completed_books)
            self._refresh_completed_view()

    def on_close(self):
        gdrive_uploading = bool(getattr(self, "gdrive_uploading", False))
        gdrive_note = (
            "\n\nUm envio para o Google Drive tamb\u00e9m est\u00e1 em andamento "
            "e ser\u00e1 interrompido."
            if gdrive_uploading
            else ""
        )
        if self.queue_running:
            if not messagebox.askyesno(
                "Fechar aplicativo",
                "A fila de tradu\u00e7\u00e3o ainda est\u00e1 em andamento.\n\n"
                "Deseja pausar o progresso atual e fechar o aplicativo?\n"
                "(Seus livros pendentes e pausados continuar\u00e3o salvos ao reabrir)"
                f"{gdrive_note}",
                default=messagebox.NO,
            ):
                return
            self.pause_requested = True
            proc = getattr(self, "running_proc", None)
            if proc and proc.poll() is None:
                progress_lbl = getattr(self, "progress_lbl", None)
                if progress_lbl is not None:
                    try:
                        progress_lbl.configure(text="Pausando e salvando progresso...")
                    except Exception:
                        pass
                update_idle = getattr(self, "update_idletasks", None)
                if callable(update_idle):
                    try:
                        update_idle()
                    except Exception:
                        pass
                try:
                    if hasattr(signal, "CTRL_BREAK_EVENT"):
                        proc.send_signal(signal.CTRL_BREAK_EVENT)
                    else:
                        proc.terminate()
                except Exception:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                wait_fn = getattr(proc, "wait", None)
                if callable(wait_fn):
                    try:
                        wait_fn(timeout=CLOSE_WAIT_TIMEOUT_S)
                    except subprocess.TimeoutExpired:
                        try:
                            proc.terminate()
                        except Exception:
                            pass
                    except Exception:
                        pass
        elif getattr(self, "sample_running", False):
            if not messagebox.askyesno(
                "Fechar aplicativo",
                "Uma amostra ainda est\u00e1 em andamento.\n\n"
                "Deseja interromper a amostra e fechar o aplicativo?"
                f"{gdrive_note}",
                default=messagebox.NO,
            ):
                return
            proc = getattr(self, "running_proc", None)
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
        elif getattr(self, "queue_checking", False):
            if not messagebox.askyesno(
                "Fechar aplicativo",
                "A verifica\u00e7\u00e3o de requisitos do PDF ainda est\u00e1 em andamento.\n\n"
                "Deseja interromper a verifica\u00e7\u00e3o e fechar o aplicativo?"
                f"{gdrive_note}",
                default=messagebox.NO,
            ):
                return
        elif gdrive_uploading:
            if not messagebox.askyesno(
                "Fechar aplicativo",
                "Um envio para o Google Drive ainda est\u00e1 em andamento.\n\n"
                "Deseja interromper o envio e fechar o aplicativo?",
                default=messagebox.NO,
            ):
                return
        save_queue_state(self.book_queue)
        save_completed_state(self.completed_books)
        TranslatorApp._save_prefs(self)
        if hasattr(self, "_provider_keys"):
            TranslatorApp._persist_active_key(self)
        self.destroy()

    def destroy(self):
        after_id = getattr(self, "_drain_after_id", None)
        if after_id is not None:
            self._drain_after_id = None
            try:
                self.after_cancel(after_id)
            except Exception:
                pass
        super().destroy()

    def log(self, text):
        # Thread-safe: widgets Tk so podem ser alterados na thread principal
        self.log_queue.put(("log", text))

    def _set_item_status(
        self, target, status, percent=None, *, note=_UNSET, clear_temp_flags=False
    ):
        self.log_queue.put(("status", target, status, percent, note, clear_temp_flags))

    def _set_item_percent(self, target, percent):
        self.log_queue.put(("percent", target, percent))

    def _drain_log_queue(self):
        log_chunks = []
        try:
            while True:
                item = self.log_queue.get_nowait()
                if item is None:
                    continue
                kind = item[0]
                if kind == "log":
                    log_chunks.append(item[1])
                elif kind == "book_completed":
                    _, book_path, trans_path = item
                    now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
                    entry = {
                        "name": os.path.basename(trans_path or book_path),
                        "path": trans_path or book_path,
                        "original_name": os.path.basename(book_path),
                        "completed_at": now_str,
                    }
                    self.completed_books.append(entry)
                    self.book_queue = [
                        b for b in self.book_queue if b["path"] != book_path
                    ]
                    save_completed_state(self.completed_books)
                    save_queue_state(self.book_queue)
                    self._refresh_queue_view()
                    self._refresh_completed_view()
                elif kind == "status":
                    _, target, status, percent = item[:4]
                    note = item[4] if len(item) > 4 else _UNSET
                    clear_temp_flags = bool(item[5]) if len(item) > 5 else False

                    def _apply_status(
                        entry,
                        status=status,
                        percent=percent,
                        note=note,
                        clear_temp_flags=clear_temp_flags,
                    ):
                        entry["status"] = status
                        if percent is not None:
                            entry["percent"] = percent
                        if note is None:
                            entry.pop("note", None)
                        elif note is not _UNSET:
                            entry["note"] = note
                        if clear_temp_flags:
                            entry.pop("_new_bundle", None)
                            entry.pop("_keep_edited", None)

                    updated = False
                    if isinstance(target, int):
                        if 0 <= target < len(self.book_queue):
                            _apply_status(self.book_queue[target])
                            updated = True
                    elif isinstance(target, str):
                        for b in self.book_queue:
                            if b["path"] == target:
                                _apply_status(b)
                                updated = True
                                break
                    if updated:
                        save_queue_state(self.book_queue)
                        self._refresh_queue_view()
                        self._update_run_button_label()
                        if (
                            status == STATUS_TRADUZINDO
                            and percent is not None
                            and not getattr(self, "stop_requested", False)
                            and not getattr(self, "pause_requested", False)
                        ):
                            TranslatorApp._set_progress_bar(
                                self, mode="determinate", value=percent, running=False
                            )
                elif kind == "percent":
                    _, target, percent = item
                    updated_idx = None
                    if isinstance(target, int):
                        if 0 <= target < len(self.book_queue):
                            self.book_queue[target]["percent"] = percent
                            updated_idx = target
                    elif isinstance(target, str):
                        for idx, b in enumerate(self.book_queue):
                            if b["path"] == target:
                                b["percent"] = percent
                                updated_idx = idx
                                break
                    if updated_idx is not None:
                        TranslatorApp._update_queue_row(self, updated_idx)
                        if not getattr(self, "stop_requested", False) and not getattr(
                            self, "pause_requested", False
                        ):
                            TranslatorApp._set_progress_bar(
                                self, mode="determinate", value=percent, running=False
                            )
                            progress_lbl = getattr(self, "progress_lbl", None)
                            if progress_lbl is not None:
                                book_name = os.path.basename(
                                    self.book_queue[updated_idx]["path"]
                                )
                                progress_lbl.configure(
                                    text=f"Processando: {book_name} \u2014 {percent}% ({len(self.book_queue)} na fila)"
                                )
                elif kind == "translated_path":
                    _, target, trans_path = item
                    if isinstance(target, int) and 0 <= target < len(self.book_queue):
                        self.book_queue[target]["translated_path"] = trans_path
                        self._refresh_queue_view()
                    elif isinstance(target, str):
                        for b in self.book_queue:
                            if b["path"] == target:
                                b["translated_path"] = trans_path
                                self._refresh_queue_view()
                                break
                elif kind == "source_edited":
                    self._ask_edited_source(item[1])
                elif kind == "gdrive_upload_done":
                    TranslatorApp._on_gdrive_upload_done(self, item[1], item[2])
                elif kind == "pdf_preflight_done":
                    item[1]._on_preflight_done(item[2])
                elif kind == "queue_preflight_done":
                    TranslatorApp._on_queue_preflight_done(self, item[1])
                elif kind == "sample_done":
                    TranslatorApp._finish_sample_ui(self)
                    self._show_sample_result(item[1], item[2])
                elif kind == "translation_sample_done":
                    TranslatorApp._finish_sample_ui(self)
                    self._show_translation_sample_result(item[1], item[2], item[3])
                elif kind == "sample_error":
                    TranslatorApp._finish_sample_ui(self)
                    level = item[3] if len(item) > 3 else "error"
                    TranslatorApp._show_sample_error(
                        self, item[1], item[2], level=level
                    )
                elif kind == "progress_label":
                    _, text = item
                    self.progress_lbl.configure(text=text)
                elif kind == "queue_done":
                    paused = item[1]
                    summary = item[2] if len(item) > 2 else None
                    TranslatorApp._on_queue_finished(self, paused, summary=summary)
        except queue.Empty:
            pass
        finally:
            if log_chunks:
                self._append_log_text("".join(log_chunks))
        if self.winfo_exists():
            self._drain_after_id = self.after(150, self._drain_log_queue)

    def _on_queue_finished(self, paused, summary=None):
        self.queue_running = False
        self.paused = paused
        self._active_run_config = None
        save_queue_state(self.book_queue)
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_run", None),
            True,
            active_bg=ACTION_BTN_RUN_BG,
            active_fg=ACTION_BTN_RUN_FG,
        )
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_pause", None),
            False,
            active_bg=ACTION_BTN_PAUSE_BG,
            active_fg=ACTION_BTN_PAUSE_FG,
        )
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_stop", None),
            False,
            active_bg=ACTION_BTN_STOP_BG,
            active_fg=ACTION_BTN_STOP_FG,
        )
        TranslatorApp._set_controls_locked(self, False)
        update_label = getattr(self, "_update_run_button_label", None)
        if callable(update_label):
            update_label()
        completed = int((summary or {}).get("completed", 0) or 0)
        failed = int((summary or {}).get("failed", 0) or 0)
        canceled = int((summary or {}).get("canceled", 0) or 0)
        final_value = (
            100
            if (not paused and completed > 0 and failed == 0 and canceled == 0)
            else 0
        )
        TranslatorApp._set_progress_bar(
            self, mode="determinate", value=final_value, running=False
        )
        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None:
            if paused:
                progress_lbl.configure(text="Fila pausada.")
            else:
                progress_lbl.configure(text=format_queue_summary(summary))

    # ------------------------------------------------------------------
    # Execucao da fila
    # ------------------------------------------------------------------
    def _runnable_queue_items(self):
        statuses = runnable_statuses(getattr(self, "paused", False))
        return [item for item in self.book_queue if item.get("status") in statuses]

    def start_queue(self):
        if (
            self.queue_running
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
        ):
            return
        if not self.book_queue:
            messagebox.showerror(
                "Aviso", "Adicione pelo menos um livro \u00e0 fila antes de continuar."
            )
            return

        for item in self.book_queue:
            if not os.path.exists(item["path"]):
                messagebox.showerror(
                    "Aviso", f"Arquivo n\u00e3o encontrado: {item['path']}"
                )
                return

        runnable = TranslatorApp._runnable_queue_items(self)
        engine = self.engine_var.get()
        # A chave de IA so e exigida se algum item vai para um provedor: converter
        # PDF sem traduzir nao precisa de chave.
        needs_translation = any(
            pdf_epub_item_settings(i) is None
            or pdf_epub_item_settings(i).mode == pej.MODE_TRANSLATE
            for i in runnable
        )
        api_format = engine_to_api_format(engine)
        if needs_translation and api_format is not None:
            explicit_key = self.key_var.get().strip()
            env_key_name = active_env_key_name(api_format)
            if not explicit_key and not env_key_name:
                env_names = ", ".join(FORMAT_ENV_KEYS.get(api_format, ()))
                messagebox.showerror(
                    "Aviso",
                    "Por favor, insira a API Key exigida por esta ferramenta "
                    f"(ou defina uma vari\u00e1vel de ambiente: {env_names}).",
                )
                return
            if explicit_key and hasattr(self, "_provider_keys"):
                self._active_key_provider = api_format
                TranslatorApp._persist_active_key(self)
        if needs_translation:
            glossary_val = (
                self.glossary_path_var.get().strip()
                if hasattr(self, "glossary_path_var")
                else ""
            )
            prompt_val = (
                self.prompt_var.get().strip() if hasattr(self, "prompt_var") else ""
            )
            quality_errors = validate_quality_inputs(
                engine, glossary_path=glossary_val, prompt_value=prompt_val
            )
            if quality_errors:
                messagebox.showerror(
                    "Configura\u00e7\u00e3o inv\u00e1lida",
                    "\n\n".join(quality_errors),
                )
                return
        gdrive_var = getattr(self, "gdrive_var", None)
        gdrive_enabled = bool(
            gdrive_var.get()
            if gdrive_var is not None and hasattr(gdrive_var, "get")
            else gdrive_var
        )
        has_gdrive_eligible = any(pdf_epub_item_settings(i) is None for i in runnable)
        if (
            gdrive_enabled
            and has_gdrive_eligible
            and not TranslatorApp._get_gdrive_folder_id(self)
        ):
            proceed = messagebox.askyesno(
                "Pasta do Google Drive n\u00e3o informada",
                "A op\u00e7\u00e3o 'Salvar automaticamente no Google Drive' est\u00e1 marcada, "
                "mas nenhum ID de pasta foi informado nas op\u00e7\u00f5es ou na vari\u00e1vel "
                f"de ambiente {GDRIVE_FOLDER_ID_ENV}.\n\n"
                "Deseja continuar a tradu\u00e7\u00e3o sem enviar para o Google Drive?",
                default=messagebox.NO,
            )
            if not proceed:
                return
        parsers = TranslatorApp._collect_pdf_epub_parsers(self, runnable)
        if parsers is None:
            return
        if parsers:
            self.queue_checking = True
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_run", None),
                False,
                active_bg=ACTION_BTN_RUN_BG,
                active_fg=ACTION_BTN_RUN_FG,
            )
            TranslatorApp._set_controls_locked(self, True)
            TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
            if getattr(self, "progress_lbl", None) is not None:
                self.progress_lbl.configure(text="Verificando requisitos do PDF...")

            def check_preflight():
                failed_report = None
                for parser in sorted(parsers):
                    report = run_pdf_preflight(VENV_PYTHON, parser)
                    if not report.ok:
                        failed_report = report
                        break
                self.log_queue.put(("queue_preflight_done", failed_report))

            threading.Thread(target=check_preflight, daemon=True).start()
            return

        TranslatorApp._begin_queue_execution(self)

    def _on_queue_preflight_done(self, failed_report):
        self.queue_checking = False
        if failed_report is not None:
            self._datalab_ok = set()
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_run", None),
                True,
                active_bg=ACTION_BTN_RUN_BG,
                active_fg=ACTION_BTN_RUN_FG,
            )
            TranslatorApp._set_controls_locked(self, False)
            TranslatorApp._set_progress_bar(
                self, mode="determinate", value=0, running=False
            )
            if getattr(self, "progress_lbl", None) is not None:
                self.progress_lbl.configure(text="")
            messagebox.showwarning("Requisitos do PDF", failed_report.text())
            return
        TranslatorApp._begin_queue_execution(self)

    def _begin_queue_execution(self):
        if not self.paused:
            for item in TranslatorApp._runnable_queue_items(self):
                if item["status"] in (STATUS_CANCELADO, STATUS_ERRO):
                    item["status"] = STATUS_PENDENTE
                    item["percent"] = None
                    item.pop("note", None)
            self.clear_log()

        self._refresh_queue_view()
        save_queue_state(self.book_queue)

        run_config = TranslatorApp._build_run_config(self)
        self._active_run_config = run_config
        work_items = [
            dict(item)
            for item in self.book_queue
            if item.get("status") in (STATUS_PENDENTE, STATUS_PAUSADO)
        ]

        self.stop_requested = False
        self.pause_requested = False
        self.paused = False
        self.queue_running = True
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_run", None),
            False,
            active_bg=ACTION_BTN_RUN_BG,
            active_fg=ACTION_BTN_RUN_FG,
        )
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_pause", None),
            True,
            active_bg=ACTION_BTN_PAUSE_BG,
            active_fg=ACTION_BTN_PAUSE_FG,
        )
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_stop", None),
            True,
            active_bg=ACTION_BTN_STOP_BG,
            active_fg=ACTION_BTN_STOP_FG,
        )
        TranslatorApp._set_controls_locked(self, True)
        TranslatorApp._set_progress_bar(
            self, mode="determinate", value=0, running=False
        )

        def _start_worker():
            sig = inspect.signature(self._run_queue)
            params = list(sig.parameters.values())
            has_varargs = any(
                p.kind == inspect.Parameter.VAR_POSITIONAL for p in params
            )
            if has_varargs or len(params) >= 2:
                self._run_queue(run_config, work_items)
            elif len(params) == 1:
                self._run_queue(run_config)
            else:
                self._run_queue()

        thread = threading.Thread(target=_start_worker, daemon=True)
        thread.start()

    def _run_queue(self, run_config=None, work_items=None):
        if run_config is None:
            run_config = TranslatorApp._build_run_config(self)
        if work_items is None:
            work_items = [
                dict(item)
                for item in self.book_queue
                if item.get("status") in (STATUS_PENDENTE, STATUS_PAUSADO)
            ]
        engine = run_config.engine
        lang = run_config.lang
        api_key = run_config.api_key
        ended_in_pause = False
        completed_count = 0
        failed_count = 0
        canceled_count = 0

        if self.stop_requested or self.pause_requested:
            ended_in_pause = self.pause_requested
        else:
            for idx, target_item in enumerate(work_items):
                if self.stop_requested or self.pause_requested:
                    ended_in_pause = self.pause_requested
                    break

                book_path = target_item["path"]
                self.last_stop_status = None
                self.last_error_note = None
                total_remaining = len(work_items) - idx
                self.log_queue.put(
                    (
                        "progress_label",
                        f"Processando: {os.path.basename(book_path)} ({total_remaining} na fila)",
                    )
                )
                self._set_item_status(
                    book_path,
                    STATUS_TRADUZINDO,
                    percent=0,
                    note=None,
                    clear_temp_flags=True,
                )
                self.log(
                    f"\n======================== {os.path.basename(book_path)} ({total_remaining} na fila) ========================\n"
                )

                pdf_settings = pdf_epub_item_settings(target_item)
                if pdf_settings is not None:
                    ok, saved_book = self._run_pdf_epub_book(
                        target_item, pdf_settings, engine, lang, api_key, run_config
                    )
                elif "Antigravity" in engine:
                    ok = self._run_antigravity_book(book_path, lang, run_config)
                    saved_book = None
                else:
                    ok, saved_book = self._run_cli_book(
                        book_path, engine, lang, api_key, book_path, run_config
                    )

                if self.pause_requested:
                    self._set_item_status(book_path, STATUS_PAUSADO)
                    self.log(
                        "\n[PAUSADO] Progresso salvo. Use 'Continuar Fila' para retomar deste ponto.\n"
                    )
                    ended_in_pause = True
                    break
                elif self.stop_requested:
                    canceled_count += 1
                    self._set_item_status(
                        book_path,
                        STATUS_CANCELADO,
                        note="Cancelado pelo usu\u00e1rio",
                    )
                    break
                elif getattr(self, "last_stop_status", None):
                    # O motor parou por causa do provedor ou de um trecho que nao
                    # voltou inteiro. Nao e sucesso nem erro final: o checkpoint
                    # fica (nada e apagado) e o item aguarda "Continuar fila"
                    # depois que o usuario reconectar ou ajustar o provedor.
                    note = STOP_NOTES[self.last_stop_status]
                    self._set_item_status(book_path, STATUS_PAUSADO, note=note)
                    self.log(
                        f"\n[{note.upper()}] Progresso e checkpoint preservados; nenhum arquivo foi apagado.\n"
                    )
                    ended_in_pause = True
                    break
                elif ok and pdf_settings is not None:
                    # PDF -> EPUB: o PDF, o bundle e o source.md nunca sao apagados e
                    # nada sobe sozinho para a nuvem. A entrega em pasta e opcional.
                    trans_book = None
                    if saved_book:
                        clean_saved = saved_book.strip().strip("'\"")
                        if not os.path.isabs(clean_saved):
                            clean_saved = os.path.join(
                                os.path.dirname(book_path), clean_saved
                            )
                        if _is_valid_epub(clean_saved):
                            trans_book = os.path.abspath(clean_saved)
                    if not trans_book:
                        expected_epub = (
                            pej.converted_epub_path(book_path, pdf_settings.pages)
                            if pdf_settings.mode == pej.MODE_CONVERT
                            else pej.bilingual_epub_path(book_path, pdf_settings.pages)
                        )
                        if _is_valid_epub(expected_epub):
                            trans_book = os.path.abspath(expected_epub)
                        else:
                            candidate = find_translated_book(
                                book_path, pages=pdf_settings.pages
                            )
                            if _is_valid_epub(candidate):
                                trans_book = candidate
                    if trans_book:
                        completed_count += 1
                        deliver_sig = inspect.signature(self._deliver_if_asked)
                        if len(deliver_sig.parameters) >= 2:
                            self._deliver_if_asked(
                                trans_book, deliver_dir=run_config.deliver_dir
                            )
                        else:
                            self._deliver_if_asked(trans_book)
                        self.log_queue.put(("book_completed", book_path, trans_book))
                    else:
                        failed_count += 1
                        self._set_item_status(
                            book_path,
                            STATUS_ERRO,
                            note="Nenhum EPUB gerado ap\u00f3s convers\u00e3o",
                        )
                        self.log(
                            "\n[ERRO] O processo terminou, mas nenhum EPUB foi encontrado; nada foi marcado como concluido.\n"
                        )
                elif ok:
                    completed_count += 1
                    trans_book = find_translated_book(book_path, saved_book)
                    if run_config.cleanup and saved_book:
                        if trans_book:
                            self.log(
                                "\n[LIMPEZA] Removendo livro original e arquivos tempor\u00e1rios...\n"
                            )
                            cleanup_translation_artifacts(
                                book_path, trans_book, log_callback=self.log
                            )
                        else:
                            self.log(
                                "\n[AVISO LIMPEZA] Livro traduzido n\u00e3o localizado no disco. Por seguran\u00e7a, o livro original foi mantido.\n"
                            )
                    if run_config.gdrive_upload and trans_book:
                        folder_id = (
                            run_config.gdrive_folder_id or get_gdrive_folder_id()
                        )
                        if not folder_id:
                            self.log(
                                "\n[AVISO GDRIVE] Upload autom\u00e1tico ignorado: informe o ID em "
                                f"'Pasta Google Drive (ID):' nas op\u00e7\u00f5es ou defina {GDRIVE_FOLDER_ID_ENV} "
                                "para ativar o envio.\n"
                            )
                        else:
                            upload_to_gdrive(
                                trans_book, folder_id=folder_id, log_callback=self.log
                            )
                    self.log_queue.put(("book_completed", book_path, trans_book))
                else:
                    note = (
                        getattr(self, "last_error_note", None)
                        or "Falha no processamento (ver log)"
                    )
                    failed_count += 1
                    self._set_item_status(book_path, STATUS_ERRO, note=note)
                    if not run_config.continue_on_error:
                        self.log(
                            "\n[FILA INTERROMPIDA] Um livro falhou e 'Continuar mesmo se falhar' est\u00e1 desmarcado.\n"
                        )
                        break

        summary = {
            "completed": completed_count,
            "failed": failed_count,
            "canceled": canceled_count,
        }
        if ended_in_pause:
            self.log_queue.put(("queue_done", True, summary))
        else:
            self.log(
                "\n======================== Fila finalizada ========================\n"
            )
            summary_text = format_queue_summary(summary)
            if summary_text:
                self.log(f"{summary_text}\n")
            self.log_queue.put(("queue_done", False, summary))

    # ------------------------------------------------------------------
    # PDF -> EPUB
    # ------------------------------------------------------------------
    def _deliver_if_asked(self, book, deliver_dir=None):
        if deliver_dir is not None:
            folder = str(deliver_dir).strip()
        else:
            active_cfg = getattr(self, "_active_run_config", None)
            if active_cfg is not None:
                folder = active_cfg.deliver_dir
            else:
                raw_folder = getattr(self, "deliver_dir", None)
                folder = (
                    raw_folder.get().strip()
                    if raw_folder is not None and hasattr(raw_folder, "get")
                    else ""
                )
        if not folder:
            return
        try:
            dest = pej.deliver_copy(book, folder, overwrite=False)
            self.log(f"[ENTREGA] Copia segura salva em: {dest}\n")
        except FileExistsError as err:
            self.log(
                f"[ENTREGA] Ja existe um arquivo em {err}; nao foi sobrescrito. "
                f"Use 'Entregar em pasta...' na aba de concluidos para decidir.\n"
            )
        except OSError as err:
            self.log(f"[ENTREGA] Nao foi possivel copiar: {err}\n")

    def _run_pdf_epub_book(
        self, item, settings, engine, lang, api_key, run_config=None
    ):
        """Executa um PDF da fila no modo escolhido. Retorna (ok, caminho do livro)."""
        book_path = item["path"]
        env = pej.child_environment(os.environ, settings)
        hooks = {"edited": False}

        def hook(line):
            if pej.is_source_edited_line(line):
                hooks["edited"] = True

        if settings.mode == pej.MODE_TRANSLATE:
            if run_config is not None:
                model = run_config.model or None
                effort = run_config.effort or None
                glossary_path = run_config.glossary_path or None
                glossary_auto = run_config.glossary_auto
                prompt_arg = run_config.prompt_arg or None
                batch_api = run_config.batch_api
            else:
                model = self.model_var.get().strip() or None
                effort = self.effort_var.get().strip() or None
                glossary_path = (
                    self.glossary_path_var.get().strip()
                    if hasattr(self, "glossary_path_var")
                    else None
                )
                glossary_auto = (
                    bool(self.glossary_auto_var.get())
                    if hasattr(self, "glossary_auto_var")
                    else False
                )
                prompt_arg = (
                    self.prompt_var.get().strip()
                    if hasattr(self, "prompt_var")
                    else None
                )
                batch_api = (
                    bool(self.batch_api_var.get())
                    if hasattr(self, "batch_api_var")
                    else False
                )
            cmd = build_pdf_epub_translate_command(
                VENV_PYTHON,
                book_path,
                engine,
                lang,
                settings,
                api_key=api_key,
                model=model,
                effort=effort,
                glossary_path=glossary_path,
                glossary_auto=glossary_auto,
                prompt_arg=prompt_arg,
                batch_api=batch_api,
            )
        else:
            cmd = pej.build_pdf_epub_command(
                VENV_PYTHON,
                book_path,
                settings,
                new_bundle=bool(item.get("_new_bundle")),
                keep_edited_source=bool(item.get("_keep_edited")),
                datalab_confirmed=book_path in getattr(self, "_datalab_ok", set()),
            )
        self.log(f"Iniciando comando:\n{' '.join(pej.redact_command(cmd))}\n\n")
        ok, saved = self._run_process(cmd, book_path, env=env, line_hook=hook)
        item.pop("_new_bundle", None)
        item.pop("_keep_edited", None)
        if hooks["edited"] and not ok:
            self.log_queue.put(("source_edited", book_path))
            self.last_stop_status = "edited"
        return ok, saved

    def _active_pdf_epub_dialog(self):
        dlg = getattr(self, "_pdf_epub_dialog", None)
        if dlg is None:
            return None
        try:
            if dlg.winfo_exists():
                return dlg
        except Exception:
            pass
        self._pdf_epub_dialog = None
        return None

    def _finish_sample_ui(self):
        self.sample_running = False
        dlg = TranslatorApp._active_pdf_epub_dialog(self)
        if dlg is not None:
            dlg.set_busy(False)
        if not getattr(self, "queue_running", False) and not getattr(
            self, "queue_checking", False
        ):
            btn_run = getattr(self, "btn_run", None)
            if btn_run is not None:
                btn_run.configure(state=tk.NORMAL, bg="#2e7d32")
            TranslatorApp._set_controls_locked(self, False)
            TranslatorApp._set_progress_bar(
                self, mode="determinate", value=0, running=False
            )
            progress_lbl = getattr(self, "progress_lbl", None)
            if progress_lbl is not None:
                progress_lbl.configure(text="")

    def _show_sample_error(self, title, message, level="error"):
        if level == "warning":
            messagebox.showwarning(title, message)
        else:
            messagebox.showerror(title, message)

    def _show_translation_sample_result(self, output_path, test_num, source_path):
        self._sample_preview_dialog = SamplePreviewDialog(
            self, output_path, test_num, source_path=source_path
        )

    def start_sample_preview(self):
        """Executa uma amostra isolada (--test --test_num N) do livro selecionado na fila."""
        if (
            self.queue_running
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
        ):
            messagebox.showinfo("Aviso", "Aguarde o processo atual terminar.")
            return
        if not self.book_queue:
            messagebox.showerror(
                "Aviso",
                "Adicione pelo menos um livro \u00e0 fila antes de testar uma amostra.",
            )
            return

        sel = (
            self.queue_listbox.curselection() if hasattr(self, "queue_listbox") else ()
        )
        if sel:
            target_item = self.book_queue[int(sel[0])]
        elif len(self.book_queue) == 1:
            target_item = self.book_queue[0]
        else:
            messagebox.showinfo(
                "Aviso", "Selecione um livro na fila para testar a amostra."
            )
            return

        book_path = target_item["path"]
        if not os.path.exists(book_path):
            messagebox.showerror("Aviso", f"Arquivo n\u00e3o encontrado: {book_path}")
            return

        run_config = TranslatorApp._build_run_config(self)
        caps = engine_capabilities(run_config.engine)
        if not caps["sample_preview"]:
            messagebox.showerror(
                "Aviso",
                "Pr\u00e9via de amostra n\u00e3o est\u00e1 dispon\u00edvel para o Antigravity CLI.",
            )
            return

        api_format = engine_to_api_format(run_config.engine)
        if api_format is not None:
            explicit_key = run_config.api_key
            env_key_name = active_env_key_name(api_format)
            if not explicit_key and not env_key_name:
                env_names = ", ".join(FORMAT_ENV_KEYS.get(api_format, ()))
                messagebox.showerror(
                    "Aviso",
                    "Por favor, insira a API Key exigida por esta ferramenta "
                    f"(ou defina uma vari\u00e1vel de ambiente: {env_names}).",
                )
                return
            if explicit_key and hasattr(self, "_provider_keys"):
                self._active_key_provider = api_format
                TranslatorApp._persist_active_key(self)

        quality_errors = validate_quality_inputs(
            run_config.engine,
            glossary_path=run_config.glossary_path,
            prompt_value=run_config.prompt_arg,
        )
        if quality_errors:
            messagebox.showerror(
                "Configura\u00e7\u00e3o inv\u00e1lida",
                "\n\n".join(quality_errors),
            )
            return

        test_num = clamp_test_num(run_config.test_num)
        self.sample_running = True
        self.stop_requested = False
        self.pause_requested = False
        self.last_stop_status = None
        btn_run = getattr(self, "btn_run", None)
        if btn_run is not None:
            btn_run.configure(state=tk.DISABLED, bg="#555555")
        TranslatorApp._set_controls_locked(self, True)
        TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None:
            progress_lbl.configure(
                text=f"Executando amostra ({test_num} par\u00e1grafos): {os.path.basename(book_path)}"
            )

        def work():
            finished_queued = False
            try:
                cmd = build_translate_command(
                    VENV_PYTHON,
                    book_path,
                    run_config.engine,
                    run_config.lang,
                    api_key=run_config.api_key,
                    test_mode=True,
                    single_mode=run_config.single_mode,
                    has_checkpoint=False,
                    resume_wanted=False,
                    model=run_config.model or None,
                    effort=run_config.effort or None,
                    optimize_batches=False,
                    test_num=test_num,
                    glossary_path=run_config.glossary_path or None,
                    glossary_auto=run_config.glossary_auto,
                    prompt_arg=run_config.prompt_arg or None,
                    batch_api=False,
                )
                self.log(
                    f"\n[AMOSTRA {test_num} PAR\u00c1GRAFOS] {' '.join(pej.redact_command(cmd))}\n\n"
                )
                ok, saved_book = self._run_process(cmd, None)
                if ok:
                    output_path = find_translated_book(book_path, saved_book) or (
                        saved_book or ""
                    )
                    self.log_queue.put(
                        ("translation_sample_done", output_path, test_num, book_path)
                    )
                    finished_queued = True
                else:
                    msg = (
                        getattr(self, "last_error_note", None)
                        or "N\u00e3o foi poss\u00edvel gerar a amostra; veja o log acima."
                    )
                    self.log_queue.put(("sample_error", "Amostra", msg, "error"))
                    finished_queued = True
            except Exception as err:
                msg = f"Falha ao executar a amostra: {err}"
                self.log(f"\n[AMOSTRA] {msg}\n")
                self.log_queue.put(("sample_error", "Amostra", msg, "error"))
                finished_queued = True
            finally:
                if not finished_queued:
                    self.log_queue.put(
                        (
                            "sample_error",
                            "Amostra",
                            "Amostra interrompida inesperadamente.",
                            "error",
                        )
                    )

        threading.Thread(target=work, daemon=True).start()

    def run_sample(self, book_path, settings):
        """Amostra local de ate 2 paginas, fora da fila e sem tocar no livro final."""
        if (
            getattr(self, "queue_running", False)
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
        ):
            messagebox.showinfo("Aviso", "Aguarde o processo atual terminar.")
            return
        self.sample_running = True
        dlg = TranslatorApp._active_pdf_epub_dialog(self)
        if dlg is not None:
            dlg.set_busy(True, "Executando amostra do PDF...")
        TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None:
            progress_lbl.configure(text="Preparando amostra do PDF...")

        def work():
            finished_queued = False
            try:
                page_count = pej.pdf_page_count(book_path)
                sample = pej.PdfEpubSettings(
                    mode=pej.MODE_SAMPLE,
                    parser=pej.PARSER_DOCLING,
                    pages=settings.pages or pej.default_sample_pages(page_count),
                    ocr=settings.ocr,
                    ocr_lang=settings.ocr_lang,
                )
                problems = pej.validate_settings(sample, page_count=page_count)
                if problems:
                    self.log_queue.put(
                        ("sample_error", "Amostra", "\n".join(problems), "error")
                    )
                    finished_queued = True
                    return
                self.log_queue.put(
                    ("progress_label", "Verificando requisitos do PDF...")
                )
                report = run_pdf_preflight(VENV_PYTHON, pej.PARSER_DOCLING)
                if not report.ok:
                    self.log_queue.put(
                        (
                            "sample_error",
                            "Requisitos do PDF",
                            report.text(),
                            "warning",
                        )
                    )
                    finished_queued = True
                    return
                self.log_queue.put(
                    (
                        "progress_label",
                        f"Executando amostra: {os.path.basename(book_path)}",
                    )
                )
                found = {}

                def hook(line):
                    parsed = pej.parse_sample_line(line)
                    if parsed:
                        found[parsed[0]] = parsed[1]

                cmd = pej.build_pdf_epub_command(VENV_PYTHON, book_path, sample)
                self.log(f"\n[AMOSTRA] {' '.join(pej.redact_command(cmd))}\n")
                ok, _ = self._run_process(
                    cmd,
                    book_path,
                    env=pej.child_environment(os.environ, sample),
                    line_hook=hook,
                )
                if ok and found.get("source"):
                    self.log_queue.put(
                        ("sample_done", found["source"], found.get("summary") or {})
                    )
                    finished_queued = True
                else:
                    msg = "Nao foi possivel gerar a amostra; veja o log acima."
                    self.log(f"\n[AMOSTRA] {msg}\n")
                    self.log_queue.put(("sample_error", "Amostra", msg, "error"))
                    finished_queued = True
            except Exception as err:
                msg = f"Falha ao executar a amostra: {err}"
                self.log(f"\n[AMOSTRA] {msg}\n")
                self.log_queue.put(("sample_error", "Amostra", msg, "error"))
                finished_queued = True
            finally:
                if not finished_queued:
                    self.log_queue.put(
                        (
                            "sample_error",
                            "Amostra",
                            "Amostra interrompida inesperadamente.",
                            "error",
                        )
                    )

        threading.Thread(target=work, daemon=True).start()

    def open_pdf_epub_dialog(self):
        existing = TranslatorApp._active_pdf_epub_dialog(self)
        if existing is not None:
            existing.lift()
            existing.focus_force()
            return
        sel = self.queue_listbox.curselection()
        if len(sel) != 1:
            messagebox.showinfo("Aviso", "Selecione um unico PDF da fila.")
            return
        item = self.book_queue[sel[0]]
        if not pej.is_pdf(item["path"]):
            messagebox.showinfo(
                "Aviso", "'Transformar em EPUB' vale so para arquivos PDF."
            )
            return
        if (
            self.queue_running
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
        ):
            return
        self._pdf_epub_dialog = PdfEpubDialog(self, item)

    def _choose_deliver_dir(self):
        folder = filedialog.askdirectory(
            title="Pasta de entrega", initialdir=self.last_dir
        )
        if folder:
            self.deliver_dir.set(folder)

    def _ask_edited_source(self, book_path):
        """source.md editado: continuar com ele ou gerar um bundle novo, separado."""
        item = next((b for b in self.book_queue if b["path"] == book_path), None)
        if item is None:
            return
        answer = messagebox.askyesnocancel(
            "source.md editado",
            "O source.md deste livro foi editado e a nova extracao o sobrescreveria.\n\n"
            "Sim = continuar com a versao editada\n"
            "Nao = gerar um bundle novo, separado (o antigo fica intacto)\n"
            "Cancelar = nao fazer nada agora",
        )
        if answer is True:
            item["_keep_edited"] = True
        elif answer is False:
            item["_new_bundle"] = True
        else:
            return
        self.log("[INFO] Escolha registrada; use 'Continuar fila' para seguir.\n")

    def _show_sample_result(self, source_path, summary):
        lines = [
            f"Paginas: {summary.get('pages')}",
            f"Titulos: {summary.get('headings', 0)}  Figuras: {summary.get('images', 0)}  "
            f"Tabelas: {summary.get('tables', 0)}  Formulas: {summary.get('formulas', 0)}",
            f"Caracteres de texto: {summary.get('characters', 0)}",
        ]
        for title in summary.get("heading_titles") or []:
            lines.append(f"  {title}")
        for alert in summary.get("alerts") or []:
            lines.append(f"ALERTA: {alert}")
        lines.append(
            "\nA amostra e local e separada do livro final; nada foi traduzido ou enviado."
        )
        self.log("\n[AMOSTRA] " + "\n".join(lines) + f"\nsource.md: {source_path}\n")
        lines.append("Abrir o source.md da amostra?")
        if messagebox.askyesno("Amostra pronta", "\n".join(lines)):
            try:
                os.startfile(os.path.normpath(source_path))
            except Exception as err:
                messagebox.showerror(
                    "Erro", f"Nao foi possivel abrir o arquivo:\n{err}"
                )

    def deliver_selected_completed(self):
        sel = self.completed_listbox.curselection()
        if not sel:
            messagebox.showinfo("Aviso", "Selecione um livro na lista de concluidos.")
            return
        path = self.completed_books[sel[0]].get("path")
        if not path or not os.path.isfile(path):
            messagebox.showerror("Erro", f"Arquivo nao encontrado no disco:\n{path}")
            return
        folder = filedialog.askdirectory(
            title="Pasta de entrega", initialdir=self.last_dir
        )
        if not folder:
            return
        _, conflict = pej.safe_copy_target(path, folder)
        overwrite = False
        if conflict:
            if not messagebox.askyesno(
                "Arquivo ja existe",
                "Ja existe um arquivo com esse nome na pasta. Substituir?",
                default=messagebox.NO,
            ):
                return
            overwrite = True
        try:
            dest = pej.deliver_copy(path, folder, overwrite=overwrite)
            messagebox.showinfo("Entrega", f"Copia salva em:\n{dest}")
        except OSError as err:
            messagebox.showerror("Erro", f"Nao foi possivel copiar: {err}")

    def _collect_pdf_epub_parsers(self, items=None):
        """Valida e coleta confirmacoes interativas na thread principal.

        Retorna o conjunto de parsers que exigem pre-checagem, ou None se algo
        falhar ou o usuario cancelar.
        """
        self._datalab_ok = set()
        if items is None:
            items = TranslatorApp._runnable_queue_items(self)
        confirmed_datalab = set()
        engine = self.engine_var.get()
        parsers = set()
        for item in items:
            settings = pdf_epub_item_settings(item)
            if settings is None:
                continue
            name = os.path.basename(item["path"])
            if settings.mode == pej.MODE_SAMPLE:
                messagebox.showerror(
                    "Aviso",
                    f"'{name}' esta em modo de amostra: use o botao de teste ou escolha converter.",
                )
                return None
            if settings.mode == pej.MODE_TRANSLATE and "Antigravity" in engine:
                messagebox.showerror(
                    "Aviso",
                    f"'{name}': a rota PDF -> EPUB bilingue nao funciona com o Antigravity.",
                )
                return None
            confirmed = False
            if settings.parser == pej.PARSER_DATALAB:
                if not messagebox.askyesno(
                    "Enviar ao Datalab?",
                    pej.datalab_confirmation_text(item["path"], settings),
                ):
                    return None
                confirmed = True
                confirmed_datalab.add(item["path"])
            problems = pej.validate_settings(settings, datalab_confirmed=confirmed)
            if problems:
                messagebox.showerror("Aviso", f"{name}:\n" + "\n".join(problems))
                return None
            if settings.mode == pej.MODE_TRANSLATE:
                remote = True  # todo provedor da lista recebe os trechos (ate o Google Tradutor)
                if not messagebox.askyesno(
                    "Confirmar traducao",
                    pej.translate_confirmation_text(
                        self.lang_var.get().strip(),
                        engine,
                        self.model_var.get().strip(),
                        remote,
                    ),
                ):
                    return None
            parsers.add(settings.parser)
        self._datalab_ok = confirmed_datalab
        return parsers

    def _run_antigravity_book(self, book_path, lang, run_config=None):
        prompt = f"Por favor, use a skill bbm-plan para traduzir o livro '{book_path}' para o idioma '{lang}'."
        self.log("Iniciando sessao do Antigravity CLI com a skill bbm-plan...\n")
        self.log(
            "[INFO] Pausar nao esta disponivel para o motor Antigravity (sessao interativa do agente).\n"
        )
        self.last_error_note = None
        try:
            cmd = ["agy"]
            if run_config is not None:
                model = run_config.model
                effort = run_config.effort
            else:
                model = self.model_var.get().strip()
                effort = self.effort_var.get().strip()
            if model:
                cmd.extend(["--model", model])
            if effort and effort != "(Padrão)":
                cmd.extend(["--effort", effort])
            cmd.extend(["--prompt-interactive", prompt])
            proc = subprocess.Popen(cmd, cwd=BASE_DIR)
            self.running_proc = proc
            proc.wait()
            self.running_proc = None
            if proc.returncode != 0 and not getattr(self, "stop_requested", False):
                self.last_error_note = (
                    f"Antigravity falhou (c\u00f3digo {proc.returncode})"
                )
            return proc.returncode == 0
        except Exception as e:
            self.last_error_note = _format_error_note(
                f"Falha ao abrir Antigravity CLI: {e}"
            )
            self.log(f"\n[ERRO] Falha ao abrir Antigravity CLI: {e}\n")
            self.running_proc = None
            return False

    def _run_cli_book(
        self, book_path, engine, lang, api_key, index_or_path, run_config=None
    ):
        chk_file = checkpoint_path_for(book_path)
        has_checkpoint = os.path.exists(chk_file)
        if run_config is not None:
            resume_wanted = run_config.resume_wanted
            single_mode = run_config.single_mode
            model = run_config.model or None
            effort = run_config.effort or None
            glossary_path = run_config.glossary_path or None
            glossary_auto = run_config.glossary_auto
            prompt_arg = run_config.prompt_arg or None
            batch_api = run_config.batch_api
        else:
            resume_wanted = self.resume_var.get()
            single_mode = self.single_var.get()
            model = self.model_var.get().strip() or None
            effort = self.effort_var.get().strip() or None
            glossary_path = (
                self.glossary_path_var.get().strip()
                if hasattr(self, "glossary_path_var")
                else None
            )
            glossary_auto = (
                bool(self.glossary_auto_var.get())
                if hasattr(self, "glossary_auto_var")
                else False
            )
            prompt_arg = (
                self.prompt_var.get().strip() if hasattr(self, "prompt_var") else None
            )
            batch_api = (
                bool(self.batch_api_var.get())
                if hasattr(self, "batch_api_var")
                else False
            )

        if has_checkpoint and resume_wanted:
            self.log(
                "[INFO] Checkpoint encontrado! Continuando tradu\u00e7\u00e3o de onde parou (--resume)...\n"
            )
        elif has_checkpoint and not resume_wanted:
            try:
                shutil.copy2(chk_file, f"{chk_file}.bak")
                self.log(
                    f"[SEGURAN\u00c7A] C\u00f3pia de seguran\u00e7a do checkpoint anterior salva em {os.path.basename(chk_file)}.bak\n"
                )
            except Exception:
                pass

        cmd = build_translate_command(
            VENV_PYTHON,
            book_path,
            engine,
            lang,
            api_key=api_key,
            test_mode=False,
            single_mode=single_mode,
            has_checkpoint=has_checkpoint,
            resume_wanted=resume_wanted,
            model=model,
            effort=effort,
            glossary_path=glossary_path,
            glossary_auto=glossary_auto,
            prompt_arg=prompt_arg,
            batch_api=batch_api,
        )

        self.log(f"Iniciando comando:\n{' '.join(pej.redact_command(cmd))}\n\n")
        return self._run_process(cmd, index_or_path)

    def _run_process(self, cmd, index_or_path, env=None, line_hook=None):
        env = (env if env is not None else os.environ).copy()
        # Evita UnicodeEncodeError (cp1252) no Windows quando a saida e redirecionada
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        # CREATE_NEW_PROCESS_GROUP e necessario para poder enviar
        # CTRL_BREAK_EVENT (pausa graciosa) sem afetar este processo pai.
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(
            subprocess, "CREATE_NO_WINDOW", 0
        )
        captured_saved_book = None
        proc = None
        self.last_error_note = None
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=BASE_DIR,
                env=env,
                creationflags=flags,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                encoding="utf-8",
                errors="replace",
            )
            self.running_proc = proc
            for line in proc.stdout:
                self.log(line)
                percent = parse_progress_percent(line)
                if percent is not None:
                    self._set_item_percent(index_or_path, percent)
                stop = parse_stop_status(line)
                if stop:
                    self.last_stop_status = stop
                if "Bilingual book saved:" in line:
                    try:
                        captured_saved_book = line.split("Bilingual book saved:", 1)[
                            1
                        ].strip()
                    except Exception:
                        pass
                converted = pej.parse_saved_line(line)
                if converted:
                    captured_saved_book = converted
                if line_hook:
                    line_hook(line)
            proc.wait()
            ret = proc.returncode
            if self.pause_requested:
                self.log(
                    "\n[PAUSA] Processo interrompido graciosamente para salvar o checkpoint.\n"
                )
            elif getattr(self, "last_stop_status", None):
                self.log(
                    f"\n[{STOP_NOTES[self.last_stop_status].upper()}] O processo parou antes de terminar o livro.\n"
                )
            elif ret == 0:
                self.log(
                    "\n[SUCESSO] Tradu\u00e7\u00e3o conclu\u00edda com \u00eaxito!\n"
                )
            else:
                if not getattr(self, "stop_requested", False):
                    self.last_error_note = f"Processo falhou (c\u00f3digo {ret})"
                self.log(f"\n[FINALIZADO] Processo terminou com c\u00f3digo: {ret}\n")
            return (
                ret == 0 and not getattr(self, "last_stop_status", None)
            ), captured_saved_book
        except Exception as e:
            self.last_error_note = _format_error_note(f"Erro ao executar: {e}")
            self.log(f"\n[ERRO]: {e}\n")
            return False, None
        finally:
            if proc is not None and getattr(self, "running_proc", None) is proc:
                self.running_proc = None

    def pause_queue(self):
        if not self.queue_running or self.pause_requested:
            return
        self.pause_requested = True
        btn_pause = getattr(self, "btn_pause", None)
        if btn_pause is not None:
            if isinstance(btn_pause, tk.Widget):
                TranslatorApp._set_action_button_state(
                    self,
                    btn_pause,
                    False,
                    active_bg=ACTION_BTN_PAUSE_BG,
                    active_fg=ACTION_BTN_PAUSE_FG,
                )
            else:
                btn_pause.configure(state=tk.DISABLED)
        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None:
            progress_lbl.configure(text="Pausando fila...")
        TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
        self.log(
            "\n[PAUSA SOLICITADA] Aguardando o livro atual salvar o progresso...\n"
        )
        proc = self.running_proc
        if proc and proc.poll() is None:
            try:
                if hasattr(signal, "CTRL_BREAK_EVENT"):
                    proc.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    proc.terminate()
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass

    def stop_translation(self):
        if not getattr(self, "queue_running", False) or getattr(
            self, "stop_requested", False
        ):
            return
        if not messagebox.askyesno(
            "Cancelar fila",
            "Cancelar a fila interrompe o livro atual sem salvar checkpoint.\n\n"
            "Se quiser continuar depois do ponto atual, use 'Pausar'.\n\n"
            "Deseja cancelar a fila agora?",
            default=messagebox.NO,
        ):
            return
        if not getattr(self, "queue_running", False) or getattr(
            self, "stop_requested", False
        ):
            return
        self.stop_requested = True
        self.pause_requested = False
        btn_stop = getattr(self, "btn_stop", None)
        if btn_stop is not None:
            if isinstance(btn_stop, tk.Widget):
                TranslatorApp._set_action_button_state(
                    self,
                    btn_stop,
                    False,
                    active_bg=ACTION_BTN_STOP_BG,
                    active_fg=ACTION_BTN_STOP_FG,
                )
            else:
                btn_stop.configure(state=tk.DISABLED)
        btn_pause = getattr(self, "btn_pause", None)
        if btn_pause is not None:
            if isinstance(btn_pause, tk.Widget):
                TranslatorApp._set_action_button_state(
                    self,
                    btn_pause,
                    False,
                    active_bg=ACTION_BTN_PAUSE_BG,
                    active_fg=ACTION_BTN_PAUSE_FG,
                )
            else:
                btn_pause.configure(state=tk.DISABLED)
        if getattr(self, "progress_lbl", None) is not None:
            self.progress_lbl.configure(text="Cancelando fila...")
        TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
        proc = getattr(self, "running_proc", None)
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        self.log(
            "\n[CANCELADO] Fila interrompida pelo usu\u00e1rio; livros restantes n\u00e3o ser\u00e3o traduzidos.\n"
        )


def main():
    try:
        app = TranslatorApp()
        app.mainloop()
    except Exception:
        # pythonw nao mostra erros: grava em arquivo e avisa o usuario
        err = traceback.format_exc()
        try:
            with open(ERROR_LOG, "w", encoding="utf-8") as f:
                f.write(err)
        except Exception:
            pass
        try:
            messagebox.showerror(
                "Erro ao abrir o tradutor", f"{err}\n\nDetalhes salvos em {ERROR_LOG}"
            )
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
