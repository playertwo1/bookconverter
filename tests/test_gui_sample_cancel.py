"""Testes unitarios e de integracao Tk para cancelamento da amostra (start_sample_preview)."""

import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from queue import Queue
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_gui_queue import gui  # noqa: E402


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


def _make_headless_sample_app(book_path):
    btn_run_cfg = {}
    btn_stop_cfg = {}
    progress_cfg = {}
    logs = []
    shown_results = []
    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        sample_running=False,
        plan_preview_running=False,
        stop_requested=False,
        pause_requested=False,
        last_stop_status=None,
        running_proc=None,
        book_queue=[
            {"path": str(book_path), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        completed_books=[],
        queue_listbox=SimpleNamespace(curselection=lambda: (0,)),
        engine_var=SimpleNamespace(get=lambda: "OpenAI (API Key)"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: "sk-test"),
        model_var=SimpleNamespace(get=lambda: "gpt-5-mini"),
        effort_var=SimpleNamespace(get=lambda: "medium"),
        deliver_dir=SimpleNamespace(get=lambda: ""),
        single_var=SimpleNamespace(get=lambda: True),
        resume_var=SimpleNamespace(get=lambda: False),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        cleanup_var=SimpleNamespace(get=lambda: False),
        gdrive_var=SimpleNamespace(get=lambda: False),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: ""),
        glossary_path_var=SimpleNamespace(get=lambda: ""),
        glossary_auto_var=SimpleNamespace(get=lambda: False),
        prompt_var=SimpleNamespace(get=lambda: ""),
        sample_count_var=SimpleNamespace(get=lambda: "10"),
        batch_api_var=SimpleNamespace(get=lambda: False),
        btn_run=SimpleNamespace(configure=lambda **kw: btn_run_cfg.update(kw)),
        btn_stop=SimpleNamespace(configure=lambda **kw: btn_stop_cfg.update(kw)),
        progress_lbl=SimpleNamespace(configure=lambda **kw: progress_cfg.update(kw)),
        log_queue=Queue(),
        _append_log_text=logs.append,
        _show_translation_sample_result=lambda *a: shown_results.append(a),
        winfo_exists=lambda: False,
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    return app, btn_run_cfg, btn_stop_cfg, progress_cfg, logs, shown_results


def test_stop_translation_cancels_active_sample_and_guards_reentry(monkeypatch):
    terminated = []
    logs = []
    stop_cfg = {}
    progress_cfg = {}

    class FakeProc:
        def poll(self):
            return None

        def terminate(self):
            assert stop_cfg.get("state") == gui.tk.DISABLED
            terminated.append(True)

    app = SimpleNamespace(
        queue_running=False,
        plan_preview_running=False,
        sample_running=True,
        stop_requested=False,
        pause_requested=False,
        running_proc=FakeProc(),
        btn_stop=SimpleNamespace(configure=lambda **kw: stop_cfg.update(kw)),
        progress_lbl=SimpleNamespace(configure=lambda **kw: progress_cfg.update(kw)),
        log=logs.append,
    )

    asked = []
    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda *a, **kw: asked.append((a, kw)) or True,
    )

    gui.TranslatorApp.stop_translation(app)
    assert asked == []
    assert app.stop_requested is True
    assert stop_cfg["state"] == gui.tk.DISABLED
    assert progress_cfg["text"] == "Cancelando amostra..."
    assert terminated == [True]
    assert any(
        "[CANCELADO] Amostra interrompida pelo usuário." in line for line in logs
    )

    # Re-entry guard: calling again does not terminate or log a second time
    gui.TranslatorApp.stop_translation(app)
    assert terminated == [True]
    assert len(logs) == 1


def test_start_sample_preview_cancel_suppresses_error_and_restores_controls(
    tmp_path, monkeypatch
):
    book = tmp_path / "demo.epub"
    book.write_bytes(b"epub")
    app, btn_run_cfg, btn_stop_cfg, progress_cfg, logs, shown_results = (
        _make_headless_sample_app(book)
    )

    started = threading.Event()
    terminated_ev = threading.Event()
    errors = []
    warnings = []
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda title, msg: errors.append((title, msg))
    )
    monkeypatch.setattr(
        gui.messagebox, "showwarning", lambda title, msg: warnings.append((title, msg))
    )

    class BlockingProc:
        def __init__(self):
            self.returncode = None

        def poll(self):
            return self.returncode

        def terminate(self):
            self.returncode = -15
            terminated_ev.set()

    def fake_run_process(cmd, index_or_path, env=None, line_hook=None):
        proc = BlockingProc()
        app.running_proc = proc
        started.set()
        assert terminated_ev.wait(timeout=5.0)
        app.running_proc = None
        return False, None

    app._run_process = fake_run_process

    gui.TranslatorApp.start_sample_preview(app)
    assert started.wait(timeout=5.0)
    assert app.sample_running is True
    assert btn_run_cfg.get("state") == gui.tk.DISABLED
    assert btn_run_cfg.get("bg") == gui.ACTION_BTN_DISABLED_BG
    assert btn_stop_cfg.get("state") == gui.tk.NORMAL
    assert btn_stop_cfg.get("bg") == gui.ACTION_BTN_STOP_BG
    assert btn_stop_cfg.get("fg") == gui.ACTION_BTN_STOP_FG
    assert isinstance(app.running_proc, BlockingProc)

    gui.TranslatorApp.stop_translation(app)

    deadline = time.monotonic() + 5.0
    while (
        app.sample_running or app.running_proc is not None
    ) and time.monotonic() < deadline:
        gui.TranslatorApp._drain_log_queue(app)
        time.sleep(0.01)

    assert app.sample_running is False
    assert app.stop_requested is False
    assert app.running_proc is None
    assert btn_run_cfg.get("state") == gui.tk.NORMAL
    assert btn_run_cfg.get("bg") == gui.ACTION_BTN_RUN_BG
    assert btn_run_cfg.get("fg") == gui.ACTION_BTN_RUN_FG
    assert btn_stop_cfg.get("state") == gui.tk.DISABLED
    assert btn_stop_cfg.get("bg") == gui.ACTION_BTN_DISABLED_BG
    assert progress_cfg.get("text") == ""
    assert errors == []
    assert warnings == []
    assert shown_results == []
    assert any("[CANCELADO] Amostra interrompida pelo usuário." in c for c in logs)


def test_on_close_sets_stop_requested_and_terminates_active_sample(monkeypatch):
    saved_queue = []
    saved_completed = []
    destroyed = []
    prompts = []
    answer = {"value": False}

    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda title, msg, **kw: (prompts.append((title, msg, kw)), answer["value"])[1],
    )
    monkeypatch.setattr(gui, "save_queue_state", lambda q: saved_queue.append(list(q)))
    monkeypatch.setattr(
        gui, "save_completed_state", lambda c: saved_completed.append(list(c))
    )

    events = []

    class FakeProc:
        def poll(self):
            return None

        def terminate(self):
            events.append(("terminate", app.stop_requested))

    app = SimpleNamespace(
        queue_running=False,
        sample_running=True,
        plan_preview_running=False,
        gdrive_uploading=False,
        stop_requested=False,
        pause_requested=False,
        running_proc=FakeProc(),
        book_queue=[{"path": "a.epub", "status": gui.STATUS_PENDENTE}],
        completed_books=[],
        destroy=lambda: destroyed.append(True),
    )

    # Declining keeps the window open and leaves stop_requested False
    gui.TranslatorApp.on_close(app)
    assert len(prompts) == 1
    assert app.stop_requested is False
    assert events == []
    assert destroyed == []

    # Confirming sets stop_requested before terminating running_proc
    answer["value"] = True
    gui.TranslatorApp.on_close(app)
    assert len(prompts) == 2
    assert app.stop_requested is True
    assert events == [("terminate", True)]
    assert len(saved_queue) == 1
    assert len(saved_completed) == 1
    assert destroyed == [True]


def test_start_sample_preview_cancel_end_to_end_via_stop_button(
    gui_app, tmp_path, monkeypatch
):
    book = tmp_path / "slow_sample.epub"
    book.write_bytes(b"epub")
    errors = []
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda title, msg: errors.append((title, msg))
    )
    monkeypatch.setattr(
        gui,
        "build_translate_command",
        lambda *_a, **_kw: [sys.executable, "-c", "import time; time.sleep(30)"],
    )

    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.key_var.set("sk-test")
    gui_app.book_queue = [
        {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app._refresh_queue_view()
    gui_app.queue_listbox.selection_set(0)
    gui_app._sync_queue_toolbar_state()
    gui_app.update()

    gui_app.start_sample_preview()

    spawn_deadline = time.monotonic() + 5.0
    while gui_app.running_proc is None and time.monotonic() < spawn_deadline:
        gui_app.update()
        time.sleep(0.02)

    proc = gui_app.running_proc
    assert proc is not None
    assert gui_app.sample_running is True
    assert str(gui_app.btn_stop.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_stop.cget("bg")) == gui.ACTION_BTN_STOP_BG
    assert str(gui_app.btn_run.cget("state")) == tk.DISABLED

    t0 = time.monotonic()
    gui_app.btn_stop.invoke()

    cancel_deadline = time.monotonic() + 5.0
    while gui_app.sample_running and time.monotonic() < cancel_deadline:
        gui_app._drain_log_queue()
        gui_app.update()
        time.sleep(0.02)

    elapsed = time.monotonic() - t0
    assert elapsed < 3.0
    assert gui_app.sample_running is False
    assert gui_app.stop_requested is False
    assert gui_app.running_proc is None
    assert proc.poll() is not None
    assert str(gui_app.btn_stop.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_run.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_run.cget("bg")) == gui.ACTION_BTN_RUN_BG
    assert gui_app.progress_lbl.cget("text") == ""
    assert errors == []
