"""Unit tests for book_maker.gui_commands CLI argv generation."""

import pytest

from book_maker import cli, gui_commands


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


def test_build_translate_and_pdf_commands_forward_or_omit_proxy():
    from book_maker import pdf_epub_job as pej

    # Empty / None proxy omits --proxy
    cmd_no_proxy = gui_commands.build_translate_command(
        "python",
        "book.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-test",
        proxy="",
    )
    assert "--proxy" not in cmd_no_proxy

    # Valid proxy is forwarded and accepted by CLI parser
    for proxy_url in (
        "http://127.0.0.1:7890",
        "https://proxy.example.com:8443",
        "socks5://127.0.0.1:1080",
        "socks5h://user:secret@proxy.corp:1080",
    ):
        cmd = gui_commands.build_translate_command(
            "python",
            "book.epub",
            "OpenAI (API Key)",
            "pt-br",
            api_key="sk-test",
            proxy=proxy_url,
        )
        assert cmd[cmd.index("--proxy") + 1] == proxy_url
        parsed = cli.build_parser().parse_args(cmd[2:])
        assert parsed.proxy == proxy_url

    # PDF-to-EPUB command forwards --proxy when non-empty and omits when empty
    settings = pej.PdfEpubSettings(mode=pej.MODE_TRANSLATE)
    pdf_cmd = gui_commands.build_pdf_epub_translate_command(
        "python",
        "book.pdf",
        "OpenAI (API Key)",
        "pt-br",
        settings,
        api_key="sk-test",
        proxy="socks5://127.0.0.1:1080",
    )
    assert pdf_cmd[pdf_cmd.index("--proxy") + 1] == "socks5://127.0.0.1:1080"

    pdf_cmd_empty = gui_commands.build_pdf_epub_translate_command(
        "python",
        "book.pdf",
        "OpenAI (API Key)",
        "pt-br",
        settings,
        api_key="sk-test",
        proxy="   ",
    )
    assert "--proxy" not in pdf_cmd_empty

    # Retranslate command forwards --proxy
    retrans_cmd = gui_commands.build_retranslate_command(
        "python",
        "orig.epub",
        "bilingual.epub",
        start_str="Hello",
        engine="OpenAI (API Key)",
        api_key="sk-test",
        proxy="http://127.0.0.1:7890",
    )
    assert retrans_cmd[retrans_cmd.index("--proxy") + 1] == "http://127.0.0.1:7890"


def test_build_translate_command_rejects_invalid_proxy_without_leaking_credentials():
    with pytest.raises(ValueError, match="proxy") as exc_info:
        gui_commands.build_translate_command(
            "python",
            "book.epub",
            "OpenAI (API Key)",
            "pt-br",
            proxy="ftp://alice:TopSecret123@proxy.corp:21",
        )
    assert "TopSecret123" not in str(exc_info.value)
    assert "alice" not in str(exc_info.value)


def test_redact_command_masks_proxy_credentials_and_keeps_plain_proxy():
    from book_maker import pdf_epub_job as pej

    cmd_creds = [
        "python",
        "make_book.py",
        "--key",
        "sk-secret-key",
        "--proxy",
        "http://alice:s3cr3t@proxy.corp:8080",
    ]
    redacted = pej.redact_command(cmd_creds)
    assert "sk-secret-key" not in " ".join(redacted)
    assert "s3cr3t" not in " ".join(redacted)
    assert "alice" not in " ".join(redacted)
    assert redacted[redacted.index("--proxy") + 1] == "http://***:***@proxy.corp:8080"

    cmd_inline = [
        "python",
        "make_book.py",
        "--proxy=socks5h://bob:p@ssword@proxy.corp:1080",
        "-p=http://onlyuser@127.0.0.1:7890",
    ]
    redacted_inline = pej.redact_command(cmd_inline)
    assert redacted_inline[2] == "--proxy=socks5h://***:***@proxy.corp:1080"
    assert redacted_inline[3] == "-p=http://***@127.0.0.1:7890"

    cmd_plain = ["python", "make_book.py", "--proxy", "http://127.0.0.1:7890"]
    assert pej.redact_command(cmd_plain) == cmd_plain
