"""Unit tests for book_maker.gui_commands CLI argv generation."""

import pytest

from book_maker import cli, gui_commands, pdf_epub_job as pej


def test_build_translate_command_emits_html_tags_for_epub_only():
    epub_cmd = gui_commands.build_translate_command(
        "python",
        "book.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-test",
        translate_tags=" P , blockquote ",
        exclude_translate_tags=" code, pre, sup ",
        source_lang="en",
    )
    assert epub_cmd[epub_cmd.index("--translate-tags") + 1] == "p,blockquote"
    assert epub_cmd[epub_cmd.index("--exclude-translate-tags") + 1] == "code,pre,sup"
    assert epub_cmd[epub_cmd.index("--source_lang") + 1] == "en"

    # CLI parser accepts the exact emitted arguments
    parsed = cli.build_parser().parse_args(epub_cmd[2:])
    assert parsed.translate_tags == "p,blockquote"
    assert parsed.exclude_translate_tags == "code,pre,sup"
    assert parsed.source_lang == "en"

    # Non-EPUB inputs omit HTML tag flags
    for non_epub in ("notes.txt", "chapter.md", "doc.pdf"):
        cmd = gui_commands.build_translate_command(
            "python",
            non_epub,
            "OpenAI (API Key)",
            "pt-br",
            api_key="sk-test",
            translate_tags="p,blockquote",
            exclude_translate_tags="code,pre,sup",
        )
        assert "--translate-tags" not in cmd
        assert "--exclude-translate-tags" not in cmd


def test_build_plan_dry_run_command_emits_html_tags_and_source_lang():
    cmd = gui_commands.build_plan_dry_run_command(
        "python",
        "book.epub",
        engine="OpenAI (API Key)",
        lang="pt-br",
        model="gpt-5-mini",
        translate_tags="p,div",
        exclude_translate_tags="code,pre,sup",
        source_lang="de",
    )
    assert cmd[cmd.index("--translate-tags") + 1] == "p,div"
    assert cmd[cmd.index("--exclude-translate-tags") + 1] == "code,pre,sup"
    assert cmd[cmd.index("--source_lang") + 1] == "de"

    # CLI parser accepts the exact emitted plan-dry-run arguments
    parsed = cli.build_parser().parse_args(cmd[2:])
    assert parsed.plan_dry_run is True
    assert parsed.translate_tags == "p,div"
    assert parsed.exclude_translate_tags == "code,pre,sup"
    assert parsed.source_lang == "de"

    # Default 'auto' omits --source_lang
    cmd_auto = gui_commands.build_plan_dry_run_command(
        "python",
        "book.epub",
        engine="OpenAI (API Key)",
        source_lang="auto",
    )
    assert "--source_lang" not in cmd_auto
    assert "--translate-tags" not in cmd_auto
    assert "--exclude-translate-tags" not in cmd_auto


def test_command_builders_reject_invalid_tags_and_source_lang():
    with pytest.raises(ValueError, match="Tag"):
        gui_commands.build_translate_command(
            "python",
            "book.epub",
            "OpenAI (API Key)",
            "pt-br",
            translate_tags="<script>",
        )
    with pytest.raises(ValueError, match="Tag"):
        gui_commands.build_translate_command(
            "python",
            "book.epub",
            "OpenAI (API Key)",
            "pt-br",
            exclude_translate_tags="code;pre",
        )
    with pytest.raises(ValueError, match="Idioma de origem"):
        gui_commands.build_translate_command(
            "python",
            "book.epub",
            "OpenAI (API Key)",
            "pt-br",
            source_lang="invalid language string",
        )
    with pytest.raises(ValueError, match="Tag"):
        gui_commands.build_plan_dry_run_command(
            "python",
            "book.epub",
            translate_tags="bad tag",
        )
    with pytest.raises(ValueError, match="Idioma de origem"):
        gui_commands.build_plan_dry_run_command(
            "python",
            "book.epub",
            source_lang="not a lang",
        )


def test_build_translate_and_pdf_commands_forward_proxy_and_omit_when_empty():
    # Empty / None omits --proxy entirely
    cmd_empty = gui_commands.build_translate_command(
        "python",
        "book.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-test",
        proxy="",
    )
    assert "--proxy" not in cmd_empty

    # Valid proxy forwarded in standard translate command
    cmd_proxy = gui_commands.build_translate_command(
        "python",
        "book.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-test",
        proxy="  socks5h://127.0.0.1:1080  ",
    )
    assert cmd_proxy[cmd_proxy.index("--proxy") + 1] == "socks5h://127.0.0.1:1080"
    parsed = cli.build_parser().parse_args(cmd_proxy[2:])
    assert parsed.proxy == "socks5h://127.0.0.1:1080"

    # Valid proxy forwarded in PDF-to-EPUB translate command
    settings = pej.PdfEpubSettings(mode=pej.MODE_TRANSLATE)
    pdf_cmd = gui_commands.build_pdf_epub_translate_command(
        "python",
        "book.pdf",
        "OpenAI (API Key)",
        "pt-br",
        settings,
        api_key="sk-test",
        proxy="http://127.0.0.1:7890",
    )
    assert pdf_cmd[pdf_cmd.index("--proxy") + 1] == "http://127.0.0.1:7890"
    parsed_pdf = cli.build_parser().parse_args(pdf_cmd[2:])
    assert parsed_pdf.proxy == "http://127.0.0.1:7890"

    # Empty proxy omitted in PDF-to-EPUB translate command
    pdf_cmd_empty = gui_commands.build_pdf_epub_translate_command(
        "python",
        "book.pdf",
        "OpenAI (API Key)",
        "pt-br",
        settings,
        api_key="sk-test",
    )
    assert "--proxy" not in pdf_cmd_empty

    # Valid proxy forwarded in retranslate command
    retrans_cmd = gui_commands.build_retranslate_command(
        "python",
        "book.epub",
        "book_bilingual.epub",
        chapter_file="ch1.xhtml",
        start_str="Opening line",
        engine="OpenAI (API Key)",
        lang="pt-br",
        api_key="sk-test",
        proxy="https://proxy.corp.example:8443",
    )
    assert (
        retrans_cmd[retrans_cmd.index("--proxy") + 1]
        == "https://proxy.corp.example:8443"
    )

    # Invalid proxy raises ValueError without echoing credentials
    with pytest.raises(ValueError, match="URL de proxy") as exc_info:
        gui_commands.build_translate_command(
            "python",
            "book.epub",
            "OpenAI (API Key)",
            "pt-br",
            proxy="ftp://alice:s3cr3t@127.0.0.1:7890",
        )
    assert "s3cr3t" not in str(exc_info.value)


def test_redact_command_and_proxy_url_mask_embedded_credentials():
    # Plain proxy without credentials stays readable
    assert (
        gui_commands.redact_proxy_url("http://127.0.0.1:7890")
        == "http://127.0.0.1:7890"
    )
    # user:pass@ credentials are redacted
    assert (
        gui_commands.redact_proxy_url("http://alice:s3cr3t@proxy.corp:8080")
        == "http://***:***@proxy.corp:8080"
    )
    # Password containing '@' is fully redacted
    assert (
        gui_commands.redact_proxy_url("socks5h://alice:p@ss@word@127.0.0.1:1080")
        == "socks5h://***:***@127.0.0.1:1080"
    )
    # Username-only token is redacted
    assert (
        gui_commands.redact_proxy_url("https://tokenonly@proxy.corp:8443")
        == "https://***@proxy.corp:8443"
    )
    # IPv6 host with credentials
    assert (
        gui_commands.redact_proxy_url("socks5://user:pw@[::1]:1080")
        == "socks5://***:***@[::1]:1080"
    )

    # Full command redaction covers --proxy, -p, --proxy=, and --key
    cmd = gui_commands.build_translate_command(
        "python",
        "book.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-super-secret",
        proxy="http://alice:s3cr3t@proxy.corp:8080",
    )
    redacted = gui_commands.redact_command(cmd)
    joined = " ".join(redacted)
    assert "sk-super-secret" not in joined
    assert "alice" not in joined
    assert "s3cr3t" not in joined
    assert redacted[redacted.index("--proxy") + 1] == "http://***:***@proxy.corp:8080"
    assert redacted[redacted.index("--key") + 1] == "***"

    # Inline = and -p variants
    inline_redacted = pej.redact_command(
        [
            "python",
            "make_book.py",
            "--proxy=https://bob:topsecret@proxy.corp:8443",
            "-p",
            "socks5://carol:pw2@127.0.0.1:1080",
        ]
    )
    assert inline_redacted == [
        "python",
        "make_book.py",
        "--proxy=https://***:***@proxy.corp:8443",
        "-p",
        "socks5://***:***@127.0.0.1:1080",
    ]
