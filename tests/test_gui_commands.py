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
