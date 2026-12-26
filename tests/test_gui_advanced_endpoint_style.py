"""Tests for collapsible Advanced Endpoint & Bilingual Style GUI controls."""

import json
import sys
import tkinter as tk
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_gui_queue import gui  # noqa: E402
from book_maker import cli  # noqa: E402
from book_maker import pdf_epub_job as pej  # noqa: E402
from book_maker import provider_loader  # noqa: E402

# ---------------------------------------------------------------------------
# Pure validation tests (non-Tk)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "http://localhost:11434/v1",
        "https://openrouter.ai/api/v1",
        "http://127.0.0.1:4000",
        "https://api.example.com/v1/",
    ],
)
def test_validate_api_base_url_accepts_valid_or_empty(url):
    normalized, err = gui.validate_api_base_url(url)
    assert err is None
    assert normalized == url.strip()


@pytest.mark.parametrize(
    "url",
    [
        "ftp://localhost:11434/v1",
        "localhost:11434/v1",
        "http://",
        "https://",
        "http://localhost:notaport/v1",
        "https://example.com/with spaces",
        "javascript:alert(1)",
    ],
)
def test_validate_api_base_url_rejects_malformed(url):
    normalized, err = gui.validate_api_base_url(url)
    assert normalized is None
    assert err is not None


def test_is_local_api_base():
    assert gui.is_local_api_base("http://localhost:11434/v1") is True
    assert gui.is_local_api_base("http://127.0.0.1:8080/v1") is True
    assert gui.is_local_api_base("http://[::1]:11434/v1") is True
    assert gui.is_local_api_base("https://openrouter.ai/api/v1") is False
    assert gui.is_local_api_base("") is False


@pytest.mark.parametrize(
    "color",
    ["", "   ", "#fff", "#1e6091", "#ABCDEF", "#000000"],
)
def test_validate_translation_color_accepts_valid_hex(color):
    normalized, err = gui.validate_translation_color(color)
    assert err is None
    assert normalized == color.strip()


@pytest.mark.parametrize(
    "color",
    [
        "1e6091",
        "#12",
        "#1234",
        "#12345",
        "#1234567",
        "#gggggg",
        "blue",
        "rgb(1,2,3)",
    ],
)
def test_validate_translation_color_rejects_malformed(color):
    normalized, err = gui.validate_translation_color(color)
    assert normalized is None
    assert err is not None


def test_validate_translation_style_accepts_and_rejects():
    val, err = gui.validate_translation_style("color: #5c6773; font-style: italic;")
    assert err is None
    assert val == "color: #5c6773; font-style: italic;"

    val_default, err_default = gui.validate_translation_style(
        gui.TRANSLATION_STYLE_DEFAULT_LABEL
    )
    assert err_default is None
    assert val_default == ""

    for bad in (
        'color: red;" onclick="x',
        "color: red; <script>",
        "color: red;\nfont-weight: bold;",
    ):
        val_bad, err_bad = gui.validate_translation_style(bad)
        assert val_bad is None
        assert err_bad is not None


# ---------------------------------------------------------------------------
# Persistence round-trip tests
# ---------------------------------------------------------------------------


def test_advanced_prefs_roundtrip(tmp_path):
    prefs_file = tmp_path / ".gui_prefs.json"
    gui.save_prefs(
        {
            "api_base": "  http://localhost:11434/v1  ",
            "provider": "  ollama  ",
            "translation_color": "  #1e6091  ",
            "translation_style": "  color: #5c6773; font-style: italic;  ",
        },
        filepath=str(prefs_file),
    )
    loaded = gui.load_saved_prefs(filepath=str(prefs_file))
    assert loaded["api_base"] == "http://localhost:11434/v1"
    assert loaded["provider"] == "ollama"
    assert loaded["translation_color"] == "#1e6091"
    assert loaded["translation_style"] == "color: #5c6773; font-style: italic;"

    # Default sentinel labels normalize back to empty strings
    gui.save_prefs(
        {
            "provider": gui.PROVIDER_DEFAULT_LABEL,
            "translation_style": gui.TRANSLATION_STYLE_DEFAULT_LABEL,
        },
        filepath=str(prefs_file),
    )
    loaded_default = gui.load_saved_prefs(filepath=str(prefs_file))
    assert loaded_default["provider"] == ""
    assert loaded_default["translation_style"] == ""


# ---------------------------------------------------------------------------
# Command builder tests
# ---------------------------------------------------------------------------


def test_build_translate_command_omits_advanced_flags_when_empty():
    cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-test",
    )
    assert "--api_base" not in cmd
    assert "--provider" not in cmd
    assert "--translation_color" not in cmd
    assert "--translation_style" not in cmd


def test_build_translate_command_forwards_endpoint_and_style_flags():
    cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "OpenAI (API Key)",
        "pt-br",
        model="llama3.2",
        api_base="http://localhost:11434/v1",
        provider="ollama",
        translation_color="#1e6091",
        translation_style="color: #1e6091; font-style: italic;",
    )
    assert cmd[cmd.index("--api_base") + 1] == "http://localhost:11434/v1"
    assert cmd[cmd.index("--provider") + 1] == "ollama"
    assert cmd[cmd.index("--translation_color") + 1] == "#1e6091"
    assert (
        cmd[cmd.index("--translation_style") + 1]
        == "color: #1e6091; font-style: italic;"
    )


def test_build_translate_command_normalizes_default_sentinel_labels():
    cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-test",
        provider=gui.PROVIDER_DEFAULT_LABEL,
        translation_style=gui.TRANSLATION_STYLE_DEFAULT_LABEL,
    )
    assert "--provider" not in cmd
    assert "--translation_style" not in cmd


def test_build_translate_command_rejects_invalid_url_and_color():
    with pytest.raises(ValueError, match="URL base"):
        gui.build_translate_command(
            "py.exe",
            "livro.epub",
            "OpenAI (API Key)",
            "pt-br",
            api_base="ftp://localhost:11434/v1",
        )

    with pytest.raises(ValueError, match="Cor de tradu"):
        gui.build_translate_command(
            "py.exe",
            "livro.epub",
            "OpenAI (API Key)",
            "pt-br",
            translation_color="not-a-hex",
        )

    with pytest.raises(ValueError, match="Estilo CSS"):
        gui.build_translate_command(
            "py.exe",
            "livro.epub",
            "OpenAI (API Key)",
            "pt-br",
            translation_style='color: red;" onclick="bad',
        )


def test_build_pdf_epub_translate_command_forwards_endpoint_and_style():
    settings = pej.PdfEpubSettings(mode=pej.MODE_TRANSLATE)
    cmd = gui.build_pdf_epub_translate_command(
        "py.exe",
        "livro.pdf",
        "OpenAI (API Key)",
        "pt-br",
        settings,
        api_base="http://localhost:11434/v1",
        provider="ollama",
        translation_color="#2d6a4f",
        translation_style="color: #2d6a4f; font-style: italic;",
    )
    assert cmd[cmd.index("--api_base") + 1] == "http://localhost:11434/v1"
    assert cmd[cmd.index("--provider") + 1] == "ollama"
    assert cmd[cmd.index("--translation_color") + 1] == "#2d6a4f"
    assert (
        cmd[cmd.index("--translation_style") + 1]
        == "color: #2d6a4f; font-style: italic;"
    )
    assert "--api_format" not in cmd


_SHIPPED_EXAMPLE_CONFIG = (
    Path(__file__).resolve().parent.parent / "bbm_providers.example.json"
)


def test_provider_with_default_codex_resolves_to_ollama_endpoint(monkeypatch, tmp_path):
    monkeypatch.setattr(
        provider_loader, "GLOBAL_CONFIG_PATH", tmp_path / "no-global.json"
    )
    monkeypatch.setattr(provider_loader, "EXAMPLE_CONFIG_PATH", _SHIPPED_EXAMPLE_CONFIG)
    monkeypatch.chdir(tmp_path)

    cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "Codex CLI (ChatGPT Plus)",
        "pt-br",
        model="gpt-6.2-sol",
        provider="ollama",
    )
    assert "--api_format" not in cmd
    assert "--model" not in cmd
    assert cmd[cmd.index("--provider") + 1] == "ollama"

    options = cli.parse_args(cmd[2:])
    model_names, api_format, provider_env_keys = cli.resolve_endpoint(options)
    assert api_format == "openai"
    assert options.api_base == "http://localhost:11434/v1"
    assert model_names == ["llama3.2"]
    assert provider_env_keys == ()


def test_provider_with_openai_engine_resolves_to_gemini_endpoint(monkeypatch, tmp_path):
    monkeypatch.setattr(
        provider_loader, "GLOBAL_CONFIG_PATH", tmp_path / "no-global.json"
    )
    monkeypatch.setattr(provider_loader, "EXAMPLE_CONFIG_PATH", _SHIPPED_EXAMPLE_CONFIG)
    monkeypatch.chdir(tmp_path)

    default_openai_model = gui.ENGINE_MODELS["OpenAI (API Key)"][0]
    cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "OpenAI (API Key)",
        "pt-br",
        model=default_openai_model,
        provider="gemini",
    )
    assert "--api_format" not in cmd
    assert "--model" not in cmd
    assert cmd[cmd.index("--provider") + 1] == "gemini"

    options = cli.parse_args(cmd[2:])
    model_names, api_format, provider_env_keys = cli.resolve_endpoint(options)
    assert api_format == "gemini"
    assert model_names == ["gemini-flash-latest"]
    assert provider_env_keys == ("BBM_GOOGLE_GEMINI_KEY",)


def test_provider_preserves_custom_model_api_base_and_explicit_key(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(
        provider_loader, "GLOBAL_CONFIG_PATH", tmp_path / "no-global.json"
    )
    monkeypatch.setattr(provider_loader, "EXAMPLE_CONFIG_PATH", _SHIPPED_EXAMPLE_CONFIG)
    monkeypatch.chdir(tmp_path)

    cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "Codex CLI (ChatGPT Plus)",
        "pt-br",
        api_key="sk-custom-key",
        model="qwen2.5:14b",
        api_base="http://127.0.0.1:11435/v1",
        provider="ollama",
    )
    assert "--api_format" not in cmd
    assert cmd[cmd.index("--key") + 1] == "sk-custom-key"
    assert cmd[cmd.index("--model") + 1] == "qwen2.5:14b"
    assert cmd[cmd.index("--api_base") + 1] == "http://127.0.0.1:11435/v1"
    assert cmd[cmd.index("--provider") + 1] == "ollama"

    options = cli.parse_args(cmd[2:])
    model_names, api_format, provider_env_keys = cli.resolve_endpoint(options)
    assert api_format == "openai"
    assert options.api_base == "http://127.0.0.1:11435/v1"
    assert model_names == ["qwen2.5:14b"]
    assert provider_env_keys == ()


def test_litellm_absent_from_curated_presets_unless_configured(monkeypatch, tmp_path):
    assert "litellm" not in gui.CURATED_PROVIDER_PRESETS

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))

    # Copy shipped example (where litellm has FILL-ME-model-id) into tmp_path
    example_src = Path(gui.BASE_DIR) / "bbm_providers.example.json"
    (tmp_path / "bbm_providers.example.json").write_text(
        example_src.read_text(encoding="utf-8"), encoding="utf-8"
    )

    presets_unconfigured = gui.available_provider_presets(base_dir=str(tmp_path))
    assert "litellm" not in presets_unconfigured

    # Once configured with a real model in bbm_providers.json, litellm appears
    (tmp_path / "bbm_providers.json").write_text(
        json.dumps(
            {
                "providers": {
                    "litellm": {
                        "api_style": "litellm",
                        "base_url": "http://localhost:4000",
                        "default_models": ["gpt-4o-mini"],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    presets_configured = gui.available_provider_presets(base_dir=str(tmp_path))
    assert "litellm" in presets_configured


# ---------------------------------------------------------------------------
# Tk UI tests (skipped if no display)
# ---------------------------------------------------------------------------


@pytest.fixture
def gui_app(monkeypatch, tmp_path):
    monkeypatch.setattr(gui, "load_saved_queue", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_completed", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_key", lambda *a, **kw: "")
    monkeypatch.setattr(gui, "load_saved_dir", lambda *a, **kw: str(tmp_path))
    monkeypatch.setattr(gui, "save_queue_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "save_completed_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "PREFS_FILE", str(tmp_path / ".gui_prefs.json"))
    monkeypatch.setattr(gui, "KEYS_FILE", str(tmp_path / ".gui_keys.json"))
    monkeypatch.setattr(gui, "CONFIG_FILE", str(tmp_path / ".gui_config.txt"))
    try:
        app = gui.TranslatorApp()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    try:
        app.geometry("700x580")
        app.update()
        yield app
    finally:
        if app.winfo_exists():
            app.destroy()


def test_advanced_panel_starts_collapsed_and_toggles_cleanly(gui_app):
    assert gui_app._advanced_expanded is False
    assert gui_app.advanced_body_frame.winfo_ismapped() == 0

    gui_app.toggle_advanced_panel()
    gui_app.update()
    assert gui_app._advanced_expanded is True
    assert gui_app.advanced_body_frame.winfo_ismapped() == 1

    opts_right = gui_app.opts_frame.winfo_rootx() + gui_app.opts_frame.winfo_width()
    for widget in (
        gui_app.api_base_entry,
        gui_app.provider_combo,
        gui_app.translation_color_entry,
        gui_app.btn_translation_color_clear,
        gui_app.translation_style_combo,
        *gui_app._color_swatch_buttons,
    ):
        assert widget.winfo_width() > 0
        assert widget.winfo_rootx() + widget.winfo_width() <= opts_right + 2

    gui_app.toggle_advanced_panel()
    gui_app.update()
    assert gui_app._advanced_expanded is False
    assert gui_app.advanced_body_frame.winfo_ismapped() == 0


def test_color_swatch_and_prefs_persist_across_restart(monkeypatch, tmp_path):
    prefs_file = tmp_path / ".gui_prefs.json"
    monkeypatch.setattr(gui, "load_saved_queue", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_completed", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_key", lambda *a, **kw: "")
    monkeypatch.setattr(gui, "load_saved_dir", lambda *a, **kw: str(tmp_path))
    monkeypatch.setattr(gui, "save_queue_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "save_completed_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "PREFS_FILE", str(prefs_file))
    monkeypatch.setattr(gui, "KEYS_FILE", str(tmp_path / ".gui_keys.json"))
    monkeypatch.setattr(gui, "CONFIG_FILE", str(tmp_path / ".gui_config.txt"))

    try:
        app1 = gui.TranslatorApp()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    try:
        app1.api_base_var.set("http://localhost:11434/v1")
        app1.provider_var.set("ollama")
        app1._select_translation_color_preset("#1e6091")
        app1.translation_style_var.set("color: #1e6091; font-style: italic;")
        app1.update()
        cfg = app1._build_run_config()
        assert cfg.api_base == "http://localhost:11434/v1"
        assert cfg.provider == "ollama"
        assert cfg.translation_color == "#1e6091"
        assert cfg.translation_style == "color: #1e6091; font-style: italic;"
    finally:
        app1.destroy()

    app2 = gui.TranslatorApp()
    try:
        assert app2.api_base_var.get() == "http://localhost:11434/v1"
        assert app2.provider_var.get() == "ollama"
        assert app2.translation_color_var.get() == "#1e6091"
        assert app2.translation_style_var.get() == "color: #1e6091; font-style: italic;"
        assert "Endpoint" in app2.advanced_summary_lbl.cget("text")
    finally:
        app2.destroy()


def test_invalid_url_and_color_show_inline_warning_and_block_start_queue(
    gui_app, tmp_path, monkeypatch
):
    book = tmp_path / "book.epub"
    book.write_bytes(b"epub")
    gui_app.book_queue = [
        {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.key_var.set("sk-test")

    errors = []
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda title, msg: errors.append((title, msg))
    )
    launched = []
    monkeypatch.setattr(
        gui.TranslatorApp,
        "_begin_queue_execution",
        lambda self, *a, **kw: launched.append(True),
    )

    # Invalid URL
    gui_app.api_base_var.set("ftp://bad-host")
    gui_app.update()
    assert str(gui_app.api_base_status_lbl.cget("foreground")) == "#c62828"
    assert "inválida" in gui_app.api_base_status_lbl.cget("text").lower()

    gui_app.start_queue()
    gui_app.update()
    assert len(errors) == 1
    assert not launched
    # Panel auto-expands so the user sees the inline warning
    assert gui_app._advanced_expanded is True

    # Fix URL, set malformed hex color
    gui_app.api_base_var.set("http://localhost:11434/v1")
    gui_app.translation_color_var.set("not-hex")
    gui_app.update()
    assert str(gui_app.translation_color_status_lbl.cget("foreground")) == "#c62828"

    gui_app.start_queue()
    gui_app.update()
    assert len(errors) == 2
    assert not launched


def test_local_api_base_allows_openai_engine_without_api_key(
    gui_app, tmp_path, monkeypatch
):
    book = tmp_path / "book.epub"
    book.write_bytes(b"epub")
    gui_app.book_queue = [
        {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.key_var.set("")
    gui_app.api_base_var.set("http://localhost:11434/v1")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("BBM_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("BBM_API_KEY", raising=False)

    errors = []
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda title, msg: errors.append((title, msg))
    )
    launched = []
    monkeypatch.setattr(
        gui.TranslatorApp,
        "_begin_queue_execution",
        lambda self, *a, **kw: launched.append(True),
    )

    gui_app.start_queue()
    assert not errors
    assert launched == [True]


# ---------------------------------------------------------------------------
# Source language, parallel workers, and temperature tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("", "auto"),
        ("   ", "auto"),
        ("auto", "auto"),
        ("AUTO", "auto"),
        (" de ", "de"),
        ("en", "en"),
        ("zh-hans", "zh-hans"),
    ],
)
def test_normalize_source_lang(raw, expected):
    assert gui.normalize_source_lang(raw) == expected


@pytest.mark.parametrize("val,expected", [(1, 1), ("4", 4), ("8", 8), (None, 4)])
def test_validate_parallel_workers_accepts_valid(val, expected):
    parsed, err = gui.validate_parallel_workers(val)
    assert err is None
    assert parsed == expected


@pytest.mark.parametrize("val", ["", "0", "-1", "9", "abc", "2.5", True])
def test_validate_parallel_workers_rejects_invalid(val):
    parsed, err = gui.validate_parallel_workers(val)
    assert parsed is None
    assert err is not None


@pytest.mark.parametrize(
    "val,expected",
    [("", ""), ("   ", ""), (None, ""), ("0", "0"), ("0.7", "0.7"), ("2.0", "2")],
)
def test_validate_temperature_accepts_valid(val, expected):
    parsed, err = gui.validate_temperature(val)
    assert err is None
    assert parsed == expected


@pytest.mark.parametrize("val", ["-0.1", "2.1", "abc", "nan", "inf", True])
def test_validate_temperature_rejects_invalid(val):
    parsed, err = gui.validate_temperature(val)
    assert parsed is None
    assert err is not None


def test_source_lang_workers_temperature_prefs_roundtrip(tmp_path):
    prefs_file = tmp_path / ".gui_prefs.json"
    gui.save_prefs(
        {
            "source_lang": "  de  ",
            "parallel_workers": 2,
            "temperature": "0.35",
        },
        filepath=str(prefs_file),
    )
    loaded = gui.load_saved_prefs(filepath=str(prefs_file))
    assert loaded["source_lang"] == "de"
    assert loaded["parallel_workers"] == 2
    assert loaded["temperature"] == "0.35"

    # Out-of-range / invalid persisted values normalize cleanly
    prefs_file.write_text(
        json.dumps(
            {
                "source_lang": "   ",
                "parallel_workers": 99,
                "temperature": "9.9",
            }
        ),
        encoding="utf-8",
    )
    loaded_fallback = gui.load_saved_prefs(filepath=str(prefs_file))
    assert loaded_fallback["source_lang"] == "auto"
    assert loaded_fallback["parallel_workers"] == 8
    assert loaded_fallback["temperature"] == ""


def test_build_translate_command_emits_source_lang_workers_temperature_with_guards():
    # Defaults preserve existing behavior: no --source_lang, no --temperature, 4 workers
    cmd_default = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-test",
    )
    assert "--source_lang" not in cmd_default
    assert "--temperature" not in cmd_default
    assert cmd_default[cmd_default.index("--parallel-workers") + 1] == "4"

    # Explicit overrides emitted on supported API engine
    cmd_custom = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-test",
        source_lang="de",
        parallel_workers=1,
        temperature="0.3",
    )
    assert cmd_custom[cmd_custom.index("--source_lang") + 1] == "de"
    assert cmd_custom[cmd_custom.index("--parallel-workers") + 1] == "1"
    assert cmd_custom[cmd_custom.index("--temperature") + 1] == "0.3"

    # Codex omits --parallel-workers and --temperature, but still accepts --source_lang
    cmd_codex = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "Codex CLI (ChatGPT Plus)",
        "pt-br",
        source_lang="de",
        parallel_workers=2,
        temperature="0.5",
    )
    assert cmd_codex[cmd_codex.index("--source_lang") + 1] == "de"
    assert "--parallel-workers" not in cmd_codex
    assert "--temperature" not in cmd_codex

    # Batch API and session context suppress --parallel-workers
    cmd_batch = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "Claude (Anthropic API Key)",
        "pt-br",
        api_key="sk-ant",
        batch_api=True,
        parallel_workers=2,
        temperature="0.2",
    )
    assert "--parallel-workers" not in cmd_batch
    assert cmd_batch[cmd_batch.index("--temperature") + 1] == "0.2"

    cmd_session = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-test",
        context_mode="session",
        parallel_workers=2,
    )
    assert "--parallel-workers" not in cmd_session

    # Invalid temperature / workers raise ValueError
    with pytest.raises(ValueError, match="Temperatura"):
        gui.build_translate_command(
            "py.exe",
            "livro.epub",
            "OpenAI (API Key)",
            "pt-br",
            temperature="3.5",
        )
    with pytest.raises(ValueError, match="Workers"):
        gui.build_translate_command(
            "py.exe",
            "livro.epub",
            "OpenAI (API Key)",
            "pt-br",
            parallel_workers=0,
        )


def test_advanced_tuning_controls_layout_capability_gating_and_validation(
    gui_app, tmp_path, monkeypatch
):
    gui_app.toggle_advanced_panel(expand=True)
    gui_app.update()

    # All new controls fit inside opts_frame without horizontal clipping
    opts_right = gui_app.opts_frame.winfo_rootx() + gui_app.opts_frame.winfo_width()
    for widget in (
        gui_app.source_lang_combo,
        gui_app.parallel_workers_spin,
        gui_app.temperature_entry,
    ):
        assert widget.winfo_width() > 0
        assert widget.winfo_rootx() + widget.winfo_width() <= opts_right + 2

    # Codex disables parallel_workers and temperature with inline hints
    gui_app.engine_var.set("Codex CLI (ChatGPT Plus)")
    gui_app.on_engine_change()
    gui_app.update()
    assert str(gui_app.parallel_workers_spin.cget("state")) == tk.DISABLED
    assert str(gui_app.temperature_entry.cget("state")) == tk.DISABLED
    assert "Codex" in gui_app.parallel_workers_status_lbl.cget("text")
    assert "Codex" in gui_app.temperature_status_lbl.cget("text")

    # OpenAI enables both; setting overrides updates advanced_summary_lbl
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.source_lang_var.set("de")
    gui_app.parallel_workers_var.set("2")
    gui_app.temperature_var.set("0.4")
    gui_app.update()
    assert str(gui_app.parallel_workers_spin.cget("state")) == tk.NORMAL
    assert str(gui_app.temperature_entry.cget("state")) == tk.NORMAL
    summary_text = gui_app.advanced_summary_lbl.cget("text")
    assert "Origem: de" in summary_text
    assert "Workers: 2" in summary_text
    assert "Temp: 0.4" in summary_text

    # Session context disables parallel_workers with inline hint
    gui_app.context_mode_var.set("session")
    gui_app.update()
    assert str(gui_app.parallel_workers_spin.cget("state")) == tk.DISABLED
    assert "Sessão" in gui_app.parallel_workers_status_lbl.cget("text")
    gui_app.context_mode_var.set("")
    gui_app.update()
    assert str(gui_app.parallel_workers_spin.cget("state")) == tk.NORMAL

    # Claude Batch API disables parallel_workers with inline hint
    gui_app.engine_var.set("Claude (Anthropic API Key)")
    gui_app.on_engine_change()
    gui_app.batch_api_var.set(True)
    gui_app._on_batch_api_toggle()
    gui_app.update()
    assert str(gui_app.parallel_workers_spin.cget("state")) == tk.DISABLED
    assert "Batch API" in gui_app.parallel_workers_status_lbl.cget("text")

    # Invalid temperature blocks start_queue with inline error
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.key_var.set("sk-test")
    book = tmp_path / "book.epub"
    book.write_bytes(b"epub")
    gui_app.book_queue = [
        {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    errors = []
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda title, msg: errors.append((title, msg))
    )
    launched = []
    monkeypatch.setattr(
        gui.TranslatorApp,
        "_begin_queue_execution",
        lambda self, *a, **kw: launched.append(True),
    )

    gui_app.temperature_var.set("9.5")
    gui_app.update()
    assert str(gui_app.temperature_status_lbl.cget("foreground")) == "#c62828"
    gui_app.start_queue()
    assert len(errors) == 1
    assert not launched


def test_advanced_html_tags_and_reset_defaults_tk(gui_app, tmp_path):
    gui_app.toggle_advanced_panel(expand=True)
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.update()

    # HTML tag widgets fit inside opts_frame without horizontal clipping
    opts_right = gui_app.opts_frame.winfo_rootx() + gui_app.opts_frame.winfo_width()
    for widget in (
        gui_app.translate_tags_entry,
        gui_app.exclude_translate_tags_entry,
        gui_app.btn_exclude_tags_preset,
        gui_app.btn_reset_advanced,
    ):
        assert widget.winfo_width() > 0
        assert widget.winfo_rootx() + widget.winfo_width() <= opts_right + 2

    # Preset button populates exclude_translate_tags_var with code,pre,sup
    gui_app.btn_exclude_tags_preset.invoke()
    gui_app.update()
    assert gui_app.exclude_translate_tags_var.get() == "code,pre,sup"
    assert "code,pre,sup" in gui_app.exclude_translate_tags_status_lbl.cget("text")

    # Setting include tags shows warning that it overrides automatic plan
    gui_app.translate_tags_var.set("p,blockquote")
    gui_app.update()
    assert "plano" in gui_app.translate_tags_status_lbl.cget("text").lower()
    assert "Tags: p,blockquote" in gui_app.advanced_summary_lbl.cget("text")
    assert "Excluir: code,pre,sup" in gui_app.advanced_summary_lbl.cget("text")

    # Mutate all advanced fields then click Restaurar padroes
    gui_app.api_base_var.set("http://localhost:11434/v1")
    gui_app.provider_var.set("ollama")
    gui_app.translation_color_var.set("#1e6091")
    gui_app.translation_style_var.set("color: #1e6091; font-style: italic;")
    gui_app.source_lang_var.set("de")
    gui_app.parallel_workers_var.set("2")
    gui_app.temperature_var.set("0.5")
    gui_app.update()

    gui_app.btn_reset_advanced.invoke()
    gui_app.update()

    assert gui_app.api_base_var.get() == ""
    assert gui_app.provider_var.get() == gui.PROVIDER_DEFAULT_LABEL
    assert gui_app.translation_color_var.get() == ""
    assert gui_app.translation_style_var.get() == gui.TRANSLATION_STYLE_DEFAULT_LABEL
    assert gui_app.source_lang_var.get() == gui.SOURCE_LANG_DEFAULT
    assert gui_app.parallel_workers_var.get() == str(gui.PARALLEL_WORKERS_DEFAULT)
    assert gui_app.temperature_var.get() == gui.TEMPERATURE_DEFAULT
    assert gui_app.translate_tags_var.get() == ""
    assert gui_app.exclude_translate_tags_var.get() == ""
    assert "Opcional" in gui_app.advanced_summary_lbl.cget("text")
    assert "auto" in gui_app.source_lang_status_lbl.cget("text")
    assert "sup,code" in gui_app.exclude_translate_tags_status_lbl.cget("text")

    # Persisted prefs reflect clean defaults
    loaded = gui.load_saved_prefs(filepath=gui.PREFS_FILE)
    assert loaded["source_lang"] == "auto"
    assert loaded["parallel_workers"] == 4
    assert loaded["temperature"] == ""
    assert loaded["translate_tags"] == ""
    assert loaded["exclude_translate_tags"] == ""


def test_unified_advanced_validation_blocks_all_four_modes_tk(
    gui_app, tmp_path, monkeypatch
):
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.key_var.set("sk-test")

    book = tmp_path / "book.epub"
    book.write_bytes(b"epub")
    trans = tmp_path / "book_bilingual.epub"
    trans.write_bytes(b"epub")
    gui_app.book_queue = [
        {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app._refresh_queue_view()

    errors = []
    launched = []
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda title, msg, **kw: errors.append((title, msg)),
    )
    monkeypatch.setattr(
        gui.TranslatorApp,
        "_begin_queue_execution",
        lambda self, *a, **kw: launched.append("queue"),
    )
    monkeypatch.setattr(
        gui.subprocess,
        "Popen",
        lambda *a, **kw: launched.append("popen"),
    )
    monkeypatch.setattr(
        gui_app,
        "_run_process",
        lambda *a, **kw: launched.append("run_process") or (True, str(trans)),
    )

    for attr, bad_val, expected_fragment in (
        ("source_lang_var", "not a valid lang", "Idioma de origem"),
        ("parallel_workers_var", "99", "Workers"),
        ("translate_tags_var", "<script>", "Tag HTML"),
    ):
        gui_app.reset_advanced_defaults()
        getattr(gui_app, attr).set(bad_val)
        gui_app.update()

        if attr == "source_lang_var":
            assert str(gui_app.source_lang_status_lbl.cget("foreground")) == "#c62828"

        # 1. Full translation queue
        errors.clear()
        gui_app.start_queue()
        assert len(errors) == 1 and expected_fragment in errors[0][1]

        # 2. Sample preview
        errors.clear()
        gui_app.start_sample_preview()
        assert len(errors) == 1 and expected_fragment in errors[0][1]

        # 3. Retranslate
        errors.clear()
        gui_app.start_retranslate(
            source_epub=str(book),
            translated_epub=str(trans),
            start_str="Opening line",
        )
        assert len(errors) == 1 and expected_fragment in errors[0][1]

        # 4. Plan preview
        errors.clear()
        gui_app.start_plan_preview()
        assert len(errors) == 1 and expected_fragment in errors[0][1]

    assert launched == []


def test_start_plan_preview_forwards_source_lang_and_html_tags(
    gui_app, tmp_path, monkeypatch
):
    book = tmp_path / "book.epub"
    book.write_bytes(b"epub")
    gui_app.book_queue = [
        {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app._refresh_queue_view()
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.source_lang_var.set("de")
    gui_app.translate_tags_var.set("p,blockquote")
    gui_app.exclude_translate_tags_var.set("code,pre")
    gui_app.update()

    captured_cmds = []

    class _DoneProc:
        returncode = 0

        def poll(self):
            return 0

        def communicate(self, timeout=None):
            return ("Translation plan: 1 documents, 100 chars, coverage 100.0%\n", "")

    def _fake_popen(cmd, *args, **kwargs):
        captured_cmds.append(list(cmd))
        return _DoneProc()

    class _SyncThread:
        def __init__(self, target=None, daemon=None):
            self._target = target

        def start(self):
            if self._target:
                self._target()

    monkeypatch.setattr(gui.subprocess, "Popen", _fake_popen)
    monkeypatch.setattr(gui.threading, "Thread", _SyncThread)

    gui_app.start_plan_preview()
    assert len(captured_cmds) == 1
    cmd = captured_cmds[0]
    assert cmd[cmd.index("--source_lang") + 1] == "de"
    assert cmd[cmd.index("--translate-tags") + 1] == "p,blockquote"
    assert cmd[cmd.index("--exclude-translate-tags") + 1] == "code,pre"


def test_html_tag_controls_gated_to_epub_queues_and_preset_tooltip_tk(
    gui_app, tmp_path, monkeypatch
):
    gui_app.toggle_advanced_panel(expand=True)
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.key_var.set("sk-test")
    gui_app.update()

    # Preset button has a WidgetTooltip explaining the EPUB exclusion preset
    tooltip = getattr(gui_app, "_exclude_tags_preset_tooltip", None)
    assert isinstance(tooltip, gui.WidgetTooltip)
    assert gui.EXCLUDE_TRANSLATE_TAGS_PRESET in tooltip.text
    assert "EPUB" in tooltip.text

    # Empty queue keeps HTML tag controls enabled for pre-configuration
    assert gui_app._queue_has_epub_items() is True
    assert str(gui_app.translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.exclude_translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_exclude_tags_preset.cget("state")) == tk.NORMAL

    # Put a stale invalid HTML tag string in the input
    gui_app.translate_tags_var.set("<script>")
    gui_app.exclude_translate_tags_var.set("bad tag!")
    gui_app.update()
    assert "inválida" in gui_app.advanced_summary_lbl.cget("text").lower()

    # Queue only a PDF -> controls disabled, EPUB-only note shown, summary clears error
    pdf_book = tmp_path / "manual.pdf"
    pdf_book.write_bytes(b"%PDF-1.4")
    gui_app.book_queue = [
        {"path": str(pdf_book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app._refresh_queue_view()
    gui_app.update()

    assert gui_app._queue_has_epub_items() is False
    assert str(gui_app.translate_tags_entry.cget("state")) == tk.DISABLED
    assert str(gui_app.exclude_translate_tags_entry.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_exclude_tags_preset.cget("state")) == tk.DISABLED
    assert (
        gui_app.translate_tags_status_lbl.cget("text")
        == "Aplicável apenas a livros EPUB."
    )
    assert (
        gui_app.exclude_translate_tags_status_lbl.cget("text")
        == "Aplicável apenas a livros EPUB."
    )
    assert (
        str(gui_app.translate_tags_status_lbl.cget("foreground"))
        == gui.MUTED_TEXT_COLOR
    )
    assert (
        str(gui_app.exclude_translate_tags_status_lbl.cget("foreground"))
        == gui.MUTED_TEXT_COLOR
    )
    assert "inválida" not in gui_app.advanced_summary_lbl.cget("text").lower()

    # Validation passes for non-EPUB queue even with stale invalid tag strings
    errors = []
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda title, msg, **kw: errors.append((title, msg)),
    )
    assert gui_app._validate_advanced_for_run() is True
    assert errors == []

    # Mixed queue (PDF + EPUB) re-enables HTML tag controls and validation
    epub_book = tmp_path / "novel.epub"
    epub_book.write_bytes(b"epub")
    gui_app.book_queue.append(
        {"path": str(epub_book), "status": gui.STATUS_PENDENTE, "percent": None}
    )
    gui_app._refresh_queue_view()
    gui_app.update()

    assert gui_app._queue_has_epub_items() is True
    assert str(gui_app.translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.exclude_translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_exclude_tags_preset.cget("state")) == tk.NORMAL
    assert str(gui_app.translate_tags_status_lbl.cget("foreground")) == "#c62828"
    assert "inválida" in gui_app.advanced_summary_lbl.cget("text").lower()
    assert gui_app._validate_advanced_for_run() is False
    assert len(errors) == 1 and "Tag HTML" in errors[0][1]

    # Valid tags on mixed queue show active summary pills, then removing EPUB hides them
    gui_app.translate_tags_var.set("p,blockquote")
    gui_app.exclude_translate_tags_var.set("code,pre,sup")
    gui_app.update()
    assert "Tags: p,blockquote" in gui_app.advanced_summary_lbl.cget("text")
    assert "Excluir: code,pre,sup" in gui_app.advanced_summary_lbl.cget("text")

    gui_app.book_queue = [
        {"path": str(pdf_book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app._refresh_queue_view()
    gui_app.update()
    assert "Tags:" not in gui_app.advanced_summary_lbl.cget("text")
    assert "Excluir:" not in gui_app.advanced_summary_lbl.cget("text")

    # Clearing queue back to empty re-enables controls
    gui_app.book_queue = []
    gui_app._refresh_queue_view()
    gui_app.update()
    assert gui_app._queue_has_epub_items() is True
    assert str(gui_app.translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.exclude_translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_exclude_tags_preset.cget("state")) == tk.NORMAL


def test_proxy_field_layout_validation_reset_and_blocks_start_queue(
    gui_app, tmp_path, monkeypatch
):
    gui_app.toggle_advanced_panel(expand=True)
    gui_app.update()

    opts_right = gui_app.opts_frame.winfo_rootx() + gui_app.opts_frame.winfo_width()
    assert gui_app.proxy_entry.winfo_width() > 0
    assert gui_app.proxy_entry.winfo_rootx() + gui_app.proxy_entry.winfo_width() <= (
        opts_right + 2
    )

    book = tmp_path / "book.epub"
    book.write_bytes(b"epub")
    gui_app.book_queue = [
        {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.key_var.set("sk-test")

    errors = []
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda title, msg: errors.append((title, msg))
    )
    launched = []
    monkeypatch.setattr(
        gui.TranslatorApp,
        "_begin_queue_execution",
        lambda self, *a, **kw: launched.append(True),
    )

    # Invalid scheme shows inline error mentioning accepted schemes and blocks launch
    gui_app.proxy_var.set("ftp://127.0.0.1:7890")
    gui_app.update()
    assert str(gui_app.proxy_status_lbl.cget("foreground")) == "#c62828"
    status_text = gui_app.proxy_status_lbl.cget("text")
    assert "socks5h://" in status_text

    gui_app.toggle_advanced_panel(expand=False)
    gui_app.start_queue()
    gui_app.update()
    assert len(errors) == 1
    assert not launched
    assert gui_app._advanced_expanded is True

    # Valid authenticated proxy shows green status without echoing credentials
    gui_app.proxy_var.set("http://alice:s3cr3t@127.0.0.1:7890")
    gui_app.update()
    assert str(gui_app.proxy_status_lbl.cget("foreground")) == "#1b6e2d"
    assert "s3cr3t" not in gui_app.proxy_status_lbl.cget("text")
    assert "alice" not in gui_app.proxy_status_lbl.cget("text")
    assert "Proxy" in gui_app.advanced_summary_lbl.cget("text")
    assert "s3cr3t" not in gui_app.advanced_summary_lbl.cget("text")

    cfg = gui_app._build_run_config()
    assert cfg.proxy == "http://alice:s3cr3t@127.0.0.1:7890"

    # Reset-to-defaults clears proxy field
    gui_app.reset_advanced_defaults()
    gui_app.update()
    assert gui_app.proxy_var.get() == ""
    assert "Proxy" not in gui_app.advanced_summary_lbl.cget("text")


def test_proxy_persists_across_app_restart(monkeypatch, tmp_path):
    prefs_file = tmp_path / ".gui_prefs.json"
    monkeypatch.setattr(gui, "load_saved_queue", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_completed", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_key", lambda *a, **kw: "")
    monkeypatch.setattr(gui, "load_saved_dir", lambda *a, **kw: str(tmp_path))
    monkeypatch.setattr(gui, "save_queue_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "save_completed_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "PREFS_FILE", str(prefs_file))
    monkeypatch.setattr(gui, "KEYS_FILE", str(tmp_path / ".gui_keys.json"))
    monkeypatch.setattr(gui, "CONFIG_FILE", str(tmp_path / ".gui_config.txt"))

    try:
        app1 = gui.TranslatorApp()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    try:
        app1.proxy_var.set("socks5h://127.0.0.1:1080")
        app1.update()
    finally:
        app1.destroy()

    app2 = gui.TranslatorApp()
    try:
        assert app2.proxy_var.get() == "socks5h://127.0.0.1:1080"
        assert "Proxy" in app2.advanced_summary_lbl.cget("text")
    finally:
        app2.destroy()


def test_html_tag_controls_gated_to_epub_queue_and_preset_tooltip_tk(
    gui_app, tmp_path, monkeypatch
):
    gui_app.toggle_advanced_panel(expand=True)
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.update()

    # Preset button has an explanatory WidgetTooltip attached
    tooltip = getattr(gui_app, "_exclude_tags_preset_tooltip", None)
    assert tooltip is not None
    assert "sup,code" in tooltip.text
    assert "rodapé" in tooltip.text.lower() or "código" in tooltip.text.lower()

    # 1. Empty queue keeps HTML tag controls enabled and validated
    gui_app.book_queue = []
    gui_app._refresh_queue_view()
    gui_app.update()
    assert gui_app._queue_has_epub_items() is True
    assert str(gui_app.translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.exclude_translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_exclude_tags_preset.cget("state")) == tk.NORMAL

    errors = []
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda title, msg, **kw: errors.append((title, msg)),
    )

    # Set a stale invalid HTML tag value
    gui_app.translate_tags_var.set("<invalid>")
    gui_app.update()
    assert str(gui_app.translate_tags_status_lbl.cget("foreground")) == "#c62828"
    assert gui_app._validate_advanced_for_run() is False
    assert len(errors) == 1

    # 2. Queueing only a non-EPUB (PDF) disables HTML tag controls, shows EPUB-only note,
    #    omits tag error from summary pill, and allows _validate_advanced_for_run() to pass
    pdf_book = tmp_path / "manual.pdf"
    pdf_book.write_bytes(b"%PDF-1.4")
    gui_app.book_queue = [
        {"path": str(pdf_book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app._refresh_queue_view()
    gui_app.update()

    assert gui_app._queue_has_epub_items() is False
    assert str(gui_app.translate_tags_entry.cget("state")) == tk.DISABLED
    assert str(gui_app.exclude_translate_tags_entry.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_exclude_tags_preset.cget("state")) == tk.DISABLED
    assert (
        gui_app.translate_tags_status_lbl.cget("text")
        == "Aplicável apenas a livros EPUB."
    )
    assert (
        gui_app.exclude_translate_tags_status_lbl.cget("text")
        == "Aplicável apenas a livros EPUB."
    )
    assert (
        str(gui_app.translate_tags_status_lbl.cget("foreground"))
        == gui.MUTED_TEXT_COLOR
    )
    assert (
        str(gui_app.exclude_translate_tags_status_lbl.cget("foreground"))
        == gui.MUTED_TEXT_COLOR
    )
    assert "inválida" not in gui_app.advanced_summary_lbl.cget("text").lower()

    errors.clear()
    assert gui_app._validate_advanced_for_run() is True
    assert errors == []

    # 3. Mixed queue (PDF + EPUB) re-enables HTML tag controls and validation
    epub_book = tmp_path / "novel.epub"
    epub_book.write_bytes(b"epub")
    gui_app.book_queue.append(
        {"path": str(epub_book), "status": gui.STATUS_PENDENTE, "percent": None}
    )
    gui_app._refresh_queue_view()
    gui_app.update()

    assert gui_app._queue_has_epub_items() is True
    assert str(gui_app.translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.exclude_translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_exclude_tags_preset.cget("state")) == tk.NORMAL
    assert str(gui_app.translate_tags_status_lbl.cget("foreground")) == "#c62828"
    assert "inválida" in gui_app.advanced_summary_lbl.cget("text").lower()

    errors.clear()
    assert gui_app._validate_advanced_for_run() is False
    assert len(errors) == 1

    # 4. Valid tags on mixed queue show active summary pills; removing EPUB hides them
    gui_app.translate_tags_var.set("p,blockquote")
    gui_app.exclude_translate_tags_var.set("code,pre,sup")
    gui_app.update()
    assert "Tags: p,blockquote" in gui_app.advanced_summary_lbl.cget("text")
    assert "Excluir: code,pre,sup" in gui_app.advanced_summary_lbl.cget("text")

    gui_app.book_queue = [
        {"path": str(pdf_book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app._refresh_queue_view()
    gui_app.update()
    assert "Tags:" not in gui_app.advanced_summary_lbl.cget("text")
    assert "Excluir:" not in gui_app.advanced_summary_lbl.cget("text")

    # 5. Clearing queue back to empty re-enables HTML tag controls
    gui_app.book_queue = []
    gui_app._refresh_queue_view()
    gui_app.update()
    assert gui_app._queue_has_epub_items() is True
    assert str(gui_app.translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.exclude_translate_tags_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_exclude_tags_preset.cget("state")) == tk.NORMAL
