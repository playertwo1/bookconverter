"""Testes unitarios e de integracao Tk para o botao e modal Ver Plano (--plan-dry-run)."""

import shutil
import sys
import time
import tkinter as tk
from pathlib import Path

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
    assert cmd[cmd.index("--exclude_translate_tags") + 1] == "code,pre"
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
