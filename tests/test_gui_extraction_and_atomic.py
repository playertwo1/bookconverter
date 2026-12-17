"""Unit tests for extracted GUI modules, atomic persistence, and shared CLI metadata."""

import os
from pathlib import Path
import stat
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_gui_queue import gui  # noqa: E402

from book_maker import (  # noqa: E402
    atomic,
    cli_metadata,
    gui_commands,
    gui_dialogs,
    gui_state,
    run_status,
)

ROOT = Path(__file__).resolve().parents[1]


def test_no_hand_rolled_tmp_writer_remains_in_gui_modules():
    for rel in ("tradutor_gui.py", "book_maker/gui_state.py"):
        source = (ROOT / rel).read_text(encoding="utf-8")
        assert ".tmp" not in source, rel
        assert "_FALLBACK_FORMAT_ENV_KEYS" not in source, rel


def test_atomic_write_bytes_cleans_up_temp_and_preserves_existing_file_on_failure(
    tmp_path, monkeypatch
):
    target = tmp_path / "state.json"
    target.write_text('{"original": true}', encoding="utf-8")

    def boom(_src, _dst):
        raise OSError("disk full")

    monkeypatch.setattr(atomic.os, "replace", boom)

    with pytest.raises(OSError, match="disk full"):
        atomic.atomic_write_bytes(target, b'{"new": true}', mode=0o600)

    assert target.read_text(encoding="utf-8") == '{"original": true}'
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes only")
def test_atomic_write_bytes_applies_posix_mode_without_permission_race(tmp_path):
    target = tmp_path / "secret.json"
    atomic.atomic_write_bytes(target, b'{"openai": "sk-test"}', mode=0o600)
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes only")
def test_save_saved_keys_writes_0o600_permissions(tmp_path):
    keys_file = tmp_path / ".gui_keys.json"
    gui.save_saved_keys(
        {"openai": "sk-123", "gemini": "AIza-456"}, filepath=str(keys_file)
    )
    assert keys_file.exists()
    assert stat.S_IMODE(keys_file.stat().st_mode) == 0o600
    assert gui.load_saved_keys(filepath=str(keys_file), legacy_filepath="") == {
        "openai": "sk-123",
        "gemini": "AIza-456",
    }


@pytest.mark.parametrize(
    ("writer_name", "call_fn"),
    [
        (
            "save_saved_keys",
            lambda target, err_cb, _tmp: gui.save_saved_keys(
                {"openai": "sk-new"}, filepath=str(target), error_callback=err_cb
            ),
        ),
        (
            "save_last_dir",
            lambda target, err_cb, tmp: gui.save_last_dir(
                str(tmp), filepath=str(target), error_callback=err_cb
            ),
        ),
        (
            "save_prefs",
            lambda target, err_cb, _tmp: gui.save_prefs(
                {"engine": "OpenAI (API Key)", "effort": "xhigh"},
                filepath=str(target),
                error_callback=err_cb,
            ),
        ),
        (
            "save_queue_state",
            lambda target, err_cb, tmp: gui.save_queue_state(
                [{"path": str(tmp / "book.epub"), "status": gui.STATUS_PENDENTE}],
                filepath=str(target),
                error_callback=err_cb,
            ),
        ),
        (
            "save_completed_state",
            lambda target, err_cb, tmp: gui.save_completed_state(
                [
                    {
                        "path": str(tmp / "book_bilingual.epub"),
                        "name": "book_bilingual.epub",
                    }
                ],
                filepath=str(target),
                error_callback=err_cb,
            ),
        ),
    ],
)
def test_all_five_persistence_writers_preserve_file_cleanup_temp_and_log_errors(
    tmp_path, monkeypatch, writer_name, call_fn
):
    target = tmp_path / f"{writer_name}.json"
    target.write_text("existing-good-content", encoding="utf-8")
    error_log = tmp_path / "gui_error.log"
    monkeypatch.setattr(gui, "ERROR_LOG", str(error_log))

    def fail_replace(_src, _dst):
        raise OSError("simulated I/O failure")

    monkeypatch.setattr(atomic.os, "replace", fail_replace)

    # 1. With explicit error_callback
    captured = []
    call_fn(target, captured.append, tmp_path)
    assert target.read_text(encoding="utf-8") == "existing-good-content"
    assert not list(tmp_path.glob("*.part"))
    assert len(captured) == 1
    assert writer_name in captured[0]
    assert "simulated I/O failure" in captured[0]

    # 2. Without error_callback -> appends structured entry to ERROR_LOG
    call_fn(target, None, tmp_path)
    assert target.read_text(encoding="utf-8") == "existing-good-content"
    assert not list(tmp_path.glob("*.part"))
    assert error_log.exists()
    log_text = error_log.read_text(encoding="utf-8")
    assert writer_name in log_text
    assert "simulated I/O failure" in log_text


def test_stop_status_delegates_to_run_status_module():
    assert gui.parse_stop_status is run_status.parse_status_line
    assert gui_state.parse_stop_status is run_status.parse_status_line
    assert gui.STOP_PREFIX == run_status.STATUS_PREFIX
    assert gui.ENGINE_STOP_WORDS == tuple(run_status.STATUS_LABELS.keys())
    for key, label in run_status.STATUS_LABELS.items():
        assert gui.STOP_NOTES[key] == label
    assert "edited" in gui.STOP_NOTES
    assert gui.parse_stop_status("BBM_STATUS: edited") is None


def test_shared_cli_metadata_and_xhigh_effort_propagation(tmp_path):
    from book_maker import cli

    assert gui.FORMAT_ENV_KEYS is cli_metadata.FORMAT_ENV_KEYS
    assert cli.FORMAT_ENV_KEYS is cli_metadata.FORMAT_ENV_KEYS
    assert gui.DEFAULT_MODELS is cli_metadata.DEFAULT_MODELS
    assert cli.DEFAULT_MODELS is cli_metadata.DEFAULT_MODELS
    assert gui.MODEL_EXAMPLES is cli_metadata.MODEL_EXAMPLES
    assert cli.MODEL_EXAMPLES is cli_metadata.MODEL_EXAMPLES

    for effort in cli_metadata.REASONING_EFFORT_CHOICES:
        assert effort in gui.VALID_EFFORTS
    assert "xhigh" in gui.VALID_EFFORTS

    # xhigh round-trips through save_prefs / load_saved_prefs
    prefs_file = tmp_path / ".gui_prefs.json"
    gui.save_prefs({"effort": "xhigh"}, filepath=str(prefs_file))
    loaded = gui.load_saved_prefs(filepath=str(prefs_file))
    assert loaded["effort"] == "xhigh"

    # xhigh propagates to CLI command for Codex and OpenAI
    for engine in ("Codex CLI (ChatGPT Plus)", "OpenAI (API Key)"):
        cmd = gui.build_translate_command(
            "python",
            "book.epub",
            engine,
            "pt-br",
            effort="xhigh",
        )
        assert "--effort" in cmd
        assert cmd[cmd.index("--effort") + 1] == "xhigh"


def test_extracted_modules_and_tradutor_gui_facade_exports():
    assert gui.PdfEpubDialog is gui_dialogs.PdfEpubDialog
    assert gui.RunConfig is gui_state.RunConfig
    assert gui.find_translated_book is gui_commands.find_translated_book
    assert gui.find_gdrive_cmd is gui_commands.find_gdrive_cmd
    assert gui.PROVIDER_PRIMARY_ENV == {
        "gemini": "GEMINI_API_KEY",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
    }
