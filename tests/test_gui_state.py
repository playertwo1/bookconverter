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
        ("  http://127.0.0.1:7890  ", "http://127.0.0.1:7890"),
        ("https://proxy.corp.example:8443", "https://proxy.corp.example:8443"),
        ("socks5://127.0.0.1:1080", "socks5://127.0.0.1:1080"),
        ("socks5h://127.0.0.1:1080", "socks5h://127.0.0.1:1080"),
        (
            "http://alice:s3cr3t@proxy.corp.example:8080",
            "http://alice:s3cr3t@proxy.corp.example:8080",
        ),
        ("socks5h://[::1]:1080", "socks5h://[::1]:1080"),
    ],
)
def test_validate_proxy_url_accepts_valid_or_empty(raw, expected):
    normalized, err = gui_state.validate_proxy_url(raw)
    assert err is None
    assert normalized == expected


@pytest.mark.parametrize(
    "raw",
    [
        "ftp://127.0.0.1:7890",
        "socks4://127.0.0.1:1080",
        "127.0.0.1:7890",
        "http://",
        "https://",
        "socks5://",
        "socks5h://user:secretpass@",
        "http://127.0.0.1:notaport",
        "http://127.0.0.1:99999",
        "http://127.0.0.1: 7890",
        "http://proxy.corp:8080/with space",
        "http://127.0.0.1:7890\n",
        "http://127.0.0.1:7890\r\n",
        "http://user:secretpass@127.0.0.1:7890\x00",
        "http://127.0.0.1:7890\t",
        True,
    ],
)
def test_validate_proxy_url_rejects_malformed_without_leaking_credentials(raw):
    normalized, err = gui_state.validate_proxy_url(raw)
    assert normalized is None
    assert err is not None
    assert "secretpass" not in err


def test_proxy_pref_roundtrip_and_run_config_default(tmp_path):
    assert gui_state.DEFAULT_GUI_PREFS["proxy"] == ""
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
    assert cfg.proxy == ""

    prefs_file = tmp_path / ".gui_prefs.json"
    gui_state.save_prefs(
        {"proxy": "  socks5h://127.0.0.1:1080  "},
        filepath=str(prefs_file),
    )
    loaded = gui_state.load_saved_prefs(filepath=str(prefs_file))
    assert loaded["proxy"] == "socks5h://127.0.0.1:1080"

    # Clearing proxy persists empty string
    gui_state.save_prefs({"proxy": ""}, filepath=str(prefs_file))
    cleared = gui_state.load_saved_prefs(filepath=str(prefs_file))
    assert cleared["proxy"] == ""

    # Corrupted/invalid persisted proxy falls back to empty string
    prefs_file.write_text(
        json.dumps({"proxy": "ftp://bad-proxy:21"}),
        encoding="utf-8",
    )
    fallback = gui_state.load_saved_prefs(filepath=str(prefs_file))
    assert fallback["proxy"] == ""


def test_validate_advanced_inputs_checks_proxy():
    assert (
        gui_state.validate_advanced_inputs(
            proxy="http://127.0.0.1:7890",
            engine="OpenAI (API Key)",
        )
        == []
    )
    errs = gui_state.validate_advanced_inputs(
        proxy="ftp://127.0.0.1:7890",
        engine="OpenAI (API Key)",
    )
    assert len(errs) == 1
    assert "socks5h://" in errs[0]
