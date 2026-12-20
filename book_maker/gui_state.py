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
import string
from urllib.parse import urlparse

from book_maker import pdf_epub_job as pej
from book_maker.atomic import atomic_write_bytes
from book_maker.cli_metadata import (
    DEFAULT_MODELS,
    FORMAT_ENV_KEYS,
    MODEL_EXAMPLES,
    REASONING_EFFORT_CHOICES,
)
from book_maker.glossary import Glossary
from book_maker.prompt_file import parse_prompt_markdown
from book_maker.run_status import (
    STATUS_LABELS as _RUN_STATUS_LABELS,
    STATUS_PREFIX as _RUN_STATUS_PREFIX,
    parse_status_line as _parse_status_line,
)

try:
    from book_maker.cli import parse_prompt_arg as _CLI_PARSE_PROMPT_ARG
except Exception:
    _CLI_PARSE_PROMPT_ARG = None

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

PROMPT_DEFAULT_LABEL = "(Padrão)"
PROMPT_PRESETS = (
    PROMPT_DEFAULT_LABEL,
    "prompt_template.json",
    "prompt_md.prompt.md",
    "prompt_template_sample.txt",
)
PROVIDER_DEFAULT_LABEL = "(Padrão)"
CURATED_PROVIDER_PRESETS = (
    "ollama",
    "openrouter",
    "groq",
    "xai",
    "qwen",
    "siliconflow",
    "orcarouter",
    "litellm",
    "openai",
    "anthropic",
    "gemini",
)
TRANSLATION_STYLE_DEFAULT_LABEL = "(Padrão)"
TRANSLATION_COLOR_PRESETS = (
    ("Padrão", ""),
    ("Azul Leitura", "#1e6091"),
    ("Cinza Suave", "#5c6773"),
    ("Verde Floresta", "#2d6a4f"),
    ("Bordô Clássico", "#7f1d1d"),
    ("Roxo Discreto", "#5b21b6"),
    ("Âmbar Escuro", "#92400e"),
)
TRANSLATION_STYLE_PRESETS = (
    TRANSLATION_STYLE_DEFAULT_LABEL,
    "color: #5c6773; font-style: italic;",
    "color: #1e6091; border-left: 3px solid #1e6091; padding-left: 8px;",
    "color: #374151; background-color: #f3f4f6; padding: 4px 8px;",
    "font-size: 0.92em; font-style: italic; color: #4b5563;",
)
_LOCAL_API_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0"})
_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
SAMPLE_PARAGRAPHS_MIN = 1
SAMPLE_PARAGRAPHS_MAX = 50
SAMPLE_PARAGRAPHS_DEFAULT = 10

CONTEXT_MODE_OFF = ""
CONTEXT_MODE_WINDOW = "window"
CONTEXT_MODE_SESSION = "session"

CONTEXT_MODE_LABELS = {
    CONTEXT_MODE_OFF: "Desativado",
    CONTEXT_MODE_WINDOW: "Janela anterior",
    CONTEXT_MODE_SESSION: "Sess\u00e3o",
}
CONTEXT_MODE_VALUES = {
    "": CONTEXT_MODE_OFF,
    "off": CONTEXT_MODE_OFF,
    "none": CONTEXT_MODE_OFF,
    "desativado": CONTEXT_MODE_OFF,
    "window": CONTEXT_MODE_WINDOW,
    "janela anterior": CONTEXT_MODE_WINDOW,
    "session": CONTEXT_MODE_SESSION,
    "sess\u00e3o": CONTEXT_MODE_SESSION,
    "sessao": CONTEXT_MODE_SESSION,
}
VALID_CONTEXT_MODES = (
    CONTEXT_MODE_OFF,
    CONTEXT_MODE_WINDOW,
    CONTEXT_MODE_SESSION,
)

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
    "api_base": "",
    "provider": "",
    "translation_color": "",
    "translation_style": "",
    "context_mode": CONTEXT_MODE_OFF,
}

# Status possiveis de um item da fila
STATUS_PENDENTE = "pendente"
STATUS_TRADUZINDO = "traduzindo"
STATUS_PAUSADO = "pausado"
STATUS_CONCLUIDO = "concluido"
STATUS_ERRO = "erro"
STATUS_CANCELADO = "cancelado"

MUTED_TEXT_COLOR = "#555555"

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
ACTION_BTN_PLAN_BG = "#ffffff"
ACTION_BTN_PLAN_FG = "#37474f"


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
    only_filelist: str = ""
    exclude_filelist: str = ""
    exclude_translate_tags: str = ""
    context_mode: str = ""
    accumulated_num: int | None = None
    max_batch_units: int | None = None
    api_base: str = ""
    provider: str = ""
    translation_color: str = ""
    translation_style: str = ""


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
        api_base = data.get("api_base")
        if isinstance(api_base, str):
            prefs["api_base"] = api_base.strip()
        provider = data.get("provider")
        if isinstance(provider, str):
            cleaned_provider = provider.strip()
            prefs["provider"] = (
                "" if cleaned_provider == PROVIDER_DEFAULT_LABEL else cleaned_provider
            )
        translation_color = data.get("translation_color")
        if isinstance(translation_color, str):
            prefs["translation_color"] = translation_color.strip()
        translation_style = data.get("translation_style")
        if isinstance(translation_style, str):
            cleaned_style = translation_style.strip()
            prefs["translation_style"] = (
                ""
                if cleaned_style == TRANSLATION_STYLE_DEFAULT_LABEL
                else cleaned_style
            )
        if "context_mode" in data:
            prefs["context_mode"] = normalize_context_mode(data.get("context_mode"))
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
        glossary_path = prefs.get("glossary_path", DEFAULT_GUI_PREFS["glossary_path"])
        glossary_path = glossary_path.strip() if isinstance(glossary_path, str) else ""
        prompt_arg = prefs.get("prompt_arg", DEFAULT_GUI_PREFS["prompt_arg"])
        prompt_arg = prompt_arg.strip() if isinstance(prompt_arg, str) else ""
        if prompt_arg == PROMPT_DEFAULT_LABEL:
            prompt_arg = ""
        api_base = prefs.get("api_base", DEFAULT_GUI_PREFS["api_base"])
        api_base = api_base.strip() if isinstance(api_base, str) else ""
        provider = prefs.get("provider", DEFAULT_GUI_PREFS["provider"])
        provider = provider.strip() if isinstance(provider, str) else ""
        if provider == PROVIDER_DEFAULT_LABEL:
            provider = ""
        translation_color = prefs.get(
            "translation_color", DEFAULT_GUI_PREFS["translation_color"]
        )
        translation_color = (
            translation_color.strip() if isinstance(translation_color, str) else ""
        )
        translation_style = prefs.get(
            "translation_style", DEFAULT_GUI_PREFS["translation_style"]
        )
        translation_style = (
            translation_style.strip() if isinstance(translation_style, str) else ""
        )
        if translation_style == TRANSLATION_STYLE_DEFAULT_LABEL:
            translation_style = ""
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
            "api_base": api_base,
            "provider": provider,
            "translation_color": translation_color,
            "translation_style": translation_style,
            "context_mode": normalize_context_mode(
                prefs.get("context_mode", DEFAULT_GUI_PREFS["context_mode"])
            ),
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


def clamp_test_num(value, default=SAMPLE_PARAGRAPHS_DEFAULT):
    """Normaliza a quantidade de paragrafos da amostra para [1, 50]."""
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return max(SAMPLE_PARAGRAPHS_MIN, min(SAMPLE_PARAGRAPHS_MAX, parsed))


def normalize_context_mode(value):
    """Normaliza rotulo da GUI ou valor de CLI para '', 'window' ou 'session'."""
    cleaned = str(value or "").strip().lower()
    return CONTEXT_MODE_VALUES.get(cleaned, CONTEXT_MODE_OFF)


def context_mode_label(value):
    """Retorna o rotulo em portugues correspondente ao modo de contexto."""
    return CONTEXT_MODE_LABELS[normalize_context_mode(value)]


def available_context_modes(engine):
    """Modos canonicos de contexto suportados pelo motor informado."""
    caps = engine_capabilities(engine)
    if not caps["context"]:
        return (CONTEXT_MODE_OFF,)
    if caps["context_session"]:
        return (CONTEXT_MODE_OFF, CONTEXT_MODE_WINDOW, CONTEXT_MODE_SESSION)
    return (CONTEXT_MODE_OFF, CONTEXT_MODE_WINDOW)


def resolve_context_mode_for_engine(engine, context_mode):
    """Resolve o valor de --use_context compativel com o motor ativo."""
    normalized = normalize_context_mode(context_mode)
    if not normalized:
        return CONTEXT_MODE_OFF
    if normalized in available_context_modes(engine):
        return normalized
    return CONTEXT_MODE_OFF


def engine_capabilities(engine):
    """Capacidades de qualidade e lote suportadas por cada motor da GUI.

    Alinhado com book_maker/cli.py:
    - glossary / glossary_auto: rotas OpenAI e Codex (SUPPORTS_GLOSSARY)
    - prompt: rotas LLM via make_book.py (Codex, OpenAI, Gemini, Claude)
    - context: rotas LLM via make_book.py (window em todas; session exceto Gemini)
    - context_session: rotas com SUPPORTS_SESSION_CONTEXT (Codex, OpenAI, Claude)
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
    is_llm = is_codex or is_openai or is_gemini or is_claude
    return {
        "glossary": is_codex or is_openai,
        "glossary_auto": is_codex or is_openai,
        "prompt": is_llm,
        "context": is_llm,
        "context_session": is_codex or is_openai or is_claude,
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


def available_provider_presets(base_dir=BASE_DIR):
    """Retorna perfis de provedor disponiveis (padrao + configurados + curados)."""
    discovered = []
    candidate_paths = (
        os.path.join(base_dir, "bbm_providers.example.json"),
        os.path.join(os.path.expanduser("~"), ".bbm", "providers.json"),
        os.path.join(base_dir, "bbm_providers.json"),
    )
    for path in candidate_paths:
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except Exception:
            continue
        providers = data.get("providers") if isinstance(data, dict) else None
        if not isinstance(providers, dict):
            continue
        for name, entry in providers.items():
            if not isinstance(name, str) or not name.strip():
                continue
            if isinstance(entry, dict) and entry.get("api_style") == "jev":
                continue
            if "FILL-ME" in json.dumps(entry):
                continue
            discovered.append(name.strip())

    ordered = [PROVIDER_DEFAULT_LABEL]
    seen = {PROVIDER_DEFAULT_LABEL}
    for name in (*CURATED_PROVIDER_PRESETS, *discovered):
        if name and name not in seen:
            seen.add(name)
            ordered.append(name)
    return tuple(ordered)


def is_local_api_base(url):
    """Retorna True se a URL aponta para um host local (ex.: Ollama)."""
    cleaned = str(url or "").strip()
    if not cleaned:
        return False
    try:
        host = (urlparse(cleaned).hostname or "").lower()
    except ValueError:
        return False
    return host in _LOCAL_API_HOSTS


def validate_api_base_url(url):
    """Valida URL base personalizada (esquema http/https e host valido).

    Retorna (url_normalizada|None, mensagem_erro_pt_br|None).
    """
    cleaned = str(url or "").strip()
    if not cleaned:
        return "", None
    if any(ch.isspace() for ch in cleaned):
        return (
            None,
            "URL base da API inv\u00e1lida: n\u00e3o use espa\u00e7os na URL "
            "(ex.: http://localhost:11434/v1).",
        )
    try:
        parsed = urlparse(cleaned)
        _ = parsed.port
    except ValueError:
        return (
            None,
            "URL base da API inv\u00e1lida: porta ou formato de URL malformado "
            "(ex.: http://localhost:11434/v1).",
        )
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        return (
            None,
            "URL base da API inv\u00e1lida: use o esquema http:// ou https:// "
            "(ex.: http://localhost:11434/v1 ou https://openrouter.ai/api/v1).",
        )
    if not parsed.netloc or not parsed.hostname:
        return (
            None,
            "URL base da API inv\u00e1lida: informe um host v\u00e1lido ap\u00f3s "
            f"{scheme}:// (ex.: http://localhost:11434/v1).",
        )
    return cleaned, None


def validate_translation_color(color):
    """Valida cor hexadecimal (#RGB ou #RRGGBB) para --translation_color.

    Retorna (cor_normalizada|None, mensagem_erro_pt_br|None).
    """
    cleaned = str(color or "").strip()
    if not cleaned:
        return "", None
    if not _HEX_COLOR_RE.match(cleaned):
        return (
            None,
            "Cor de tradu\u00e7\u00e3o inv\u00e1lida: use formato hexadecimal "
            "#RGB ou #RRGGBB (ex.: #1e6091 ou #555).",
        )
    return cleaned, None


def validate_translation_style(style):
    """Valida declaracao CSS inline para --translation_style.

    Retorna (estilo_normalizado|None, mensagem_erro_pt_br|None).
    """
    cleaned = str(style or "").strip()
    if not cleaned or cleaned == TRANSLATION_STYLE_DEFAULT_LABEL:
        return "", None
    if any(ch in cleaned for ch in ("\r", "\n", "<", ">", '"')):
        return (
            None,
            "Estilo CSS inv\u00e1lido: use uma linha sem aspas duplas ou "
            'caracteres "<" / ">" (ex.: color: #5c6773; font-style: italic;).',
        )
    return cleaned, None


def validate_advanced_inputs(api_base="", translation_color="", translation_style=""):
    """Valida URL base, cor hexadecimal e estilo CSS antes da execucao.

    Retorna lista de mensagens de erro em portugues (vazia se tudo valido).
    """
    errors = []
    _, url_err = validate_api_base_url(api_base)
    if url_err:
        errors.append(url_err)
    _, color_err = validate_translation_color(translation_color)
    if color_err:
        errors.append(color_err)
    _, style_err = validate_translation_style(translation_style)
    if style_err:
        errors.append(style_err)
    return errors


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


def is_epub_path(path):
    """Retorna True se o caminho aponta para um arquivo EPUB."""
    return bool(path and str(path).strip().lower().endswith(".epub"))


@dataclass(frozen=True)
class EpubChapterInfo:
    """Metadados basicos de um documento XHTML/HTML dentro de um EPUB."""

    file_name: str
    title: str = ""
    char_count: int = 0
    in_spine: bool = True


def _collect_toc_titles(toc_entries, mapping):
    """Extrai mapa href (sem #fragmento) -> titulo a partir do TOC do ebooklib."""
    for entry in toc_entries or ():
        if isinstance(entry, tuple) and len(entry) == 2:
            section, children = entry
            href = getattr(section, "href", "") or ""
            title = str(getattr(section, "title", "") or "").strip()
            if href and title:
                base_href = href.split("#", 1)[0].lstrip("./")
                mapping.setdefault(base_href, title)
                mapping.setdefault(os.path.basename(base_href), title)
            _collect_toc_titles(children, mapping)
        else:
            href = getattr(entry, "href", "") or ""
            title = str(getattr(entry, "title", "") or "").strip()
            if href and title:
                base_href = href.split("#", 1)[0].lstrip("./")
                mapping.setdefault(base_href, title)
                mapping.setdefault(os.path.basename(base_href), title)


def _extract_html_title_and_chars(raw_bytes):
    """Extrai titulo visivel (heading ou <title>) e contagem aproximada de texto."""
    if not raw_bytes:
        return "", 0
    try:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(raw_bytes, "html.parser")
        for tag_name in ("h1", "h2", "h3", "title"):
            tag = soup.find(tag_name)
            if tag is not None:
                text = " ".join(tag.get_text(" ", strip=True).split())
                if text:
                    body = soup.body or soup
                    chars = len(" ".join(body.get_text(" ", strip=True).split()))
                    return text[:80], chars
        body = soup.body or soup
        chars = len(" ".join(body.get_text(" ", strip=True).split()))
        return "", chars
    except Exception:
        return "", 0


def inspect_epub_chapters(epub_path):
    """Le a lista de documentos traduziveis de um EPUB em ordem do spine.

    Retorna lista de ``EpubChapterInfo`` com ``file_name`` exatamente como
    esperado por ``--only_filelist`` e ``--exclude_filelist``.
    """
    path = str(epub_path or "").strip()
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"Arquivo EPUB n\u00e3o encontrado: {path}")

    import ebooklib
    from ebooklib import epub

    try:
        book = epub.read_epub(path, options={"ignore_ncx": False})
    except TypeError:
        book = epub.read_epub(path)

    toc_titles = {}
    _collect_toc_titles(getattr(book, "toc", ()), toc_titles)

    doc_items = list(book.get_items_of_type(ebooklib.ITEM_DOCUMENT))
    by_id = {}
    for item in doc_items:
        item_id = item.get_id() if hasattr(item, "get_id") else getattr(item, "id", "")
        if item_id:
            by_id[item_id] = item

    ordered = []
    seen_files = set()
    for spine_entry in getattr(book, "spine", ()) or ():
        spine_id = spine_entry[0] if isinstance(spine_entry, tuple) else spine_entry
        item = by_id.get(spine_id)
        if item is not None and item.file_name not in seen_files:
            seen_files.add(item.file_name)
            ordered.append((item, True))

    for item in doc_items:
        if item.file_name not in seen_files:
            seen_files.add(item.file_name)
            ordered.append((item, False))

    chapters = []
    for item, in_spine in ordered:
        fname = item.file_name
        norm_fname = fname.lstrip("./")
        raw = item.get_content() if hasattr(item, "get_content") else b""
        html_title, char_count = _extract_html_title_and_chars(raw)
        toc_title = toc_titles.get(norm_fname) or toc_titles.get(
            os.path.basename(norm_fname)
        )
        title = toc_title or html_title or os.path.basename(fname)
        chapters.append(
            EpubChapterInfo(
                file_name=fname,
                title=title,
                char_count=char_count,
                in_spine=in_spine,
            )
        )
    return chapters


def resolve_selected_chapters(all_file_names, only_filelist="", exclude_filelist=""):
    """Retorna a lista de arquivos marcados dado only_filelist / exclude_filelist."""
    ordered = [str(f).strip() for f in (all_file_names or ()) if str(f).strip()]
    only_set = {
        part.strip() for part in str(only_filelist or "").split(",") if part.strip()
    }
    exclude_set = {
        part.strip() for part in str(exclude_filelist or "").split(",") if part.strip()
    }
    if only_set:
        return [f for f in ordered if f in only_set]
    if exclude_set:
        return [f for f in ordered if f not in exclude_set]
    return list(ordered)


def compute_chapter_filter_args(all_file_names, selected_file_names):
    """Converte selecao de capitulos em (only_filelist, exclude_filelist).

    Nunca preenche ambos ao mesmo tempo para evitar o aviso B10 do CLI.
    Escolhe a representacao mais curta (exclude quando a maioria esta marcada;
    only quando metade ou menos esta marcada; ambos vazios quando todos estao
    marcados).
    """
    ordered = [str(f).strip() for f in (all_file_names or ()) if str(f).strip()]
    selected_set = {
        str(f).strip() for f in (selected_file_names or ()) if str(f).strip()
    }
    selected = [f for f in ordered if f in selected_set]
    excluded = [f for f in ordered if f not in selected_set]
    if not ordered or not excluded:
        return "", ""
    if not selected:
        return "", ",".join(excluded)
    if len(excluded) < len(selected):
        return "", ",".join(excluded)
    return ",".join(selected), ""


def format_chapter_filter_badge(selected_count, total_count):
    """Formata o badge curto de selecao de capitulos para a GUI."""
    if not total_count or selected_count >= total_count:
        return "Todos os cap\u00edtulos"
    return f"{selected_count}/{total_count} cap\u00edtulos"


def resolve_plan_preview_target(book_queue, selection=()):
    """Resolve o item EPUB alvo para a previa de plano (--plan-dry-run).

    Usa o item selecionado na fila quando houver selecao valida; caso contrario,
    usa o primeiro item da fila. Retorna ``(item, "")`` quando elegivel ou
    ``(None, motivo)`` para exibir no tooltip/aviso.
    """
    items = list(book_queue or ())
    if not items:
        return None, "Adicione um arquivo EPUB \u00e0 fila para visualizar o plano."
    valid_sel = [
        int(idx)
        for idx in (selection or ())
        if isinstance(idx, int) and 0 <= idx < len(items)
    ]
    target = items[valid_sel[0]] if valid_sel else items[0]
    path = target.get("path", "") if isinstance(target, dict) else ""
    if is_epub_path(path):
        return target, ""
    ext = os.path.splitext(str(path))[1].upper().lstrip(".")
    suffix = f" ({ext})" if ext else ""
    return (
        None,
        f"A pr\u00e9via do plano (--plan-dry-run) aplica-se apenas a arquivos EPUB{suffix}.",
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
