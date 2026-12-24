"""Unit and Tk tests for shared dialog ergonomics, contrast, dynamic wrap, and clipboard handling."""

import re
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_gui_queue import gui  # noqa: E402

from book_maker import gui_dialogs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _relative_luminance(hex_color):
    hex_color = hex_color.lstrip("#")
    rgb = [int(hex_color[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast_ratio(fg_hex, bg_hex):
    l1 = _relative_luminance(fg_hex)
    l2 = _relative_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _walk_widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk_widgets(child)


def _is_descendant(widget, ancestor):
    cur = widget
    while cur is not None:
        if cur == ancestor:
            return True
        cur = getattr(cur, "master", None)
    return False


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
# Pure unit tests (run even without Tk display)
# ---------------------------------------------------------------------------


def test_no_low_contrast_gray_remains_in_gui_dialogs():
    source = (ROOT / "book_maker" / "gui_dialogs.py").read_text(encoding="utf-8")
    assert not re.search(r"""(?:foreground|fg)\s*=\s*["']gray["']""", source)
    assert gui_dialogs.MUTED_TEXT_COLOR == "#555555"
    assert _contrast_ratio(gui_dialogs.MUTED_TEXT_COLOR, "#f0f0f0") >= 4.5
    assert _contrast_ratio(gui_dialogs.ERROR_TEXT_COLOR, "#f0f0f0") >= 4.5
    assert _contrast_ratio(gui_dialogs.SUCCESS_TEXT_COLOR, "#f0f0f0") >= 4.5


def test_bind_dynamic_wrap_is_idempotent_and_enforces_min_wrap():
    bound = {}

    class _FakeContainer:
        def bind(self, seq, cb, add=None):
            bound[(seq, add)] = cb

    class _FakeLabel:
        def __init__(self, wraplength=0):
            self.wraplength = wraplength
            self.configure_calls = []

        def cget(self, key):
            assert key == "wraplength"
            return self.wraplength

        def configure(self, **kwargs):
            self.configure_calls.append(kwargs)
            self.wraplength = kwargs["wraplength"]

    container = _FakeContainer()
    label = _FakeLabel(wraplength=720)
    cb = gui_dialogs.bind_dynamic_wrap(container, label, padding=16, min_wrap=120)
    assert bound[("<Configure>", "+")] is cb

    # Unmapped / bogus widths are ignored
    cb(SimpleNamespace(width=0))
    cb(SimpleNamespace(width=1))
    assert label.configure_calls == []

    # Normal resize updates wraplength
    cb(SimpleNamespace(width=500))
    assert label.wraplength == 484
    assert len(label.configure_calls) == 1

    # Same width is idempotent (no extra configure call)
    cb(SimpleNamespace(width=500))
    assert len(label.configure_calls) == 1

    # Narrow width clamps to min_wrap
    cb(SimpleNamespace(width=100))
    assert label.wraplength == 120
    assert len(label.configure_calls) == 2

    # Same clamped width does not trigger another configure
    cb(SimpleNamespace(width=80))
    assert len(label.configure_calls) == 2


def test_plan_preview_copy_report_handles_tclerror_and_timer_lifecycle_unit():
    class _FakeStatusLabel:
        def __init__(self):
            self.text = ""
            self.foreground = ""

        def configure(self, **kwargs):
            if "text" in kwargs:
                self.text = kwargs["text"]
            if "foreground" in kwargs:
                self.foreground = kwargs["foreground"]

    scheduled = []
    cancelled = []
    should_fail = [True]

    def _after(delay_ms, fn):
        token = f"after-{len(scheduled) + 1}"
        scheduled.append((token, delay_ms, fn))
        return token

    def _clipboard_clear():
        if should_fail[0]:
            raise tk.TclError("clipboard unavailable")

    fake_dlg = SimpleNamespace(
        summary=SimpleNamespace(raw_output="plan body", plan_table=""),
        copy_status_lbl=_FakeStatusLabel(),
        _copy_status_after_id=None,
        COPY_STATUS_TIMEOUT_MS=gui_dialogs.PlanPreviewDialog.COPY_STATUS_TIMEOUT_MS,
        clipboard_clear=_clipboard_clear,
        clipboard_append=lambda _t: None,
        update_idletasks=lambda: None,
        after=_after,
        after_cancel=lambda token: cancelled.append(token),
        winfo_exists=lambda: True,
    )
    fake_dlg._cancel_copy_status_timer = lambda: (
        gui_dialogs.PlanPreviewDialog._cancel_copy_status_timer(fake_dlg)
    )
    fake_dlg._clear_copy_status = lambda: (
        gui_dialogs.PlanPreviewDialog._clear_copy_status(fake_dlg)
    )

    # 1. TclError does not propagate and shows inline error + schedules timer
    gui_dialogs.PlanPreviewDialog.copy_report(fake_dlg)
    assert "área de transferência" in fake_dlg.copy_status_lbl.text.lower()
    assert fake_dlg.copy_status_lbl.foreground == gui_dialogs.ERROR_TEXT_COLOR
    assert fake_dlg._copy_status_after_id == "after-1"
    assert scheduled[0][1] == 3000

    # 2. Second copy cancels previous timer and shows success message
    should_fail[0] = False
    gui_dialogs.PlanPreviewDialog.copy_report(fake_dlg)
    assert cancelled == ["after-1"]
    assert fake_dlg.copy_status_lbl.text == "Relatório copiado!"
    assert fake_dlg.copy_status_lbl.foreground == gui_dialogs.SUCCESS_TEXT_COLOR
    assert fake_dlg._copy_status_after_id == "after-2"

    # 3. Timer callback clears status text
    scheduled[1][2]()
    assert fake_dlg.copy_status_lbl.text == ""
    assert fake_dlg._copy_status_after_id is None


def test_chapter_picker_mousewheel_unit():
    class _FakeCanvas:
        def __init__(self, bbox, height):
            self._bbox = bbox
            self._height = height
            self.scroll_calls = []

        def bbox(self, tag):
            assert tag == "all"
            return self._bbox

        def winfo_height(self):
            return self._height

        def yview_scroll(self, delta, units):
            self.scroll_calls.append((delta, units))

    # 1. Empty canvas -> no-op
    empty_canvas = _FakeCanvas(None, 240)
    fake_empty = SimpleNamespace(_canvas=empty_canvas)
    gui_dialogs.EpubChapterPickerDialog._on_mousewheel(
        fake_empty, SimpleNamespace(delta=-120, num=None)
    )
    gui_dialogs.EpubChapterPickerDialog._on_mousewheel(
        fake_empty, SimpleNamespace(delta=0, num=5)
    )
    assert empty_canvas.scroll_calls == []

    # 2. Content fits within viewport -> no-op
    fit_canvas = _FakeCanvas((0, 0, 400, 200), 240)
    fake_fit = SimpleNamespace(_canvas=fit_canvas)
    gui_dialogs.EpubChapterPickerDialog._on_mousewheel(
        fake_fit, SimpleNamespace(delta=-120, num=None)
    )
    assert fit_canvas.scroll_calls == []

    # 3. Overflowing content -> scrolls on MouseWheel, Button-4, Button-5
    overflow_canvas = _FakeCanvas((0, 0, 400, 900), 240)
    fake_overflow = SimpleNamespace(_canvas=overflow_canvas)
    gui_dialogs.EpubChapterPickerDialog._on_mousewheel(
        fake_overflow, SimpleNamespace(delta=-120, num=None)
    )
    gui_dialogs.EpubChapterPickerDialog._on_mousewheel(
        fake_overflow, SimpleNamespace(delta=120, num=None)
    )
    gui_dialogs.EpubChapterPickerDialog._on_mousewheel(
        fake_overflow, SimpleNamespace(delta=0, num=None)
    )
    gui_dialogs.EpubChapterPickerDialog._on_mousewheel(
        fake_overflow, SimpleNamespace(delta=0, num=4)
    )
    gui_dialogs.EpubChapterPickerDialog._on_mousewheel(
        fake_overflow, SimpleNamespace(delta=0, num=5)
    )
    assert overflow_canvas.scroll_calls == [
        (1, "units"),
        (-1, "units"),
        (-1, "units"),
        (1, "units"),
    ]


def test_chapter_picker_on_cancel_guard_unit(monkeypatch):
    prompts = []
    answer = [False]
    destroyed = []

    def _fake_askyesno(title, message, **kwargs):
        prompts.append((title, message, kwargs))
        return answer[0]

    monkeypatch.setattr(gui_dialogs.messagebox, "askyesno", _fake_askyesno)

    current = ["ch1.xhtml", "ch2.xhtml"]
    fake_dlg = SimpleNamespace(
        _initial_selected=frozenset(["ch1.xhtml", "ch2.xhtml"]),
        selected_file_names=lambda: list(current),
        destroy=lambda: destroyed.append(True),
    )
    fake_dlg._has_unsaved_changes = lambda: (
        gui_dialogs.EpubChapterPickerDialog._has_unsaved_changes(fake_dlg)
    )

    # Unchanged -> destroys immediately without prompting
    gui_dialogs.EpubChapterPickerDialog._on_cancel(fake_dlg)
    assert prompts == []
    assert len(destroyed) == 1

    # Modified + declined -> prompts and stays open
    current.remove("ch2.xhtml")
    gui_dialogs.EpubChapterPickerDialog._on_cancel(fake_dlg)
    assert len(prompts) == 1
    assert prompts[0][0] == "Descartar alterações?"
    assert prompts[0][2].get("parent") is fake_dlg
    assert prompts[0][2].get("default") == gui_dialogs.messagebox.NO
    assert len(destroyed) == 1

    # Modified + confirmed -> destroys
    answer[0] = True
    gui_dialogs.EpubChapterPickerDialog._on_cancel(fake_dlg)
    assert len(prompts) == 2
    assert len(destroyed) == 2


# ---------------------------------------------------------------------------
# Tk GUI tests (skipped automatically when no display is available)
# ---------------------------------------------------------------------------


def _sample_plan_summary():
    return gui.parse_plan_dry_run_output(
        "warning: this is a fixed-layout (pre-paginated) EPUB — its text boxes "
        "are sized for the original words, so translated text may overflow or misplace.\n"
        "Translation plan: 12 documents, 123456 chars, coverage 95.0%\n"
        "signature                               units     chars      %  sample\n"
        "block:p                                   140    117000   94.8  Sample text\n"
        "skipped characters: svg=645, style=1200, script=430\n"
        "batches: 140 unit(s) in 15 request(s) (<= 16 units / 1200 tokens per request)\n"
    )


def _assert_no_gray_labels(dialog):
    for w in _walk_widgets(dialog):
        if isinstance(w, (tk.Label, ttk.Label)):
            fg = str(w.cget("foreground") or "").strip().lower()
            assert fg != "gray", f"Low-contrast 'gray' label found in {dialog}: {w}"


def _open_and_verify_modal_ergonomics(dialog, monkeypatch):
    released = []
    orig_release = dialog.grab_release

    def _track_release():
        released.append(True)
        return orig_release()

    monkeypatch.setattr(dialog, "grab_release", _track_release)

    dialog.update()
    _assert_no_gray_labels(dialog)

    # Initial focus must be inside the dialog
    focused = dialog.focus_lastfor()
    assert focused is not None and _is_descendant(focused, dialog)

    # Under Xvfb without a window manager, activate the focused child before sending Escape
    focused.focus_force()
    dialog.update()
    focused.event_generate("<Escape>")
    dialog.update()
    assert not dialog.winfo_exists()
    assert len(released) >= 1


def test_prompt_editor_dialog_ergonomics(gui_app, monkeypatch):
    dlg = gui.PromptEditorDialog(gui_app, initial_prompt="")
    try:
        dlg.update()
        assert dlg.focus_lastfor() == dlg.system_text
        _open_and_verify_modal_ergonomics(dlg, monkeypatch)
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_sample_preview_dialog_ergonomics_with_and_without_file(
    gui_app, tmp_path, monkeypatch
):
    sample_file = tmp_path / "sample_bilingual.epub"
    sample_file.write_text("epub", encoding="utf-8")

    dlg_with_file = gui.SamplePreviewDialog(
        gui_app, str(sample_file), 10, source_path=str(tmp_path / "orig.epub")
    )
    try:
        dlg_with_file.update()
        assert dlg_with_file.focus_lastfor() == dlg_with_file.btn_open_file
        _open_and_verify_modal_ergonomics(dlg_with_file, monkeypatch)
    finally:
        if dlg_with_file.winfo_exists():
            dlg_with_file.destroy()

    # Missing file disables btn_open_file, so initial focus falls back to btn_close
    dlg_missing = gui.SamplePreviewDialog(
        gui_app, str(tmp_path / "missing.epub"), 10, source_path=""
    )
    try:
        dlg_missing.update()
        assert str(dlg_missing.btn_open_file.cget("state")) == tk.DISABLED
        assert dlg_missing.focus_lastfor() == dlg_missing.btn_close
        _open_and_verify_modal_ergonomics(dlg_missing, monkeypatch)
    finally:
        if dlg_missing.winfo_exists():
            dlg_missing.destroy()


def test_plan_preview_dialog_ergonomics(gui_app, monkeypatch):
    dlg = gui.PlanPreviewDialog(gui_app, "/tmp/comic.epub", _sample_plan_summary())
    try:
        dlg.update()
        assert dlg.focus_lastfor() == dlg.btn_copy_report
        _open_and_verify_modal_ergonomics(dlg, monkeypatch)
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_pdf_epub_dialog_ergonomics_and_busy_escape_guard(
    gui_app, tmp_path, monkeypatch
):
    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n%%EOF\n")
    dlg = gui.PdfEpubDialog(gui_app, {"path": str(pdf_path)})
    try:
        dlg.update()
        _assert_no_gray_labels(dlg)
        assert dlg.grab_current() is None
        assert dlg.focus_lastfor() == dlg.pages_entry

        # Escape while busy prompts to cancel & close; declining keeps dialog open
        prompts = []
        monkeypatch.setattr(
            gui_dialogs.messagebox,
            "askyesno",
            lambda title, msg, **kw: prompts.append((title, msg, kw)) or False,
        )
        dlg.set_busy(True, "Verificando...")
        dlg.update()
        dlg.pages_entry.focus_force()
        dlg.update()
        dlg.pages_entry.event_generate("<Escape>")
        dlg.update()
        assert len(prompts) == 1
        assert prompts[0][2].get("parent") is dlg
        assert dlg.winfo_exists()

        # Once no longer busy, Escape closes cleanly
        dlg.set_busy(False)
        dlg.update()
        _open_and_verify_modal_ergonomics(dlg, monkeypatch)
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_plan_preview_dialog_dynamic_wrap_on_resize(gui_app):
    dlg = gui.PlanPreviewDialog(gui_app, "/tmp/comic.epub", _sample_plan_summary())
    try:
        dlg.geometry("760x560")
        dlg.update()
        wide_subtitle_wrap = int(float(dlg.subtitle_lbl.cget("wraplength")))
        wide_warning_wrap = int(float(dlg.fixed_layout_warning_lbl.cget("wraplength")))

        dlg.geometry("600x420")
        dlg.update()
        # Allow any queued <Configure> callbacks to settle
        dlg.update_idletasks()
        dlg.update()

        narrow_subtitle_wrap = int(float(dlg.subtitle_lbl.cget("wraplength")))
        narrow_warning_wrap = int(
            float(dlg.fixed_layout_warning_lbl.cget("wraplength"))
        )

        assert 200 <= narrow_subtitle_wrap < wide_subtitle_wrap
        assert narrow_subtitle_wrap <= dlg.subtitle_lbl.master.winfo_width()
        assert 180 <= narrow_warning_wrap < wide_warning_wrap
        assert narrow_warning_wrap <= dlg.fixed_layout_banner.winfo_width()

        for key, lbl in dlg.metrics_labels.items():
            wrap = int(float(lbl.cget("wraplength")))
            cell_width = lbl.master.winfo_width()
            assert wrap >= 80, f"{key} wrap below min_wrap: {wrap}"
            assert wrap <= max(
                80, cell_width
            ), f"{key} wrap {wrap} exceeds cell width {cell_width}"
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_plan_preview_dialog_copy_report_tclerror_and_auto_clear_tk(
    gui_app, monkeypatch
):
    dlg = gui.PlanPreviewDialog(gui_app, "/tmp/comic.epub", _sample_plan_summary())
    try:
        dlg.update()
        # 1. TclError on clipboard shows inline error instead of raising
        orig_clear = dlg.clipboard_clear

        def _boom():
            raise tk.TclError("X11 clipboard error")

        monkeypatch.setattr(dlg, "clipboard_clear", _boom)
        dlg.copy_report()
        assert "área de transferência" in dlg.copy_status_lbl.cget("text").lower()
        assert (
            str(dlg.copy_status_lbl.cget("foreground")) == gui_dialogs.ERROR_TEXT_COLOR
        )
        assert dlg._copy_status_after_id is not None

        # 2. Normal copy auto-clears after timeout
        monkeypatch.setattr(dlg, "clipboard_clear", orig_clear)
        dlg.COPY_STATUS_TIMEOUT_MS = 60
        dlg.copy_report()
        assert dlg.copy_status_lbl.cget("text") == "Relatório copiado!"
        assert (
            str(dlg.copy_status_lbl.cget("foreground"))
            == gui_dialogs.SUCCESS_TEXT_COLOR
        )

        deadline = time.monotonic() + 2.0
        while dlg.copy_status_lbl.cget("text") != "" and time.monotonic() < deadline:
            dlg.update()
            time.sleep(0.02)
        assert dlg.copy_status_lbl.cget("text") == ""
        assert dlg._copy_status_after_id is None

        # 3. Destroy cancels any pending timer cleanly
        dlg.COPY_STATUS_TIMEOUT_MS = 3000
        dlg.copy_report()
        pending_id = dlg._copy_status_after_id
        assert pending_id is not None
        cancelled = []
        orig_cancel = dlg.after_cancel

        def _track_cancel(after_id):
            cancelled.append(after_id)
            return orig_cancel(after_id)

        monkeypatch.setattr(dlg, "after_cancel", _track_cancel)
        dlg.destroy()
        assert pending_id in cancelled
        assert dlg._copy_status_after_id is None
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_prompt_editor_dialog_shows_initial_load_errors(gui_app, tmp_path):
    # 1. Missing file path shows validation error in error_lbl
    missing_path = str(tmp_path / "does_not_exist.json")
    dlg_missing = gui.PromptEditorDialog(gui_app, initial_prompt=missing_path)
    try:
        dlg_missing.update()
        err_text = dlg_missing.error_lbl.cget("text")
        assert err_text != ""
        assert "não encontrado" in err_text.lower()
        assert str(dlg_missing.error_lbl.cget("foreground")) == (
            gui_dialogs.ERROR_TEXT_COLOR
        )
    finally:
        if dlg_missing.winfo_exists():
            dlg_missing.destroy()

    # 2. Invalid prompt text (missing {text} placeholder) shows validation error
    dlg_invalid = gui.PromptEditorDialog(
        gui_app, initial_prompt='{"user": "Translate without placeholder"}'
    )
    try:
        dlg_invalid.update()
        err_text = dlg_invalid.error_lbl.cget("text")
        assert "{text}" in err_text
    finally:
        if dlg_invalid.winfo_exists():
            dlg_invalid.destroy()

    # 3. Default prompt label shows no error
    dlg_default = gui.PromptEditorDialog(
        gui_app, initial_prompt=gui.PROMPT_DEFAULT_LABEL
    )
    try:
        dlg_default.update()
        assert dlg_default.error_lbl.cget("text") == ""
    finally:
        if dlg_default.winfo_exists():
            dlg_default.destroy()


def test_prompt_editor_dialog_closes_without_confirm_when_unmodified(
    gui_app, monkeypatch
):
    ask_calls = []

    def _unexpected_ask(*args, **kwargs):
        ask_calls.append((args, kwargs))
        return True

    monkeypatch.setattr(gui_dialogs.messagebox, "askyesno", _unexpected_ask)

    # Cancel button on unmodified dialog closes immediately
    dlg_cancel = gui.PromptEditorDialog(gui_app, initial_prompt="")
    try:
        dlg_cancel.update()
        dlg_cancel.btn_cancel.invoke()
        dlg_cancel.update()
        assert not dlg_cancel.winfo_exists()
    finally:
        if dlg_cancel.winfo_exists():
            dlg_cancel.destroy()

    # WM_DELETE_WINDOW on unmodified dialog closes immediately
    dlg_wm = gui.PromptEditorDialog(gui_app, initial_prompt="")
    try:
        dlg_wm.update()
        dlg_wm._request_close()
        dlg_wm.update()
        assert not dlg_wm.winfo_exists()
    finally:
        if dlg_wm.winfo_exists():
            dlg_wm.destroy()

    # Reverting an edit back to initial text closes without confirmation
    dlg_revert = gui.PromptEditorDialog(gui_app, initial_prompt="")
    try:
        dlg_revert.update()
        dlg_revert.system_text.insert("1.0", "temporary")
        assert dlg_revert._has_unsaved_changes() is True
        dlg_revert.system_text.delete("1.0", "end")
        assert dlg_revert._has_unsaved_changes() is False
        dlg_revert.btn_cancel.invoke()
        dlg_revert.update()
        assert not dlg_revert.winfo_exists()
    finally:
        if dlg_revert.winfo_exists():
            dlg_revert.destroy()

    assert ask_calls == []


def test_prompt_editor_dialog_confirms_unsaved_changes_on_all_dismiss_paths(
    gui_app, monkeypatch
):
    ask_calls = []
    answer = [False]

    def _fake_askyesno(title, message, **kwargs):
        ask_calls.append((title, message, kwargs))
        return answer[0]

    monkeypatch.setattr(gui_dialogs.messagebox, "askyesno", _fake_askyesno)

    dlg = gui.PromptEditorDialog(gui_app, initial_prompt="")
    try:
        dlg.update()
        dlg.style_text.insert("1.0", "Tom literário elegante.")
        dlg.update()

        # 1. Cancel declined -> stays open with edits preserved and parented to dialog
        dlg.btn_cancel.invoke()
        dlg.update()
        assert dlg.winfo_exists()
        assert dlg.style_text.get("1.0", "end-1c") == "Tom literário elegante."
        assert len(ask_calls) == 1
        assert ask_calls[-1][2].get("parent") is dlg
        assert ask_calls[-1][2].get("default") == gui_dialogs.messagebox.NO

        # 2. Escape declined -> stays open with edits preserved
        dlg.style_text.focus_force()
        dlg.update()
        dlg.style_text.event_generate("<Escape>")
        dlg.update()
        assert dlg.winfo_exists()
        assert dlg.style_text.get("1.0", "end-1c") == "Tom literário elegante."
        assert len(ask_calls) == 2
        assert ask_calls[-1][2].get("parent") is dlg

        # 3. WM_DELETE_WINDOW declined -> stays open
        wm_handler = dlg.protocol("WM_DELETE_WINDOW")
        dlg.tk.call(wm_handler)
        dlg.update()
        assert dlg.winfo_exists()
        assert len(ask_calls) == 3

        # 4. Confirmed discard -> closes dialog cleanly
        answer[0] = True
        dlg.btn_cancel.invoke()
        dlg.update()
        assert not dlg.winfo_exists()
        assert len(ask_calls) == 4
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def _sample_chapters(count=5):
    if count == 5:
        return [
            gui.EpubChapterInfo("wrap0000.xhtml", "Cover", 0),
            gui.EpubChapterInfo("toc.xhtml", "Sumário", 420),
            gui.EpubChapterInfo("ch01.xhtml", "Chapter 1: Awakening", 12500),
            gui.EpubChapterInfo("ch02.xhtml", "Chapter 2: The Journey", 18300),
            gui.EpubChapterInfo("appendix.xhtml", "Appendix Notes", 3100),
        ]
    return [
        gui.EpubChapterInfo(
            f"ch{idx:02d}.xhtml", f"Chapter {idx}: Section {idx}", 1000 * idx
        )
        for idx in range(1, count + 1)
    ]


def test_chapter_picker_dialog_ergonomics(gui_app, monkeypatch):
    dlg = gui.EpubChapterPickerDialog(
        gui_app, "/tmp/sample.epub", chapters=_sample_chapters()
    )
    try:
        dlg.update()
        assert dlg.focus_lastfor() == dlg.btn_apply
        _open_and_verify_modal_ergonomics(dlg, monkeypatch)
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_chapter_picker_dialog_mousewheel_scroll_and_empty_noop(gui_app, monkeypatch):
    # 1. Overflowing list scrolls on MouseWheel, Button-4, and Button-5
    dlg = gui.EpubChapterPickerDialog(
        gui_app, "/tmp/long.epub", chapters=_sample_chapters(30)
    )
    try:
        dlg.geometry("580x360")
        dlg.update()
        dlg.update_idletasks()
        dlg._refresh_scrollregion()
        dlg.update()

        scroll_calls = []
        orig_yview_scroll = dlg._canvas.yview_scroll

        def _track_scroll(delta, units):
            scroll_calls.append((delta, units))
            return orig_yview_scroll(delta, units)

        monkeypatch.setattr(dlg._canvas, "yview_scroll", _track_scroll)

        initial_top = dlg._canvas.yview()[0]
        dlg._on_mousewheel(SimpleNamespace(delta=-120, num=None))
        dlg._on_mousewheel(SimpleNamespace(delta=0, num=5))
        dlg.update_idletasks()
        after_down_top = dlg._canvas.yview()[0]
        assert after_down_top > initial_top

        dlg._on_mousewheel(SimpleNamespace(delta=120, num=None))
        dlg._on_mousewheel(SimpleNamespace(delta=0, num=4))
        dlg.update_idletasks()
        assert scroll_calls == [
            (1, "units"),
            (1, "units"),
            (-1, "units"),
            (-1, "units"),
        ]
    finally:
        if dlg.winfo_exists():
            dlg.destroy()

    # 2. Empty chapter list is a no-op on wheel events
    dlg_empty = gui.EpubChapterPickerDialog(gui_app, "/tmp/empty.epub", chapters=[])
    try:
        dlg_empty.update()
        empty_calls = []
        monkeypatch.setattr(
            dlg_empty._canvas,
            "yview_scroll",
            lambda delta, units: empty_calls.append((delta, units)),
        )
        dlg_empty._on_mousewheel(SimpleNamespace(delta=-120, num=None))
        dlg_empty._on_mousewheel(SimpleNamespace(delta=0, num=5))
        assert empty_calls == []
    finally:
        if dlg_empty.winfo_exists():
            dlg_empty.destroy()


def test_chapter_picker_dialog_live_filter_preserves_state_and_scopes_bulk_actions(
    gui_app,
):
    chapters = _sample_chapters(5)
    dlg = gui.EpubChapterPickerDialog(gui_app, "/tmp/book.epub", chapters=chapters)
    try:
        dlg.update()
        assert dlg.summary_lbl.cget("text") == "5/5 capítulos"
        assert str(dlg.btn_clear_filter.cget("state")) == tk.DISABLED

        # Uncheck Cover before filtering
        dlg.chapter_vars["wrap0000.xhtml"].set(False)
        dlg._update_summary()
        assert dlg.summary_lbl.cget("text") == "4/5 capítulos"

        # Type a query into the filter entry
        dlg.filter_entry.insert(0, "chapter")
        dlg.update()
        assert str(dlg.btn_clear_filter.cget("state")) == tk.NORMAL
        assert dlg.summary_lbl.cget("text") == "4/5 capítulos (2 visíveis)"

        visible_checks = [
            chk for chk in dlg.chapter_checks if chk.winfo_manager() == "pack"
        ]
        hidden_checks = [chk for chk in dlg.chapter_checks if chk.winfo_manager() == ""]
        assert len(visible_checks) == 2
        assert len(hidden_checks) == 3
        # Hidden states remain preserved
        assert dlg.chapter_vars["wrap0000.xhtml"].get() is False
        assert dlg.chapter_vars["toc.xhtml"].get() is True
        assert dlg.chapter_vars["appendix.xhtml"].get() is True

        # clear_all only clears currently visible chapters
        dlg.clear_all()
        assert dlg.chapter_vars["ch01.xhtml"].get() is False
        assert dlg.chapter_vars["ch02.xhtml"].get() is False
        assert dlg.chapter_vars["toc.xhtml"].get() is True
        assert dlg.chapter_vars["appendix.xhtml"].get() is True
        assert dlg.chapter_vars["wrap0000.xhtml"].get() is False
        assert dlg.summary_lbl.cget("text") == "2/5 capítulos (2 visíveis)"

        # invert_selection only inverts visible chapters
        dlg.invert_selection()
        assert dlg.chapter_vars["ch01.xhtml"].get() is True
        assert dlg.chapter_vars["ch02.xhtml"].get() is True
        assert dlg.chapter_vars["wrap0000.xhtml"].get() is False
        assert dlg.chapter_vars["toc.xhtml"].get() is True

        # select_all only selects visible chapters
        dlg.chapter_vars["ch01.xhtml"].set(False)
        dlg.select_all()
        assert dlg.chapter_vars["ch01.xhtml"].get() is True
        assert dlg.chapter_vars["ch02.xhtml"].get() is True
        assert dlg.chapter_vars["wrap0000.xhtml"].get() is False

        # Non-matching query shows empty-match message and bulk actions no-op
        dlg.filter_var.set("nao-existe-xyz")
        dlg.update()
        assert dlg.summary_lbl.cget("text") == "4/5 capítulos (0 visíveis)"
        assert dlg._no_match_lbl.winfo_manager() == "pack"
        dlg.clear_all()
        assert dlg.selected_file_names() == [
            "toc.xhtml",
            "ch01.xhtml",
            "ch02.xhtml",
            "appendix.xhtml",
        ]

        # Clearing filter restores all rows and summary format
        dlg.btn_clear_filter.invoke()
        dlg.update()
        assert dlg.filter_var.get() == ""
        assert str(dlg.btn_clear_filter.cget("state")) == tk.DISABLED
        assert dlg._no_match_lbl.winfo_manager() == ""
        assert all(chk.winfo_manager() == "pack" for chk in dlg.chapter_checks)
        assert dlg.summary_lbl.cget("text") == "4/5 capítulos"
        assert dlg.chapter_vars["wrap0000.xhtml"].get() is False
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_chapter_picker_dialog_discard_guard_on_all_dismiss_paths(gui_app, monkeypatch):
    ask_calls = []
    answer = [False]

    def _fake_askyesno(title, message, **kwargs):
        ask_calls.append((title, message, kwargs))
        return answer[0]

    monkeypatch.setattr(gui_dialogs.messagebox, "askyesno", _fake_askyesno)

    # 1. Unmodified dialog (even after filtering) closes without prompt
    dlg_clean = gui.EpubChapterPickerDialog(
        gui_app, "/tmp/book.epub", chapters=_sample_chapters(5)
    )
    try:
        dlg_clean.update()
        dlg_clean.filter_var.set("chapter")
        dlg_clean.update()
        dlg_clean.btn_cancel.invoke()
        dlg_clean.update()
        assert not dlg_clean.winfo_exists()
        assert ask_calls == []
    finally:
        if dlg_clean.winfo_exists():
            dlg_clean.destroy()

    # 2. Toggling and reverting back to initial selection closes without prompt
    dlg_revert = gui.EpubChapterPickerDialog(
        gui_app, "/tmp/book.epub", chapters=_sample_chapters(5)
    )
    try:
        dlg_revert.update()
        dlg_revert.chapter_vars["wrap0000.xhtml"].set(False)
        assert dlg_revert._has_unsaved_changes() is True
        dlg_revert.chapter_vars["wrap0000.xhtml"].set(True)
        assert dlg_revert._has_unsaved_changes() is False
        dlg_revert.btn_cancel.invoke()
        dlg_revert.update()
        assert not dlg_revert.winfo_exists()
        assert ask_calls == []
    finally:
        if dlg_revert.winfo_exists():
            dlg_revert.destroy()

    # 3. Modified dialog prompts on Cancel, Escape, and WM_DELETE_WINDOW
    dlg_dirty = gui.EpubChapterPickerDialog(
        gui_app, "/tmp/book.epub", chapters=_sample_chapters(5)
    )
    try:
        dlg_dirty.update()
        dlg_dirty.chapter_vars["wrap0000.xhtml"].set(False)
        dlg_dirty._update_summary()

        # Cancel declined -> stays open
        dlg_dirty.btn_cancel.invoke()
        dlg_dirty.update()
        assert dlg_dirty.winfo_exists()
        assert len(ask_calls) == 1
        assert ask_calls[-1][0] == "Descartar alterações?"
        assert ask_calls[-1][2].get("parent") is dlg_dirty
        assert ask_calls[-1][2].get("default") == gui_dialogs.messagebox.NO

        # Escape declined -> stays open
        dlg_dirty.filter_entry.focus_force()
        dlg_dirty.update()
        dlg_dirty.filter_entry.event_generate("<Escape>")
        dlg_dirty.update()
        assert dlg_dirty.winfo_exists()
        assert len(ask_calls) == 2

        # WM_DELETE_WINDOW declined -> stays open
        wm_handler = dlg_dirty.protocol("WM_DELETE_WINDOW")
        dlg_dirty.tk.call(wm_handler)
        dlg_dirty.update()
        assert dlg_dirty.winfo_exists()
        assert len(ask_calls) == 3

        # Confirmed discard -> closes cleanly with result=None
        answer[0] = True
        dlg_dirty.btn_cancel.invoke()
        dlg_dirty.update()
        assert not dlg_dirty.winfo_exists()
        assert dlg_dirty.result is None
        assert len(ask_calls) == 4
    finally:
        if dlg_dirty.winfo_exists():
            dlg_dirty.destroy()

    # 4. Apply on modified dialog closes without prompting
    ask_calls.clear()
    dlg_apply = gui.EpubChapterPickerDialog(
        gui_app, "/tmp/book.epub", chapters=_sample_chapters(5)
    )
    try:
        dlg_apply.update()
        dlg_apply.chapter_vars["wrap0000.xhtml"].set(False)
        dlg_apply._update_summary()
        dlg_apply.btn_apply.invoke()
        dlg_apply.update()
        assert not dlg_apply.winfo_exists()
        assert dlg_apply.result == ("", "wrap0000.xhtml", 4, 5)
        assert ask_calls == []
    finally:
        if dlg_apply.winfo_exists():
            dlg_apply.destroy()


def test_pdf_epub_dialog_unsaved_close_and_remove_confirmations(
    gui_app, tmp_path, monkeypatch
):
    pdf_path = tmp_path / "sample.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n%%EOF\n")

    ask_calls = []
    answer = [False]

    def _fake_askyesno(title, message, **kwargs):
        ask_calls.append((title, message, kwargs))
        return answer[0]

    monkeypatch.setattr(gui_dialogs.messagebox, "askyesno", _fake_askyesno)

    # 1. Unsaved item: btn_clear starts disabled and stays disabled after busy cycle
    item_new = {"path": str(pdf_path), "status": gui.STATUS_PENDENTE}
    gui_app.book_queue = [item_new]
    dlg_new = gui.PdfEpubDialog(gui_app, item_new)
    try:
        dlg_new.update()
        assert str(dlg_new.btn_clear.cget("state")) == tk.DISABLED
        assert dlg_new._has_unsaved_changes() is False

        dlg_new.set_busy(True, "Verificando...")
        assert str(dlg_new.btn_clear.cget("state")) == tk.DISABLED
        dlg_new.set_busy(False)
        assert str(dlg_new.btn_clear.cget("state")) == tk.DISABLED

        # Reverting an edit back to initial closes without prompting
        dlg_new.pages_var.set("1-2")
        assert dlg_new._has_unsaved_changes() is True
        dlg_new.pages_var.set("")
        assert dlg_new._has_unsaved_changes() is False
        dlg_new.btn_cancel.invoke()
        dlg_new.update()
        assert not dlg_new.winfo_exists()
        assert ask_calls == []
    finally:
        if dlg_new.winfo_exists():
            dlg_new.destroy()

    # 2. Modified idle dialog prompts on Cancel, Escape, and WM_DELETE_WINDOW
    dlg_dirty = gui.PdfEpubDialog(gui_app, item_new)
    try:
        dlg_dirty.update()
        dlg_dirty.pages_var.set("1-4")
        dlg_dirty.ocr_var.set(True)
        dlg_dirty.ocr_lang_var.set("por")
        dlg_dirty.update()

        # Cancel declined -> stays open with edits preserved
        dlg_dirty.btn_cancel.invoke()
        dlg_dirty.update()
        assert dlg_dirty.winfo_exists()
        assert dlg_dirty.pages_var.get() == "1-4"
        assert len(ask_calls) == 1
        assert ask_calls[-1][0] == "Descartar alterações?"
        assert ask_calls[-1][2].get("default") == gui_dialogs.messagebox.NO
        assert ask_calls[-1][2].get("parent") is dlg_dirty

        # Escape declined -> stays open
        dlg_dirty.pages_entry.focus_force()
        dlg_dirty.update()
        dlg_dirty.pages_entry.event_generate("<Escape>")
        dlg_dirty.update()
        assert dlg_dirty.winfo_exists()
        assert len(ask_calls) == 2

        # WM_DELETE_WINDOW declined -> stays open
        wm_handler = dlg_dirty.protocol("WM_DELETE_WINDOW")
        dlg_dirty.tk.call(wm_handler)
        dlg_dirty.update()
        assert dlg_dirty.winfo_exists()
        assert len(ask_calls) == 3

        # Confirmed discard -> closes cleanly
        answer[0] = True
        dlg_dirty.btn_cancel.invoke()
        dlg_dirty.update()
        assert not dlg_dirty.winfo_exists()
        assert len(ask_calls) == 4
    finally:
        if dlg_dirty.winfo_exists():
            dlg_dirty.destroy()

    # 3. Saved item: btn_clear enabled, prompts before removing pdf_epub
    ask_calls.clear()
    answer[0] = False
    saved_settings = {
        "mode": "convert",
        "parser": "docling",
        "pages": "1-2",
        "ocr": False,
        "ocr_lang": "",
        "source_language": "en",
    }
    item_saved = {
        "path": str(pdf_path),
        "status": gui.STATUS_PENDENTE,
        "pdf_epub": dict(saved_settings),
    }
    gui_app.book_queue = [item_saved]
    dlg_saved = gui.PdfEpubDialog(gui_app, item_saved)
    try:
        dlg_saved.update()
        assert str(dlg_saved.btn_clear.cget("state")) == tk.NORMAL

        # Declining Remover ficha keeps item["pdf_epub"] and dialog open
        dlg_saved.btn_clear.invoke()
        dlg_saved.update()
        assert dlg_saved.winfo_exists()
        assert item_saved["pdf_epub"] == saved_settings
        assert len(ask_calls) == 1
        assert ask_calls[-1][0] == "Remover ficha?"
        assert ask_calls[-1][2].get("default") == gui_dialogs.messagebox.NO
        assert ask_calls[-1][2].get("parent") is dlg_saved

        # Confirming Remover ficha removes item["pdf_epub"] and closes dialog
        answer[0] = True
        dlg_saved.btn_clear.invoke()
        dlg_saved.update()
        assert not dlg_saved.winfo_exists()
        assert "pdf_epub" not in item_saved
        assert len(ask_calls) == 2
    finally:
        if dlg_saved.winfo_exists():
            dlg_saved.destroy()


def _assert_scrolled_text_with_tab_traversal(dialog, text_widget, scrollbar):
    assert isinstance(text_widget, tk.Text)
    assert isinstance(scrollbar, ttk.Scrollbar)
    assert str(scrollbar.cget("orient")) == "vertical"
    assert str(text_widget.cget("yscrollcommand")) != ""
    assert str(scrollbar.cget("command")) != ""
    assert scrollbar.master is text_widget.master

    before_text = text_widget.get("1.0", "end-1c")

    # Forward Tab moves focus out without inserting a tab character
    text_widget.focus_force()
    dialog.update()
    assert dialog.focus_get() is text_widget
    text_widget.event_generate("<Tab>")
    dialog.update()
    assert dialog.focus_get() is not text_widget
    assert "\t" not in text_widget.get("1.0", "end-1c")
    assert text_widget.get("1.0", "end-1c") == before_text

    # Reverse Shift-Tab and ISO_Left_Tab move focus out without inserting a tab
    # ISO_Left_Tab is an X11 keysym; Tk on Windows delivers it as "??".
    sequences = ["<Shift-Tab>"]
    if dialog.tk.call("tk", "windowingsystem") == "x11":
        sequences.append("<ISO_Left_Tab>")
    for seq in sequences:
        text_widget.focus_force()
        dialog.update()
        assert dialog.focus_get() is text_widget
        text_widget.event_generate(seq)
        dialog.update()
        assert dialog.focus_get() is not text_widget
        assert "\t" not in text_widget.get("1.0", "end-1c")
        assert text_widget.get("1.0", "end-1c") == before_text


def test_prompt_editor_dialog_multiline_inputs_have_scrollbars_and_tab_traversal(
    gui_app,
):
    dlg = gui.PromptEditorDialog(gui_app, initial_prompt="")
    try:
        dlg.update()
        for text_widget, scrollbar in (
            (dlg.system_text, dlg.system_scrollbar),
            (dlg.style_text, dlg.style_scrollbar),
            (dlg.user_text, dlg.user_scrollbar),
        ):
            _assert_scrolled_text_with_tab_traversal(dlg, text_widget, scrollbar)

        # Return still inserts newlines normally
        dlg.system_text.focus_force()
        dlg.system_text.insert("1.0", "line1")
        dlg.system_text.mark_set("insert", "end-1c")
        dlg.system_text.event_generate("<Return>")
        dlg.update()
        assert dlg.system_text.get("1.0", "end-1c") == "line1\n"
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_retranslate_dialog_multiline_inputs_have_scrollbars_and_tab_traversal(
    gui_app,
):
    dlg = gui.RetranslateDialog(gui_app)
    try:
        dlg.update()
        for text_widget, scrollbar in (
            (dlg.start_text, dlg.start_scrollbar),
            (dlg.end_text, dlg.end_scrollbar),
        ):
            _assert_scrolled_text_with_tab_traversal(dlg, text_widget, scrollbar)

        # Return still inserts newlines normally
        dlg.start_text.focus_force()
        dlg.start_text.insert("1.0", "first")
        dlg.start_text.mark_set("insert", "end-1c")
        dlg.start_text.event_generate("<Return>")
        dlg.update()
        assert dlg.start_text.get("1.0", "end-1c") == "first\n"
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_sample_preview_dialog_is_resizable_with_dynamic_wrap(gui_app, tmp_path):
    sample_file = tmp_path / "very_long_sample_output_name_bilingual.epub"
    sample_file.write_bytes(b"epub")
    dlg = gui_dialogs.SamplePreviewDialog(
        gui_app,
        output_path=str(sample_file),
        paragraph_count=10,
        source_path=str(tmp_path / "book.epub"),
    )
    try:
        dlg.update()
        assert tuple(bool(x) for x in dlg.resizable()) == (True, True)
        min_w, min_h = dlg.minsize()
        assert min_w >= 420 and min_h >= 220

        dlg.geometry("440x260")
        dlg.update()
        body = dlg.note_lbl.master
        narrow_wrap = int(float(dlg.note_lbl.cget("wraplength")))
        assert narrow_wrap == max(240, body.winfo_width() - 28)

        dlg.geometry("680x260")
        dlg.update()
        wide_wrap = int(float(dlg.note_lbl.cget("wraplength")))
        assert wide_wrap == max(240, body.winfo_width() - 28)
        assert wide_wrap > narrow_wrap
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_pdf_epub_dialog_is_resizable_both_axes_with_dynamic_wrap(gui_app, tmp_path):
    pdf_path = tmp_path / "book.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n%%EOF\n")
    item = {"path": str(pdf_path), "status": gui.STATUS_PENDENTE}
    dlg = gui_dialogs.PdfEpubDialog(gui_app, item)
    try:
        dlg.update()
        assert tuple(bool(x) for x in dlg.resizable()) == (True, True)
        min_w, min_h = dlg.minsize()
        assert min_w > 0 and min_h > 0
        assert min_w <= 540 and min_h <= 460

        dlg._body.event_generate("<Configure>", width=480, height=500)
        dlg.update_idletasks()
        for lbl in dlg._wrapped_labels:
            assert int(float(lbl.cget("wraplength"))) == 480 - 24

        dlg._body.event_generate("<Configure>", width=720, height=620)
        dlg.update_idletasks()
        for lbl in dlg._wrapped_labels:
            assert int(float(lbl.cget("wraplength"))) == 720 - 24
    finally:
        if dlg.winfo_exists():
            dlg.destroy()
