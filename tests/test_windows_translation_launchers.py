from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def test_antigravity_launchers_use_supported_interactive_prompt_option():
    launchers = (
        "traduzir.bat",
        "traduzir_com_antigravity.bat",
    )

    for launcher in launchers:
        contents = (ROOT / launcher).read_text(encoding="utf-8")
        assert re.search(r"(?im)^\s*agy\b.*--prompt-interactive\b", contents), launcher
        assert not re.search(r"(?im)^\s*agy\s+chat\b", contents), launcher


def test_command_line_translation_launchers_report_failures():
    launchers = (
        "traduzir.bat",
        "traduzir_com_codex.bat",
        "traduzir_com_antigravity.bat",
    )

    for launcher in launchers:
        contents = (ROOT / launcher).read_text(encoding="utf-8")
        assert "[ERRO]" in contents, launcher


def test_antigravity_gui_and_readme_use_the_current_cli_command():
    gui = (ROOT / "tradutor_gui.py").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert '"--prompt-interactive"' in gui
    assert '"chat"' not in gui
    assert "agy --prompt-interactive" in readme
    assert "agy chat" not in readme


def test_batch_test_choice_uses_delayed_expansion_inside_blocks():
    launchers = (
        "traduzir.bat",
        "traduzir_com_antigravity.bat",
        "traduzir_com_codex.bat",
    )

    for launcher in launchers:
        contents = (ROOT / launcher).read_text(encoding="utf-8")
        assert 'if "!TEST_CHOICE!"=="" set "TEST_CHOICE=S"' in contents, launcher
        assert 'if /i "!TEST_CHOICE!"=="S" (' in contents, launcher
        assert "checkpoint (.bak)" not in contents, launcher


def test_every_translation_launcher_keeps_console_open():
    launchers = tuple(
        p for p in ROOT.glob("traduzir*.bat") if "copia" not in p.name.lower()
    )

    assert len(launchers) == 4
    for launcher in launchers:
        contents = launcher.read_text(encoding="utf-8")
        assert re.search(r"(?im)^\s*pause\b", contents), launcher.name
