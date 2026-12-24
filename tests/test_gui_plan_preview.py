"""Testes unitarios e de integracao Tk para o botao e modal Ver Plano (--plan-dry-run)."""

import shutil
import subprocess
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

ROOT = Path(__file__).resolve().parents[1]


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


# ---------------------------------------------------------------------------
# Pure unit tests (sem Tk)
# ---------------------------------------------------------------------------


def test_build_plan_dry_run_command_forwards_filters_context_and_batching():
    cmd = gui.build_plan_dry_run_command(
        "/usr/bin/python3",
        "/books/demo.epub",
        engine="OpenAI (API Key)",
        lang="pt-br",
        model="gpt-5-mini",
        only_filelist="chap1.xhtml, chap2.xhtml",
        exclude_filelist="toc.xhtml",
        exclude_translate_tags="code,pre",
        context_mode="session",
        accumulated_num=1600,
        max_batch_units=20,
        poetry_group_size=6,
    )
    assert "--plan-dry-run" in cmd
    assert "--key" not in cmd
    assert cmd[cmd.index("--book_name") + 1] == "/books/demo.epub"
    assert cmd[cmd.index("--api_format") + 1] == "openai"
    assert cmd[cmd.index("--model") + 1] == "gpt-5-mini"
    assert cmd[cmd.index("--only_filelist") + 1] == "chap1.xhtml,chap2.xhtml"
    assert cmd[cmd.index("--exclude_filelist") + 1] == "toc.xhtml"
    assert cmd[cmd.index("--exclude-translate-tags") + 1] == "code,pre"
    assert cmd[cmd.index("--use_context") + 1] == "session"
    assert cmd[cmd.index("--accumulated_num") + 1] == "1600"
    assert cmd[cmd.index("--max-batch-units") + 1] == "20"
    assert cmd[cmd.index("--poetry-group-size") + 1] == "6"


def test_build_plan_dry_run_command_applies_codex_and_claude_defaults_without_key():
    codex_cmd = gui.build_plan_dry_run_command(
        "python",
        "/books/novel.epub",
        engine="Codex CLI (ChatGPT Plus)",
        lang="pt-br",
        model="gpt-6.2-sol",
    )
    assert "--plan-dry-run" in codex_cmd
    assert "--key" not in codex_cmd
    assert codex_cmd[codex_cmd.index("--api_format") + 1] == "codex"
    assert codex_cmd[codex_cmd.index("--max-batch-units") + 1] == "32"
    assert codex_cmd[codex_cmd.index("--accumulated_num") + 1] == "2400"

    claude_cmd = gui.build_plan_dry_run_command(
        "python",
        "/books/novel.epub",
        engine="Claude (Anthropic API Key)",
        lang="pt-br",
        batch_api=True,
    )
    assert "--plan-dry-run" in claude_cmd
    assert "--key" not in claude_cmd
    assert claude_cmd[claude_cmd.index("--api_format") + 1] == "anthropic"
    assert "--batch-api" in claude_cmd
    assert claude_cmd[claude_cmd.index("--model") + 1] == "claude-sonnet-5"


def test_resolve_plan_preview_target_guards_non_epub_and_empty_queue():
    target, reason = gui.resolve_plan_preview_target([], ())
    assert target is None
    assert "EPUB" in reason

    queue = [
        {"path": "/books/doc.pdf", "status": gui.STATUS_PENDENTE},
        {"path": "/books/story.epub", "status": gui.STATUS_PENDENTE},
        {"path": "/books/notes.txt", "status": gui.STATUS_PENDENTE},
    ]

    # Sem selecao: usa o primeiro item (PDF -> bloqueado)
    target, reason = gui.resolve_plan_preview_target(queue, ())
    assert target is None
    assert "EPUB" in reason
    assert "PDF" in reason

    # Selecao no EPUB -> elegivel
    target, reason = gui.resolve_plan_preview_target(queue, (1,))
    assert target == queue[1]
    assert reason == ""

    # Selecao no TXT -> bloqueado
    target, reason = gui.resolve_plan_preview_target(queue, (2,))
    assert target is None
    assert "EPUB" in reason
    assert "TXT" in reason

    # EPUB como primeiro item sem selecao -> elegivel
    epub_first = [queue[1], queue[0]]
    target, reason = gui.resolve_plan_preview_target(epub_first, ())
    assert target == queue[1]
    assert reason == ""


def test_parse_plan_dry_run_output_extracts_metrics_skipped_and_fixed_layout():
    sample_output = (
        "\x1b[1;33mwarning: this is a fixed-layout (pre-paginated) EPUB — its text boxes\n"
        "are sized for the original words, so translated text may overflow or misplace.\x1b[0m\n"
        "plan grouping: budget 1200 tokens per request on a schema-verified endpoint\n"
        "Translation plan: 6 documents, 45210 chars, coverage 98.5%\n"
        "signature                               units     chars      %  sample\n"
        "block:p                                   210     44500   98.4  Hello world\n"
        "skipped characters: style=420, script=290\n"
        "batches: 210 unit(s) in 14 request(s) (<= 16 units / 1200 tokens per request)\n"
    )
    summary = gui.parse_plan_dry_run_output(sample_output)
    assert summary.documents == 6
    assert summary.total_chars == 45210
    assert summary.coverage_pct == pytest.approx(98.5)
    assert summary.skipped_summary == "style=420, script=290"
    assert summary.skipped_totals == {"style": 420, "script": 290}
    assert summary.batched_units == 210
    assert summary.estimated_requests == 14
    assert summary.batch_limit == "<= 16 units / 1200 tokens per request"
    assert "fixed-layout (pre-paginated) EPUB" in summary.fixed_layout_warning
    assert "overflow or misplace" in summary.fixed_layout_warning
    assert "\x1b[" not in summary.raw_output


# ---------------------------------------------------------------------------
# Tk GUI tests (pulados automaticamente sem display)
# ---------------------------------------------------------------------------


def test_plan_preview_button_layout_and_state_sync(gui_app):
    # Fits at 700x580 under 1.0x and 1.5x DPI scaling beside btn_sample
    base_scaling = float(gui_app.tk.call("tk", "scaling"))
    for scale_factor in (1.0, 1.5):
        gui_app.tk.call("tk", "scaling", base_scaling * scale_factor)
        gui_app.geometry("700x580")
        gui_app.update()
        bf_right = gui_app.btn_frame.winfo_rootx() + gui_app.btn_frame.winfo_width()
        assert (
            gui_app.btn_plan_preview.winfo_rootx()
            >= gui_app.btn_sample.winfo_rootx() + gui_app.btn_sample.winfo_width() - 1
        )
        assert (
            gui_app.btn_plan_preview.winfo_rootx()
            + gui_app.btn_plan_preview.winfo_width()
            <= bf_right + 2
        )
        assert (
            gui_app.btn_stop.winfo_rootx() + gui_app.btn_stop.winfo_width()
            <= bf_right + 2
        )
    gui_app.tk.call("tk", "scaling", base_scaling)

    # Fila vazia -> desabilitado com tooltip explicativo
    assert str(gui_app.btn_plan_preview.cget("state")) == tk.DISABLED
    assert "EPUB" in gui_app._plan_preview_tooltip.text

    # Adiciona EPUB e PDF na fila -> primeiro e EPUB, logo habilitado sem selecao
    gui_app.book_queue = [
        {"path": "/tmp/a.epub", "status": gui.STATUS_PENDENTE, "percent": None},
        {"path": "/tmp/b.pdf", "status": gui.STATUS_PENDENTE, "percent": None},
    ]
    gui_app._refresh_queue_view()
    gui_app.update()
    assert str(gui_app.btn_plan_preview.cget("state")) == tk.NORMAL
    assert "a.epub" in gui_app._plan_preview_tooltip.text

    # Selecionar PDF -> desabilitado com tooltip claro sobre EPUB
    gui_app.queue_listbox.selection_clear(0, tk.END)
    gui_app.queue_listbox.selection_set(1)
    gui_app._sync_queue_toolbar_state()
    gui_app.update()
    assert str(gui_app.btn_plan_preview.cget("state")) == tk.DISABLED
    assert "EPUB" in gui_app._plan_preview_tooltip.text

    # Voltar para o EPUB -> habilitado novamente
    gui_app.queue_listbox.selection_clear(0, tk.END)
    gui_app.queue_listbox.selection_set(0)
    gui_app._sync_queue_toolbar_state()
    gui_app.update()
    assert str(gui_app.btn_plan_preview.cget("state")) == tk.NORMAL

    # Durante traducao ativa -> desabilitado; ao finalizar -> reabilitado
    gui_app.queue_running = True
    gui_app._set_controls_locked(True)
    assert str(gui_app.btn_plan_preview.cget("state")) == tk.DISABLED

    gui_app.queue_running = False
    gui_app._set_controls_locked(False)
    assert str(gui_app.btn_plan_preview.cget("state")) == tk.NORMAL


def test_plan_preview_dialog_renders_fixed_layout_banner_and_copy(gui_app):
    summary = gui.parse_plan_dry_run_output(
        "warning: this is a fixed-layout (pre-paginated) EPUB — translated text may overflow.\n"
        "Translation plan: 3 documents, 12345 chars, coverage 95.0%\n"
        "signature                               units     chars      %  sample\n"
        "block:p                                    40     11700   94.8  Sample text\n"
        "skipped characters: svg=645\n"
        "batches: 40 unit(s) in 5 request(s) (<= 16 units / 1200 tokens per request)\n"
    )
    dlg = gui.PlanPreviewDialog(gui_app, "/tmp/comic.epub", summary)
    try:
        dlg.update()
        assert dlg.fixed_layout_banner is not None
        assert dlg.metrics_labels["documents"].cget("text") == "3"
        assert dlg.metrics_labels["chars"].cget("text") == "12.345"
        assert dlg.metrics_labels["coverage"].cget("text") == "95.0%"
        assert "svg=645" in dlg.metrics_labels["skipped"].cget("text")
        assert dlg.metrics_labels["requests"].cget("text") == "5"
        assert str(dlg.report_text.cget("state")) == tk.DISABLED
        assert "block:p" in dlg.report_text.get("1.0", "end-1c")

        dlg.copy_report()
        assert "Translation plan: 3 documents" in dlg.clipboard_get()
        assert dlg.copy_status_lbl.cget("text") != ""
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_start_plan_preview_zero_key_end_to_end_preserves_queue_status(
    gui_app, tmp_path, monkeypatch
):
    src_epub = ROOT / "test_books" / "Liber_Esther.epub"
    book_copy = tmp_path / "Liber_Esther.epub"
    shutil.copy2(src_epub, book_copy)

    # Garante execucao usando o mesmo Python do teste e sem qualquer API Key
    monkeypatch.setattr(gui, "VENV_PYTHON", sys.executable)
    for env_key in (
        "OPENAI_API_KEY",
        "BBM_OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "BBM_API_KEY",
    ):
        monkeypatch.delenv(env_key, raising=False)

    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.key_var.set("")
    gui_app.book_queue = [
        {"path": str(book_copy), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app._refresh_queue_view()
    gui_app.queue_listbox.selection_set(0)
    gui_app._sync_queue_toolbar_state()
    gui_app.update()

    gui_app.start_plan_preview()

    deadline = time.monotonic() + 30.0
    while (
        gui_app.plan_preview_running or gui_app._plan_preview_dialog is None
    ) and time.monotonic() < deadline:
        gui_app._drain_log_queue()
        gui_app.update()
        time.sleep(0.05)

    assert not gui_app.plan_preview_running
    dlg = gui_app._plan_preview_dialog
    assert dlg is not None and dlg.winfo_exists()
    try:
        assert dlg.summary.documents == 4
        assert dlg.summary.total_chars == 68102
        assert dlg.summary.coverage_pct == pytest.approx(100.0)
        assert dlg.summary.estimated_requests is not None
        assert dlg.summary.estimated_requests > 0
        assert dlg.fixed_layout_banner is None
        # Fila nao foi mutada nem marcada como traduzida
        assert gui_app.book_queue[0]["status"] == gui.STATUS_PENDENTE
        assert gui_app.book_queue[0]["percent"] is None
        assert "translated_path" not in gui_app.book_queue[0]
        assert gui_app.completed_books == []
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def _make_headless_plan_preview_app(book_path):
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
        running_proc=None,
        book_queue=[
            {"path": str(book_path), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        completed_books=[],
        engine_var=SimpleNamespace(get=lambda: "OpenAI (API Key)"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: ""),
        model_var=SimpleNamespace(get=lambda: ""),
        prompt_var=SimpleNamespace(get=lambda: ""),
        batch_api_var=SimpleNamespace(get=lambda: False),
        btn_run=SimpleNamespace(configure=lambda **kw: btn_run_cfg.update(kw)),
        btn_stop=SimpleNamespace(configure=lambda **kw: btn_stop_cfg.update(kw)),
        progress_lbl=SimpleNamespace(configure=lambda **kw: progress_cfg.update(kw)),
        log_queue=Queue(),
        _append_log_text=logs.append,
        _show_plan_preview_result=lambda p, s: shown_results.append((p, s)),
        winfo_exists=lambda: False,
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    return app, btn_run_cfg, btn_stop_cfg, progress_cfg, logs, shown_results


def test_stop_translation_cancels_active_plan_preview_and_guards_reentry(monkeypatch):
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
        plan_preview_running=True,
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
    assert "Cancelando" in progress_cfg["text"]
    assert terminated == [True]
    assert any("CANCELADO" in line for line in logs)

    # Re-entry guard: calling again does not terminate or log a second time
    gui.TranslatorApp.stop_translation(app)
    assert terminated == [True]
    assert len(logs) == 1


def test_start_plan_preview_cancel_suppresses_error_and_restores_controls(
    tmp_path, monkeypatch
):
    book = tmp_path / "demo.epub"
    book.write_bytes(b"epub")
    app, btn_run_cfg, btn_stop_cfg, progress_cfg, logs, shown_results = (
        _make_headless_plan_preview_app(book)
    )

    started = threading.Event()
    terminated_ev = threading.Event()
    errors = []
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda title, msg, **_kw: errors.append((title, msg)),
    )

    class BlockingProc:
        def __init__(self, *args, **kwargs):
            self.returncode = None

        def poll(self):
            return self.returncode

        def terminate(self):
            self.returncode = -15
            terminated_ev.set()

        def communicate(self, timeout=None):
            assert timeout == 180
            started.set()
            assert terminated_ev.wait(timeout=5.0)
            return ("", None)

    monkeypatch.setattr(gui.subprocess, "Popen", BlockingProc)

    gui.TranslatorApp.start_plan_preview(app)
    assert started.wait(timeout=5.0)
    assert app.plan_preview_running is True
    assert btn_stop_cfg.get("state") == gui.tk.NORMAL
    assert btn_run_cfg.get("state") == gui.tk.DISABLED
    assert isinstance(app.running_proc, BlockingProc)

    gui.TranslatorApp.stop_translation(app)

    deadline = time.monotonic() + 5.0
    while (
        app.plan_preview_running or app.running_proc is not None
    ) and time.monotonic() < deadline:
        gui.TranslatorApp._drain_log_queue(app)
        time.sleep(0.01)

    assert app.plan_preview_running is False
    assert app.stop_requested is False
    assert app.running_proc is None
    assert btn_stop_cfg.get("state") == gui.tk.DISABLED
    assert btn_run_cfg.get("state") == gui.tk.NORMAL
    assert progress_cfg.get("text") == ""
    assert errors == []
    assert shown_results == []
    assert any("CANCELADO" in chunk for chunk in logs)


def test_start_plan_preview_timeout_terminates_process_and_reports_error(
    tmp_path, monkeypatch
):
    book = tmp_path / "slow.epub"
    book.write_bytes(b"epub")
    app, btn_run_cfg, btn_stop_cfg, progress_cfg, logs, shown_results = (
        _make_headless_plan_preview_app(book)
    )

    errors = []
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda title, msg, **_kw: errors.append((title, msg)),
    )

    terminated = []
    timeouts_seen = []

    class TimeoutProc:
        def __init__(self, cmd, **kwargs):
            self.cmd = cmd
            self.returncode = None
            self.calls = 0

        def poll(self):
            return self.returncode

        def terminate(self):
            terminated.append(True)
            self.returncode = -15

        def communicate(self, timeout=None):
            timeouts_seen.append(timeout)
            self.calls += 1
            if self.calls == 1:
                raise subprocess.TimeoutExpired(self.cmd, timeout)
            return ("partial output\n", None)

    monkeypatch.setattr(gui.subprocess, "Popen", TimeoutProc)

    gui.TranslatorApp.start_plan_preview(app)

    deadline = time.monotonic() + 5.0
    while (
        app.plan_preview_running or app.running_proc is not None
    ) and time.monotonic() < deadline:
        gui.TranslatorApp._drain_log_queue(app)
        time.sleep(0.01)

    assert timeouts_seen[0] == 180
    assert terminated == [True]
    assert app.plan_preview_running is False
    assert app.running_proc is None
    assert btn_stop_cfg.get("state") == gui.tk.DISABLED
    assert btn_run_cfg.get("state") == gui.tk.NORMAL
    assert progress_cfg.get("text") == ""
    assert shown_results == []
    assert len(errors) == 1
    assert "180s" in errors[0][1]
    assert any("partial output" in chunk for chunk in logs)


def test_on_close_prompts_and_terminates_active_plan_preview(monkeypatch):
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

    terminated = []

    class FakeProc:
        def poll(self):
            return None

        def terminate(self):
            terminated.append(True)

    app = SimpleNamespace(
        queue_running=False,
        sample_running=False,
        plan_preview_running=True,
        gdrive_uploading=True,
        stop_requested=False,
        pause_requested=False,
        running_proc=FakeProc(),
        book_queue=[{"path": "a.epub", "status": gui.STATUS_PENDENTE}],
        completed_books=[],
        destroy=lambda: destroyed.append(True),
    )

    # Declining keeps the window open and leaves the plan preview running
    gui.TranslatorApp.on_close(app)
    assert len(prompts) == 1
    assert prompts[0][0] == "Fechar aplicativo"
    assert "pr\u00e9via do plano" in prompts[0][1].lower()
    assert "Google Drive" in prompts[0][1]
    assert prompts[0][2].get("default") == gui.messagebox.NO
    assert terminated == []
    assert app.stop_requested is False
    assert saved_queue == []
    assert saved_completed == []
    assert destroyed == []

    # Confirming terminates the child process, saves state, and destroys the window
    answer["value"] = True
    gui.TranslatorApp.on_close(app)
    assert len(prompts) == 2
    assert terminated == [True]
    assert app.stop_requested is True
    assert len(saved_queue) == 1
    assert len(saved_completed) == 1
    assert destroyed == [True]


def test_start_plan_preview_cancel_end_to_end_via_stop_button(
    gui_app, tmp_path, monkeypatch
):
    book = tmp_path / "slow_book.epub"
    book.write_bytes(b"epub")
    errors = []
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda title, msg, **_kw: errors.append((title, msg)),
    )
    monkeypatch.setattr(
        gui,
        "build_plan_dry_run_command",
        lambda *_a, **_kw: [sys.executable, "-c", "import time; time.sleep(30)"],
    )

    gui_app.book_queue = [
        {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app._refresh_queue_view()
    gui_app.queue_listbox.selection_set(0)
    gui_app._sync_queue_toolbar_state()
    gui_app.update()

    gui_app.start_plan_preview()

    spawn_deadline = time.monotonic() + 5.0
    while gui_app.running_proc is None and time.monotonic() < spawn_deadline:
        gui_app.update()
        time.sleep(0.02)

    proc = gui_app.running_proc
    assert proc is not None
    assert gui_app.plan_preview_running is True
    assert str(gui_app.btn_stop.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_run.cget("state")) == tk.DISABLED

    t0 = time.monotonic()
    gui_app.btn_stop.invoke()

    cancel_deadline = time.monotonic() + 5.0
    while gui_app.plan_preview_running and time.monotonic() < cancel_deadline:
        gui_app._drain_log_queue()
        gui_app.update()
        time.sleep(0.02)

    elapsed = time.monotonic() - t0
    assert elapsed < 2.0
    assert gui_app.plan_preview_running is False
    assert gui_app.running_proc is None
    assert proc.poll() is not None
    assert str(gui_app.btn_stop.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_run.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_plan_preview.cget("state")) == tk.NORMAL
    assert gui_app.progress_lbl.cget("text") == ""
    assert gui_app._plan_preview_dialog is None
    assert errors == []


# ---------------------------------------------------------------------------
# Chapter picker + context mode wiring tests
# ---------------------------------------------------------------------------


def _extract_filter_and_context_args(cmd):
    extracted = {}
    for flag in ("--only_filelist", "--exclude_filelist", "--use_context"):
        if flag in cmd:
            extracted[flag] = cmd[cmd.index(flag) + 1]
    return extracted


@pytest.mark.parametrize(
    "engine,context_mode,expected_ctx",
    [
        ("OpenAI (API Key)", "window", "window"),
        ("OpenAI (API Key)", "session", "session"),
        ("Codex CLI (ChatGPT Plus)", "session", "session"),
        ("Claude (Anthropic API Key)", "session", "session"),
        ("Google Gemini API", "window", "window"),
        ("Google Gemini API", "session", None),
        ("Google Tradutor (Grátis / Sem API Key)", "window", None),
        ("Google Tradutor (Grátis / Sem API Key)", "session", None),
    ],
)
def test_translate_and_plan_dry_run_emit_identical_filter_and_context_args(
    engine, context_mode, expected_ctx
):
    common = dict(
        only_filelist="chap1.xhtml, chap2.xhtml",
        exclude_filelist="cover.xhtml",
        context_mode=context_mode,
    )
    translate_cmd = gui.build_translate_command(
        "python",
        "/books/novel.epub",
        engine,
        "pt-br",
        **common,
    )
    plan_cmd = gui.build_plan_dry_run_command(
        "python",
        "/books/novel.epub",
        engine=engine,
        lang="pt-br",
        **common,
    )
    t_args = _extract_filter_and_context_args(translate_cmd)
    p_args = _extract_filter_and_context_args(plan_cmd)
    assert t_args == p_args
    assert t_args["--only_filelist"] == "chap1.xhtml,chap2.xhtml"
    assert t_args["--exclude_filelist"] == "cover.xhtml"
    if expected_ctx is None:
        assert "--use_context" not in t_args
    else:
        assert t_args["--use_context"] == expected_ctx

    # Session mode must never combine with --parallel-workers
    if expected_ctx == "session":
        assert "--parallel-workers" not in translate_cmd


def test_build_translate_command_omits_context_when_batch_api_enabled_and_filters_on_non_epub():
    claude_batch = gui.build_translate_command(
        "python",
        "/books/novel.epub",
        "Claude (Anthropic API Key)",
        "pt-br",
        batch_api=True,
        context_mode="session",
        exclude_filelist="cover.xhtml",
    )
    claude_plan = gui.build_plan_dry_run_command(
        "python",
        "/books/novel.epub",
        engine="Claude (Anthropic API Key)",
        lang="pt-br",
        batch_api=True,
        context_mode="session",
        exclude_filelist="cover.xhtml",
    )
    assert "--batch-api" in claude_batch
    assert "--use_context" not in claude_batch
    assert _extract_filter_and_context_args(
        claude_batch
    ) == _extract_filter_and_context_args(claude_plan)

    txt_cmd = gui.build_translate_command(
        "python",
        "/books/notes.txt",
        "OpenAI (API Key)",
        "pt-br",
        only_filelist="chap1.xhtml",
        exclude_filelist="cover.xhtml",
        context_mode="window",
    )
    assert "--only_filelist" not in txt_cmd
    assert "--exclude_filelist" not in txt_cmd
    assert txt_cmd[txt_cmd.index("--use_context") + 1] == "window"


def test_inspect_epub_chapters_and_filter_arg_helpers():
    src_epub = ROOT / "test_books" / "Liber_Esther.epub"
    chapters = gui.inspect_epub_chapters(str(src_epub))
    file_names = [ch.file_name for ch in chapters]
    assert len(file_names) == 4
    assert file_names[0] == "wrap0000.html"
    assert "4962171967614233750_826-0.txt.html" in file_names

    # All selected -> both empty
    assert gui.compute_chapter_filter_args(file_names, file_names) == ("", "")

    # Majority selected (3 of 4) -> shorter exclude_filelist
    only_csv, exclude_csv = gui.compute_chapter_filter_args(file_names, file_names[1:])
    assert only_csv == ""
    assert exclude_csv == "wrap0000.html"
    assert (
        gui.resolve_selected_chapters(
            file_names, only_filelist=only_csv, exclude_filelist=exclude_csv
        )
        == file_names[1:]
    )

    # Half or fewer selected (1 of 4) -> only_filelist
    only_csv2, exclude_csv2 = gui.compute_chapter_filter_args(
        file_names, [file_names[1]]
    )
    assert only_csv2 == file_names[1]
    assert exclude_csv2 == ""
    assert gui.resolve_selected_chapters(
        file_names, only_filelist=only_csv2, exclude_filelist=exclude_csv2
    ) == [file_names[1]]


def test_epub_chapter_picker_dialog_and_multi_book_scoping(
    gui_app, tmp_path, monkeypatch
):
    src_epub = ROOT / "test_books" / "Liber_Esther.epub"
    book_a = tmp_path / "book_a.epub"
    book_b = tmp_path / "book_b.epub"
    shutil.copy2(src_epub, book_a)
    shutil.copy2(src_epub, book_b)

    gui_app.book_queue = [
        {"path": str(book_a), "status": gui.STATUS_PENDENTE, "percent": None},
        {"path": str(book_b), "status": gui.STATUS_PENDENTE, "percent": None},
    ]
    gui_app._refresh_queue_view()
    gui_app.queue_listbox.selection_clear(0, tk.END)
    gui_app.queue_listbox.selection_set(0)
    gui_app._sync_queue_toolbar_state()
    gui_app.update()

    assert str(gui_app.btn_epub_chapters.cget("state")) == tk.NORMAL
    assert gui_app.chapter_filter_badge_lbl.cget("text") == "Todos os capítulos"

    chapters = gui.inspect_epub_chapters(str(book_a))
    dlg = gui.EpubChapterPickerDialog(gui_app, str(book_a), chapters=chapters)
    try:
        dlg.update()
        assert dlg.summary_lbl.cget("text") == "4/4 capítulos"

        # Clear all disables Apply and shows validation error
        dlg.clear_all()
        assert str(dlg.btn_apply.cget("state")) == tk.DISABLED
        assert "Selecione ao menos 1" in dlg.error_lbl.cget("text")

        # Invert selects all again, then uncheck cover wrapper
        dlg.invert_selection()
        assert str(dlg.btn_apply.cget("state")) == tk.NORMAL
        dlg.chapter_vars["wrap0000.html"].set(False)
        dlg._update_summary()
        assert dlg.summary_lbl.cget("text") == "3/4 capítulos"

        dlg._apply()
        assert dlg.result == ("", "wrap0000.html", 3, 4)
    finally:
        if dlg.winfo_exists():
            dlg.destroy()

    only_csv, exclude_csv, sel_cnt, tot_cnt = dlg.result
    gui_app._apply_chapter_filter_for_book(
        str(book_a), only_csv, exclude_csv, selected_count=sel_cnt, total_count=tot_cnt
    )
    gui_app.update()

    assert gui_app.only_filelist_var.get() == ""
    assert gui_app.exclude_filelist_var.get() == "wrap0000.html"
    assert gui_app.chapter_filter_badge_lbl.cget("text") == "3/4 capítulos"
    assert str(gui_app.btn_epub_chapters_clear.cget("state")) == tk.NORMAL

    # Switching selection to book_b must NOT carry book_a's chapter filter
    gui_app.queue_listbox.selection_clear(0, tk.END)
    gui_app.queue_listbox.selection_set(1)
    gui_app._sync_queue_toolbar_state()
    gui_app.update()
    assert gui_app.only_filelist_var.get() == ""
    assert gui_app.exclude_filelist_var.get() == ""
    assert gui_app.chapter_filter_badge_lbl.cget("text") == "Todos os capítulos"

    # Running CLI commands for book_a vs book_b applies filter ONLY to book_a
    captured_cmds = []
    monkeypatch.setattr(
        gui_app,
        "_run_process",
        lambda cmd, _idx: (captured_cmds.append(cmd) or (True, None)),
    )
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.context_mode_var.set("session")
    run_cfg = gui_app._build_run_config()

    gui_app._run_cli_book(
        str(book_a), run_cfg.engine, run_cfg.lang, "sk-test", 0, run_config=run_cfg
    )
    gui_app._run_cli_book(
        str(book_b), run_cfg.engine, run_cfg.lang, "sk-test", 1, run_config=run_cfg
    )

    assert len(captured_cmds) == 2
    assert (
        captured_cmds[0][captured_cmds[0].index("--exclude_filelist") + 1]
        == "wrap0000.html"
    )
    assert captured_cmds[0][captured_cmds[0].index("--use_context") + 1] == "session"
    assert "--exclude_filelist" not in captured_cmds[1]
    assert "--only_filelist" not in captured_cmds[1]
    assert captured_cmds[1][captured_cmds[1].index("--use_context") + 1] == "session"


def test_widget_tooltip_keyboard_focus_escape_and_edge_cases(gui_app):
    # Plan preview button carries keyboard tooltip bindings
    assert gui_app.btn_plan_preview.bind("<FocusIn>")
    assert gui_app.btn_plan_preview.bind("<FocusOut>")
    assert gui_app.btn_plan_preview.bind("<Escape>")

    # Verify real btn_plan_preview tooltip responds to FocusIn, Escape, and FocusOut
    gui_app.book_queue = [
        {"path": "/tmp/a.epub", "status": gui.STATUS_PENDENTE, "percent": None}
    ]
    gui_app._refresh_queue_view()
    gui_app._plan_preview_tooltip.delay_ms = 10
    gui_app.update()

    gui_app.btn_plan_preview.focus_force()
    gui_app.btn_plan_preview.event_generate("<FocusIn>", when="now")
    deadline = time.monotonic() + 2.0
    while (
        gui_app._plan_preview_tooltip._tip_window is None
        and time.monotonic() < deadline
    ):
        gui_app.update()
        time.sleep(0.01)
    assert gui_app._plan_preview_tooltip._tip_window is not None
    assert gui_app._plan_preview_tooltip._tip_window.winfo_exists()

    gui_app.btn_plan_preview.event_generate("<Escape>", when="now")
    gui_app.update()
    assert gui_app._plan_preview_tooltip._tip_window is None
    assert gui_app._plan_preview_tooltip._after_id is None

    # Verify add="+" preserves pre-existing bindings and handles edge cases
    events_seen = []
    win = tk.Toplevel(gui_app)
    try:
        btn = tk.Button(win, text="Teste Tooltip")
        btn.bind("<FocusIn>", lambda _e: events_seen.append("focus_in"), add="+")
        btn.bind("<FocusOut>", lambda _e: events_seen.append("focus_out"), add="+")
        btn.bind("<Escape>", lambda _e: events_seen.append("escape"), add="+")
        btn.pack()
        win.update()

        tooltip = gui.WidgetTooltip(btn, "Dica acessivel por teclado", delay_ms=10)

        # FocusIn schedules and shows tooltip without overwriting existing bindings
        btn.event_generate("<FocusIn>", when="now")
        win.update()
        assert "focus_in" in events_seen
        assert tooltip._after_id is not None or tooltip._tip_window is not None

        deadline = time.monotonic() + 2.0
        while tooltip._tip_window is None and time.monotonic() < deadline:
            win.update()
            time.sleep(0.01)
        assert tooltip._tip_window is not None
        assert tooltip._tip_window.winfo_exists()

        # Escape dismisses visible tooltip while preserving existing binding
        btn.focus_force()
        win.update()
        btn.event_generate("<Escape>", when="now")
        win.update()
        assert "escape" in events_seen
        assert tooltip._tip_window is None
        assert tooltip._after_id is None

        # FocusIn -> show -> FocusOut hides tooltip while preserving existing binding
        btn.event_generate("<FocusIn>", when="now")
        deadline = time.monotonic() + 2.0
        while tooltip._tip_window is None and time.monotonic() < deadline:
            win.update()
            time.sleep(0.01)
        assert tooltip._tip_window is not None

        btn.event_generate("<FocusOut>", when="now")
        win.update()
        assert "focus_out" in events_seen
        assert tooltip._tip_window is None
        assert tooltip._after_id is None

        # Empty message ignores FocusIn
        tooltip.set_text("")
        btn.event_generate("<FocusIn>", when="now")
        win.update()
        assert tooltip._after_id is None
        assert tooltip._tip_window is None

        # Destroyed widget ignores _schedule safely
        tooltip.set_text("Texto apos destruir")
        btn.destroy()
        win.update()
        tooltip._schedule()
        assert tooltip._after_id is None
        assert tooltip._tip_window is None
    finally:
        if win.winfo_exists():
            win.destroy()


# ---------------------------------------------------------------------------
# EPUB chapter inspection cache, fast ZIP scanner parity, and async dispatch
# ---------------------------------------------------------------------------


def _write_minimal_epub(
    epub_path,
    *,
    chapters_spec,
    use_nav=False,
    include_container=True,
    encoding="utf-8",
):
    """Cria um EPUB sintetico valido (ou propositalmente malformado) para testes."""
    import zipfile

    manifest_lines = []
    spine_lines = []
    ncx_points = []
    nav_links = []

    if use_nav:
        manifest_lines.append(
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
        )
    else:
        manifest_lines.append(
            '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
        )

    for idx, spec in enumerate(chapters_spec, start=1):
        fname = spec["file_name"]
        item_id = f"ch{idx}"
        manifest_lines.append(
            f'<item id="{item_id}" href="{fname}" media-type="application/xhtml+xml"/>'
        )
        if spec.get("in_spine", True):
            spine_lines.append(f'<itemref idref="{item_id}"/>')
        toc_title = spec.get("toc_title")
        if toc_title:
            ncx_points.append(
                f'<navPoint id="np{idx}" playOrder="{idx}">'
                f"<navLabel><text>{toc_title}</text></navLabel>"
                f'<content src="{fname}"/>'
                "</navPoint>"
            )
            nav_links.append(f'<li><a href="{fname}">{toc_title}</a></li>')

    spine_attr = "" if use_nav else ' toc="ncx"'
    opf_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<dc:title>Test Book</dc:title>"
        "</metadata>"
        "<manifest>" + "".join(manifest_lines) + "</manifest>"
        f"<spine{spine_attr}>" + "".join(spine_lines) + "</spine>"
        "</package>"
    )
    container_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        "<rootfiles>"
        '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
        "</rootfiles>"
        "</container>"
    )
    ncx_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
        "<navMap>" + "".join(ncx_points) + "</navMap>"
        "</ncx>"
    )
    nav_xhtml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
        "<body>"
        '<nav epub:type="toc"><ol>' + "".join(nav_links) + "</ol></nav>"
        "</body></html>"
    )

    with zipfile.ZipFile(epub_path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        if include_container:
            zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("OEBPS/content.opf", opf_xml)
        if use_nav:
            zf.writestr("OEBPS/nav.xhtml", nav_xhtml)
        else:
            zf.writestr("OEBPS/toc.ncx", ncx_xml)
        # Inclui um ativo binario para validar que o caminho rapido o ignora
        zf.writestr("OEBPS/cover.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 1024)
        for spec in chapters_spec:
            body_html = spec.get("body", "<p>Texto</p>")
            html = (
                '<?xml version="1.0" encoding="' + encoding + '"?>'
                '<html xmlns="http://www.w3.org/1999/xhtml">'
                "<head><title>Book Title</title></head>"
                f"<body>{body_html}</body></html>"
            )
            zf.writestr(f"OEBPS/{spec['file_name']}", html.encode(encoding))


def test_inspect_epub_chapters_cache_hit_and_invalidation_on_modify(
    tmp_path, monkeypatch
):
    from book_maker import gui_state

    gui_state.clear_epub_chapters_cache()
    epub_file = tmp_path / "cached.epub"
    _write_minimal_epub(
        epub_file,
        chapters_spec=[
            {
                "file_name": "ch1.xhtml",
                "toc_title": "Cap 1",
                "body": "<h1>Cap 1</h1><p>Primeiro capitulo.</p>",
            }
        ],
    )

    fast_calls = []
    real_fast = gui_state._inspect_epub_chapters_fast

    def counting_fast(path):
        fast_calls.append(path)
        return real_fast(path)

    monkeypatch.setattr(gui_state, "_inspect_epub_chapters_fast", counting_fast)

    first = gui_state.inspect_epub_chapters(str(epub_file))
    assert len(fast_calls) == 1
    assert len(first) == 1
    assert first[0].file_name == "ch1.xhtml"
    assert first[0].title == "Cap 1"

    # Mutar a lista retornada nao pode corromper o cache
    first.clear()

    # Segunda chamada no mesmo arquivo inalterado deve reutilizar o cache
    second = gui_state.inspect_epub_chapters(str(epub_file))
    assert len(fast_calls) == 1
    assert len(second) == 1
    assert second[0].file_name == "ch1.xhtml"
    assert gui_state.get_cached_epub_chapters(str(epub_file)) == second

    # Modificar o arquivo (novo conteudo / tamanho / mtime) invalida o cache
    _write_minimal_epub(
        epub_file,
        chapters_spec=[
            {
                "file_name": "ch1.xhtml",
                "toc_title": "Cap 1",
                "body": "<h1>Cap 1</h1><p>Primeiro capitulo.</p>",
            },
            {
                "file_name": "ch2.xhtml",
                "toc_title": "Cap 2",
                "body": "<h1>Cap 2</h1><p>Segundo capitulo atualizado.</p>",
            },
        ],
    )
    assert gui_state.get_cached_epub_chapters(str(epub_file)) is None

    third = gui_state.inspect_epub_chapters(str(epub_file))
    assert len(fast_calls) == 2
    assert [c.file_name for c in third] == ["ch1.xhtml", "ch2.xhtml"]


def test_inspect_epub_chapters_fast_matches_ebooklib_parity_and_nav(tmp_path):
    from book_maker import gui_state

    # Paridade exata contra ebooklib em todos os EPUBs reais de test_books/
    epub_paths = sorted((ROOT / "test_books").glob("*.epub"))
    assert epub_paths
    for epub_path in epub_paths:
        fast = gui_state._inspect_epub_chapters_fast(str(epub_path))
        slow = gui_state._inspect_epub_chapters_ebooklib(str(epub_path))
        assert fast == slow, f"Divergencia de paridade em {epub_path.name}"

    # Tambem valida EPUB 3 com NAV (sem NCX) e item fora do spine
    nav_epub = tmp_path / "epub3_nav.epub"
    _write_minimal_epub(
        nav_epub,
        use_nav=True,
        chapters_spec=[
            {
                "file_name": "intro.xhtml",
                "toc_title": "Introducao",
                "body": "<p>Ola mundo</p>",
            },
            {
                "file_name": "bonus.xhtml",
                "body": "<h2>Apendice</h2><p>Extra</p>",
                "in_spine": False,
            },
        ],
    )
    fast_nav = gui_state._inspect_epub_chapters_fast(str(nav_epub))
    assert [c.file_name for c in fast_nav] == [
        "intro.xhtml",
        "nav.xhtml",
        "bonus.xhtml",
    ]
    assert fast_nav[0].title == "Introducao"
    assert fast_nav[0].in_spine is True
    assert fast_nav[2].title == "Apendice"
    assert fast_nav[2].in_spine is False


def test_inspect_epub_chapters_fast_captures_head_title_with_ebooklib_parity(tmp_path):
    import zipfile
    from book_maker import gui_state

    xhtml_head_title = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<html xmlns="http://www.w3.org/1999/xhtml">\n'
        "  <head>\n"
        "    <title>Chapter One: The Beginning</title>\n"
        "    <style>p { color: red; }</style>\n"
        "  </head>\n"
        "  <body>\n"
        "    <p>Hello world text.</p>\n"
        "  </body>\n"
        "</html>\n"
    ).encode("utf-8")

    # Direct parser parity check: title comes from <head><title>, char count excludes <head>
    fast_title, fast_chars = gui_state._extract_html_title_and_chars_fast(
        xhtml_head_title
    )
    bs_title, bs_chars = gui_state._extract_html_title_and_chars(xhtml_head_title)
    assert fast_title == "Chapter One: The Beginning"
    assert fast_chars == len("Hello world text.")
    assert (fast_title, fast_chars) == (bs_title, bs_chars)

    # Edge cases: h1 takes precedence over <head><title>, first <title> wins,
    # <rt>/<rp> skipped inside <title>, and <head> text excluded when <body> is absent
    xhtml_precedence = (
        "<html><head><title>Head Title</title><title>Second Title</title></head>"
        "<body><h1>Visible Heading</h1><p>Body</p></body></html>"
    ).encode("utf-8")
    assert gui_state._extract_html_title_and_chars_fast(xhtml_precedence) == (
        "Visible Heading",
        len("Visible Heading Body"),
    )

    xhtml_first_title_no_body = (
        "<html><head><title>First Title</title>"
        "<title>Second</title><style>.x{}</style></head>"
        "<p>No <ruby>Kanji<rp>(</rp><rt>furigana</rt><rp>)</rp></ruby> body</p></html>"
    ).encode("utf-8")
    t_no_body, c_no_body = gui_state._extract_html_title_and_chars_fast(
        xhtml_first_title_no_body
    )
    assert t_no_body == "First Title"
    assert c_no_body == len("No Kanji body")

    # Full EPUB parity test: chapter with no TOC entry, no h1-h3, and a <head><title>
    epub_path = tmp_path / "head_title_only.epub"
    with zipfile.ZipFile(epub_path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0" encoding="utf-8"?>'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            "<rootfiles>"
            '<rootfile full-path="content.opf" media-type="application/oebps-package+xml"/>'
            "</rootfiles></container>",
        )
        zf.writestr(
            "content.opf",
            '<?xml version="1.0" encoding="utf-8"?>'
            '<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="uid">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            "<dc:title>Book</dc:title><dc:language>en</dc:language>"
            '<dc:identifier id="uid">id-1</dc:identifier>'
            "</metadata>"
            "<manifest>"
            '<item id="ch1" href="ch1.xhtml" media-type="application/xhtml+xml"/>'
            "</manifest>"
            '<spine><itemref idref="ch1"/></spine>'
            "</package>",
        )
        zf.writestr("ch1.xhtml", xhtml_head_title)

    fast_chapters = gui_state._inspect_epub_chapters_fast(str(epub_path))
    ebooklib_chapters = gui_state._inspect_epub_chapters_ebooklib(str(epub_path))
    assert len(fast_chapters) == 1
    assert fast_chapters[0].title == "Chapter One: The Beginning"
    assert fast_chapters[0].char_count == len("Hello world text.")
    assert fast_chapters == ebooklib_chapters


def test_inspect_epub_chapters_falls_back_to_ebooklib_on_malformed_or_non_utf8(
    tmp_path, monkeypatch
):
    from book_maker import gui_state

    gui_state.clear_epub_chapters_cache()

    # 1) XHTML em latin-1 (nao UTF-8) aciona fallback ebooklib
    latin1_epub = tmp_path / "latin1.epub"
    _write_minimal_epub(
        latin1_epub,
        encoding="latin-1",
        chapters_spec=[
            {
                "file_name": "cap1.xhtml",
                "toc_title": "Capitulo",
                "body": "<h1>Aten\u00e7\u00e3o</h1><p>Caf\u00e9 com p\u00e3o.</p>",
            }
        ],
    )
    fallback_calls = []
    real_fallback = gui_state._inspect_epub_chapters_ebooklib

    def spy_fallback(path):
        fallback_calls.append(path)
        return real_fallback(path)

    monkeypatch.setattr(gui_state, "_inspect_epub_chapters_ebooklib", spy_fallback)

    chapters = gui_state.inspect_epub_chapters(str(latin1_epub))
    assert len(fallback_calls) == 1
    assert [c.file_name for c in chapters] == ["cap1.xhtml"]
    assert chapters[0].char_count > 0

    # 2) EPUB sem META-INF/container.xml tambem cai no fallback
    no_container = tmp_path / "broken.epub"
    _write_minimal_epub(
        no_container,
        include_container=False,
        chapters_spec=[{"file_name": "ch1.xhtml", "body": "<p>Oi</p>"}],
    )
    sentinel = [gui_state.EpubChapterInfo(file_name="fallback.xhtml", title="Fallback")]
    monkeypatch.setattr(
        gui_state, "_inspect_epub_chapters_ebooklib", lambda _p: list(sentinel)
    )
    assert gui_state.inspect_epub_chapters(str(no_container)) == sentinel


def test_open_chapter_picker_offloads_to_worker_and_guards_reentry_and_close(
    tmp_path, monkeypatch
):
    book = tmp_path / "slow.epub"
    book.write_bytes(b"epub")

    inspect_started = threading.Event()
    release_inspect = threading.Event()
    inspect_threads = []
    scheduled_callbacks = []
    opened_dialogs = []
    errors = []
    progress_state = {"text": ""}
    btn_state = {}

    def slow_inspect(path):
        inspect_threads.append(threading.current_thread())
        inspect_started.set()
        assert release_inspect.wait(timeout=5.0)
        return [
            gui.EpubChapterInfo(
                file_name="ch1.xhtml", title="Capitulo 1", char_count=120
            )
        ]

    monkeypatch.setattr(gui, "inspect_epub_chapters", slow_inspect)
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda title, msg, **_kw: errors.append((title, msg)),
    )

    class FakeDialog:
        def __init__(self, app, book_path, chapters=None, **_kw):
            self.app = app
            self.book_path = book_path
            self.chapters = list(chapters or ())
            self.result = None
            opened_dialogs.append(self)

    monkeypatch.setattr(gui, "EpubChapterPickerDialog", FakeDialog)

    app = SimpleNamespace(
        _controls_locked=False,
        queue_running=False,
        queue_checking=False,
        sample_running=False,
        plan_preview_running=False,
        chapter_picker_loading=False,
        _closing=False,
        book_queue=[{"path": str(book), "status": gui.STATUS_PENDENTE}],
        queue_listbox=SimpleNamespace(curselection=lambda: (0,)),
        btn_epub_chapters=SimpleNamespace(configure=lambda **kw: btn_state.update(kw)),
        progress_lbl=SimpleNamespace(
            configure=lambda **kw: progress_state.update(kw),
            cget=lambda key: progress_state.get(key, ""),
        ),
        after=lambda _ms, fn: scheduled_callbacks.append(fn),
        wait_window=lambda _dlg: None,
        winfo_exists=lambda: True,
    )

    # 1) open_chapter_picker retorna imediatamente sem bloquear a thread principal
    gui.TranslatorApp.open_chapter_picker(app)
    assert app.chapter_picker_loading is True
    assert btn_state.get("state") == gui.tk.DISABLED
    assert "slow.epub" in progress_state["text"]
    assert inspect_started.wait(timeout=5.0)
    assert inspect_threads[0] is not threading.current_thread()

    # 2) Clique duplicado enquanto carrega e ignorado
    gui.TranslatorApp.open_chapter_picker(app)
    assert len(inspect_threads) == 1

    # 3) Ao concluir, callback agendado via after(0, ...) abre o dialogo e restaura estado
    release_inspect.set()
    deadline = time.monotonic() + 5.0
    while not scheduled_callbacks and time.monotonic() < deadline:
        time.sleep(0.01)
    assert len(scheduled_callbacks) == 1
    scheduled_callbacks.pop(0)()

    assert app.chapter_picker_loading is False
    assert btn_state.get("state") == gui.tk.NORMAL
    assert progress_state["text"] == ""
    assert errors == []
    assert len(opened_dialogs) == 1
    assert opened_dialogs[0].chapters[0].file_name == "ch1.xhtml"

    # 4) Conclusao tardia apos fechamento da janela e ignorada com seguranca
    opened_dialogs.clear()
    app._closing = True
    gui.TranslatorApp._finish_chapter_picker_load(
        app,
        str(book),
        [gui.EpubChapterInfo(file_name="late.xhtml", title="Late")],
        None,
        status_msg="Lendo...",
    )
    assert opened_dialogs == []
    assert errors == []


def test_open_chapter_picker_cache_hit_opens_without_spawning_thread(
    tmp_path, monkeypatch
):
    from book_maker import gui_state

    gui_state.clear_epub_chapters_cache()
    book = tmp_path / "warm.epub"
    _write_minimal_epub(
        book,
        chapters_spec=[
            {
                "file_name": "ch1.xhtml",
                "toc_title": "Cap 1",
                "body": "<p>Conteudo</p>",
            }
        ],
    )
    # Aquece o cache
    warm = gui.inspect_epub_chapters(str(book))
    assert len(warm) == 1

    opened_dialogs = []

    class FakeDialog:
        def __init__(self, app, book_path, chapters=None, **_kw):
            self.chapters = list(chapters or ())
            self.result = None
            opened_dialogs.append(self)

    monkeypatch.setattr(gui, "EpubChapterPickerDialog", FakeDialog)
    monkeypatch.setattr(
        gui.threading,
        "Thread",
        lambda *a, **kw: (_ for _ in ()).throw(
            AssertionError("Nao deveria criar thread em cache hit")
        ),
    )

    app = SimpleNamespace(
        _controls_locked=False,
        queue_running=False,
        queue_checking=False,
        sample_running=False,
        plan_preview_running=False,
        chapter_picker_loading=False,
        _closing=False,
        book_queue=[{"path": str(book), "status": gui.STATUS_PENDENTE}],
        queue_listbox=SimpleNamespace(curselection=lambda: (0,)),
        wait_window=lambda _dlg: None,
    )

    gui.TranslatorApp.open_chapter_picker(app)
    assert len(opened_dialogs) == 1
    assert opened_dialogs[0].chapters == warm
    assert app.chapter_picker_loading is False
