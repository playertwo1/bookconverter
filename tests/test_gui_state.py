"""Unit tests for book_maker.gui_state validators, RunConfig, and prefs persistence."""

import json

import pytest

from book_maker import gui_state


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("", ""),
        ("   ", ""),
        (None, ""),
        ("code,pre,sup", "code,pre,sup"),
        ("  Code , PRE , sup , code ", "code,pre,sup"),
        ("p, blockquote, h1, custom-tag", "p,blockquote,h1,custom-tag"),
        (["p", " div ", "p"], "p,div"),
    ],
)
def test_validate_html_tag_csv_accepts_and_normalizes(raw, expected):
    normalized, err = gui_state.validate_html_tag_csv(raw)
    assert err is None
    assert normalized == expected


@pytest.mark.parametrize(
    "raw",
    [
        ",",
        " , , ",
        "<script>",
        "p;div",
        "123",
        "p div",
        "code,bad$tag",
        True,
    ],
)
def test_validate_html_tag_csv_rejects_invalid(raw):
    normalized, err = gui_state.validate_html_tag_csv(raw)
    assert normalized is None
    assert err is not None


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("", "auto"),
        ("   ", "auto"),
        (None, "auto"),
        ("auto", "auto"),
        ("AUTO", "auto"),
        ("en", "en"),
        ("DE", "de"),
        ("pt-br", "pt-br"),
        ("zh-hans", "zh-hans"),
        ("es-419", "es-419"),
        ("la", "la"),
    ],
)
def test_validate_source_lang_accepts_valid(raw, expected):
    normalized, err = gui_state.validate_source_lang(raw)
    assert err is None
    assert normalized == expected


@pytest.mark.parametrize(
    "raw",
    [
        "english please",
        "not a lang",
        "123",
        "x",
        "zzzzzz",
        "en_US!",
        "en;rm -rf",
        True,
    ],
)
def test_validate_source_lang_rejects_invalid(raw):
    normalized, err = gui_state.validate_source_lang(raw)
    assert normalized is None
    assert err is not None


def test_run_config_includes_translate_tags_defaults():
    cfg = gui_state.RunConfig(
        engine="OpenAI (API Key)",
        lang="pt-br",
        api_key="",
        model="gpt-5-mini",
        effort="medium",
        deliver_dir="",
        single_mode=True,
        resume_wanted=True,
        continue_on_error=True,
        cleanup=False,
        gdrive_upload=False,
    )
    assert cfg.translate_tags == ""
    assert cfg.exclude_translate_tags == ""


def test_html_tag_and_source_lang_prefs_roundtrip(tmp_path):
    prefs_file = tmp_path / ".gui_prefs.json"
    gui_state.save_prefs(
        {
            "source_lang": "  PT-BR ",
            "translate_tags": " P , Blockquote ",
            "exclude_translate_tags": " code, pre, sup ",
        },
        filepath=str(prefs_file),
    )
    loaded = gui_state.load_saved_prefs(filepath=str(prefs_file))
    assert loaded["source_lang"] == "pt-br"
    assert loaded["translate_tags"] == "p,blockquote"
    assert loaded["exclude_translate_tags"] == "code,pre,sup"

    # Invalid persisted entries fall back cleanly to safe defaults
    prefs_file.write_text(
        json.dumps(
            {
                "source_lang": "not a valid language",
                "translate_tags": "<script>",
                "exclude_translate_tags": "bad;tag",
            }
        ),
        encoding="utf-8",
    )
    fallback = gui_state.load_saved_prefs(filepath=str(prefs_file))
    assert fallback["source_lang"] == "auto"
    assert fallback["translate_tags"] == ""
    assert fallback["exclude_translate_tags"] == ""


def test_validate_advanced_inputs_checks_source_lang_workers_and_tags():
    assert (
        gui_state.validate_advanced_inputs(
            source_lang="en",
            parallel_workers="4",
            translate_tags="p,blockquote",
            exclude_translate_tags="code,pre,sup",
            engine="OpenAI (API Key)",
        )
        == []
    )

    errs = gui_state.validate_advanced_inputs(
        source_lang="not a lang",
        parallel_workers="99",
        translate_tags="<bad>",
        exclude_translate_tags="code;pre",
        engine="OpenAI (API Key)",
    )
    assert len(errs) == 4
    assert any("Idioma de origem" in e for e in errs)
    assert any("Workers" in e for e in errs)
    assert sum("Tag HTML" in e or "Tags HTML" in e for e in errs) == 2

    # Antigravity skips source_lang and parallel_workers checks
    ag_errs = gui_state.validate_advanced_inputs(
        source_lang="not a lang",
        parallel_workers="99",
        engine="Antigravity CLI (Agent / bbm-plan)",
    )
    assert ag_errs == []


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("", ""),
        ("   ", ""),
        (None, ""),
        ("http://127.0.0.1:7890", "http://127.0.0.1:7890"),
        ("  https://proxy.example.com:8443  ", "https://proxy.example.com:8443"),
        ("socks5://127.0.0.1:1080", "socks5://127.0.0.1:1080"),
        ("socks5h://user:pass@proxy.corp:1080", "socks5h://user:pass@proxy.corp:1080"),
        ("http://[::1]:7890", "http://[::1]:7890"),
    ],
)
def test_validate_proxy_url_accepts_valid_or_empty(raw, expected):
    normalized, err = gui_state.validate_proxy_url(raw)
    assert err is None
    assert normalized == expected


@pytest.mark.parametrize(
    "raw",
    [
        "127.0.0.1:7890",
        "ftp://proxy.example.com:21",
        "socks4://127.0.0.1:1080",
        "http://",
        "socks5://",
        "http://127.0.0.1:notaport",
        "http://127.0.0.1:0",
        "http://127.0.0.1:70000",
        "http://127.0.0.1:7890/with space",
        "http://127.0.0.1:7890\n",
        "http://127.0.0.1:7890\r\n",
        "http://127.0.0.1:7890\t",
        "http://127.0.0.1:7890\x00",
        True,
    ],
)
def test_validate_proxy_url_rejects_invalid(raw):
    normalized, err = gui_state.validate_proxy_url(raw)
    assert normalized is None
    assert err is not None


def test_validate_proxy_url_never_echoes_credentials_in_errors():
    normalized, err = gui_state.validate_proxy_url(
        "ftp://alice:SuperSecret99@proxy.corp:21"
    )
    assert normalized is None
    assert err is not None
    assert "SuperSecret99" not in err
    assert "alice" not in err


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("http://127.0.0.1:7890", "http://127.0.0.1:7890"),
        (
            "http://alice:s3cr3t@proxy.corp:8080",
            "http://***:***@proxy.corp:8080",
        ),
        (
            "socks5h://bob:p@ss@proxy.corp:1080/path",
            "socks5h://***:***@proxy.corp:1080/path",
        ),
        ("https://tokenonly@proxy.corp:8443", "https://***@proxy.corp:8443"),
        ("", ""),
    ],
)
def test_redact_proxy_url(raw, expected):
    assert gui_state.redact_proxy_url(raw) == expected


def test_proxy_prefs_roundtrip_and_invalid_fallback(tmp_path):
    prefs_file = tmp_path / ".gui_prefs.json"
    gui_state.save_prefs(
        {"proxy": "  http://127.0.0.1:7890  "},
        filepath=str(prefs_file),
    )
    loaded = gui_state.load_saved_prefs(filepath=str(prefs_file))
    assert loaded["proxy"] == "http://127.0.0.1:7890"

    # Invalid persisted proxy falls back cleanly to empty string
    prefs_file.write_text(
        json.dumps({"proxy": "ftp://bad-proxy:21"}),
        encoding="utf-8",
    )
    fallback = gui_state.load_saved_prefs(filepath=str(prefs_file))
    assert fallback["proxy"] == ""
