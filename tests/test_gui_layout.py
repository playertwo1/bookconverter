"""Testes de layout e interacao da GUI com Tk (pulados sem servidor grafico).

Valida o layout split-pane com grade compacta de opcoes, barras de ferramentas
em duas linhas, console somente leitura com Copiar/Limpar e atalhos das listas.
"""

import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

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


def _assert_two_row_toolbar_fits(app, toolbar, window_width=700):
    buttons = [w for w in toolbar.winfo_children() if isinstance(w, ttk.Button)]
    assert len(buttons) == 6
    rows = set()
    tb_width = toolbar.winfo_width()
    win_right = app.winfo_rootx() + window_width
    for btn in buttons:
        info = btn.grid_info()
        assert info, f"Button {btn.cget('text')!r} is not managed by grid"
        rows.add(int(info["row"]))
        assert btn.winfo_width() > 0
        assert btn.winfo_x() + btn.winfo_width() <= tb_width + 2
        assert btn.winfo_rootx() + btn.winfo_width() <= win_right + 2
    assert rows == {0, 1}


def _assert_action_bar_two_rows_fit(app, window_width=700):
    btn_frame = app.btn_frame
    assert int(app.action_buttons_row.grid_info()["row"]) == 0
    assert int(app.status_frame.grid_info()["row"]) == 1

    bf_left = btn_frame.winfo_rootx()
    bf_right = bf_left + btn_frame.winfo_width()
    win_right = app.winfo_rootx() + window_width

    for widget in (
        app.btn_run,
        app.btn_pause,
        app.btn_stop,
        app.progress_lbl,
        app.progress_bar,
    ):
        assert widget.winfo_width() > 0
        assert widget.winfo_rootx() >= bf_left - 2
        assert widget.winfo_rootx() + widget.winfo_width() <= bf_right + 2
        assert widget.winfo_rootx() + widget.winfo_width() <= win_right + 2

    # Status row sits below the action buttons row and spans btn_frame width
    assert app.status_frame.winfo_rooty() >= (
        app.action_buttons_row.winfo_rooty() + app.action_buttons_row.winfo_height() - 1
    )
    assert app.status_frame.winfo_width() >= btn_frame.winfo_width() - 4


def test_toolbars_use_two_row_grid_and_fit_at_700x580_and_150_dpi(gui_app):
    base_scaling = float(gui_app.tk.call("tk", "scaling"))
    gui_app.progress_lbl.configure(
        text="Processando: livro-exemplo-muito-longo.epub — 64% (3 na fila)"
    )
    for scale_factor in (1.0, 1.5):
        gui_app.tk.call("tk", "scaling", base_scaling * scale_factor)
        gui_app.geometry("700x580")
        gui_app.notebook.select(gui_app.tab_queue)
        gui_app.update()
        _assert_two_row_toolbar_fits(gui_app, gui_app.queue_btns, window_width=700)
        _assert_action_bar_two_rows_fit(gui_app, window_width=700)

        gui_app.notebook.select(gui_app.tab_completed)
        gui_app.update()
        _assert_two_row_toolbar_fits(gui_app, gui_app.comp_btns, window_width=700)
        _assert_action_bar_two_rows_fit(gui_app, window_width=700)


def test_option_grid_and_hint_labels_wrap_dynamically(gui_app):
    gui_app.geometry("700x580")
    gui_app.update()

    hints = (
        gui_app.effort_hint_lbl,
        gui_app.key_status_lbl,
        gui_app.lang_hint_lbl,
        gui_app.deliver_hint_lbl,
    )
    opts_right = gui_app.opts_frame.winfo_rootx() + gui_app.opts_frame.winfo_width()
    assert (
        gui_app.btn_toggle_key.winfo_rootx() + gui_app.btn_toggle_key.winfo_width()
        <= opts_right + 2
    )
    initial_wraps = []
    for lbl in hints:
        wrap = int(lbl.cget("wraplength"))
        assert wrap > 0
        assert lbl.winfo_rootx() + lbl.winfo_width() <= opts_right + 2
        initial_wraps.append(wrap)

    gui_app.geometry("920x700")
    gui_app.update()
    for lbl, old_wrap in zip(hints, initial_wraps):
        new_wrap = int(lbl.cget("wraplength"))
        assert new_wrap > old_wrap


def test_split_pane_and_console_min_height_and_sash_resize(gui_app):
    assert isinstance(gui_app.paned, ttk.PanedWindow)
    assert str(gui_app.paned.cget("orient")) == "vertical"
    assert isinstance(gui_app.upper_canvas, tk.Canvas)
    assert gui_app.upper_canvas.cget("scrollregion") != ""

    gui_app.geometry("700x580")
    gui_app.update()
    assert gui_app.log_frame.winfo_height() >= 120

    # Dragging sash upwards expands the console
    gui_app.paned.sashpos(0, 220)
    gui_app.update()
    expanded_height = gui_app.log_frame.winfo_height()
    assert expanded_height > 200

    # Pushing sash too low clamps console back to >= 120px
    gui_app.paned.sashpos(0, gui_app.paned.winfo_height() - 20)
    gui_app._clamp_sash()
    gui_app.update()
    assert gui_app.log_frame.winfo_height() >= 120


def test_log_console_is_readonly_and_copy_clear_work(gui_app):
    assert str(gui_app.log_text.cget("state")) == tk.DISABLED

    before = gui_app.log_text.get("1.0", "end-1c")
    gui_app.log_text.focus_force()
    gui_app.update()
    gui_app.log_text.event_generate("<KeyPress-a>")
    gui_app.update()
    assert gui_app.log_text.get("1.0", "end-1c") == before

    gui_app.log("linha teste 1\n")
    gui_app._drain_log_queue()
    gui_app.update()
    assert "linha teste 1" in gui_app.log_text.get("1.0", "end-1c")
    assert str(gui_app.log_text.cget("state")) == tk.DISABLED

    gui_app.copy_log()
    assert "linha teste 1" in gui_app.clipboard_get()

    gui_app.clear_log()
    assert gui_app.log_text.get("1.0", "end-1c") == ""
    assert str(gui_app.log_text.cget("state")) == tk.DISABLED


def test_queue_listbox_keyboard_bindings(gui_app):
    assert gui_app.queue_listbox.bind("<Delete>")
    assert gui_app.queue_listbox.bind("<Alt-Up>")
    assert gui_app.queue_listbox.bind("<Alt-Down>")

    gui_app.book_queue = [
        {"path": "a.epub", "status": gui.STATUS_PENDENTE, "percent": None},
        {"path": "b.epub", "status": gui.STATUS_PENDENTE, "percent": None},
        {"path": "c.epub", "status": gui.STATUS_PENDENTE, "percent": None},
    ]
    gui_app._refresh_queue_view()
    gui_app.queue_listbox.focus_force()
    gui_app.queue_listbox.selection_set(1)
    gui_app.update()

    gui_app.queue_listbox.event_generate("<Alt-Up>")
    gui_app.update()
    assert [item["path"] for item in gui_app.book_queue] == [
        "b.epub",
        "a.epub",
        "c.epub",
    ]

    gui_app.queue_listbox.event_generate("<Alt-Down>")
    gui_app.update()
    assert [item["path"] for item in gui_app.book_queue] == [
        "a.epub",
        "b.epub",
        "c.epub",
    ]

    gui_app.queue_listbox.event_generate("<Delete>")
    gui_app.update()
    assert [item["path"] for item in gui_app.book_queue] == ["a.epub", "c.epub"]


def test_completed_listbox_bindings(gui_app, monkeypatch):
    assert gui_app.completed_listbox.bind("<Double-Button-1>")
    assert gui_app.completed_listbox.bind("<Return>")
    assert gui_app.completed_listbox.bind("<Delete>")

    opened = []
    monkeypatch.setattr(gui_app, "open_completed_file", lambda: opened.append("opened"))

    gui_app.completed_books = [
        {"name": "livro1.epub", "path": "livro1.epub", "completed_at": "01/01/2026"},
        {"name": "livro2.epub", "path": "livro2.epub", "completed_at": "02/01/2026"},
    ]
    gui_app._refresh_completed_view()
    gui_app.notebook.select(gui_app.tab_completed)
    gui_app.completed_listbox.focus_force()
    gui_app.completed_listbox.selection_set(0)
    gui_app.update()

    gui_app.completed_listbox.event_generate("<Return>")
    gui_app.update()
    assert len(opened) == 1

    gui_app.completed_listbox.event_generate("<ButtonPress-1>", x=10, y=10)
    gui_app.completed_listbox.event_generate("<ButtonRelease-1>", x=10, y=10)
    gui_app.completed_listbox.event_generate("<ButtonPress-1>", x=10, y=10)
    gui_app.completed_listbox.event_generate("<ButtonRelease-1>", x=10, y=10)
    gui_app.update()
    assert len(opened) == 2

    gui_app.completed_listbox.event_generate("<Delete>")
    gui_app.update()
    assert [item["name"] for item in gui_app.completed_books] == ["livro2.epub"]


def test_on_engine_change_preserves_state_transitions(gui_app):
    gui_app.engine_var.set("Google Tradutor (Grátis / Sem API Key)")
    gui_app.on_engine_change()
    assert str(gui_app.key_entry.cget("state")) == tk.DISABLED
    assert str(gui_app.model_combo.cget("state")) == tk.DISABLED
    assert str(gui_app.effort_combo.cget("state")) == tk.DISABLED

    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    assert str(gui_app.key_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.model_combo.cget("state")) == "normal"
    assert str(gui_app.effort_combo.cget("state")) == "readonly"


def test_controls_lock_during_active_run_and_restore_engine_states(gui_app):
    gui_app.engine_var.set("Google Tradutor (Grátis / Sem API Key)")
    gui_app.on_engine_change()

    gui_app._set_controls_locked(True)
    assert len(gui_app._queue_action_buttons) == 6
    for btn in gui_app._queue_action_buttons:
        assert str(btn.cget("state")) == tk.DISABLED
    for widget in (
        gui_app.engine_combo,
        gui_app.model_combo,
        gui_app.effort_combo,
        gui_app.key_entry,
        gui_app.btn_toggle_key,
        gui_app.lang_entry,
        gui_app.deliver_entry,
        gui_app.btn_deliver_dir,
        gui_app.gdrive_folder_entry,
    ):
        assert str(widget.cget("state")) == tk.DISABLED
    for chk in gui_app._option_checkbuttons:
        assert str(chk.cget("state")) == tk.DISABLED

    gui_app._set_controls_locked(False)
    # Empty queue: only '+ Adicionar Livros...' is enabled on the Queue toolbar
    assert str(gui_app.btn_add_files.cget("state")) == tk.NORMAL
    for btn in (
        gui_app.btn_remove_selected,
        gui_app.btn_clear_queue,
        gui_app.btn_pdf_epub,
        gui_app.btn_move_up,
        gui_app.btn_move_down,
    ):
        assert str(btn.cget("state")) == tk.DISABLED
    assert str(gui_app.engine_combo.cget("state")) == "readonly"
    for widget in (
        gui_app.lang_entry,
        gui_app.deliver_entry,
        gui_app.btn_deliver_dir,
        gui_app.gdrive_folder_entry,
    ):
        assert str(widget.cget("state")) == tk.NORMAL
    for chk in gui_app._option_checkbuttons:
        assert str(chk.cget("state")) == tk.NORMAL
    # Google Tradutor keeps key/toggle/model/effort disabled after unlock via on_engine_change()
    assert str(gui_app.key_entry.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_toggle_key.cget("state")) == tk.DISABLED
    assert str(gui_app.model_combo.cget("state")) == tk.DISABLED
    assert str(gui_app.effort_combo.cget("state")) == tk.DISABLED

    # OpenAI restores key/toggle/model/effort to enabled states after unlock
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app._set_controls_locked(True)
    assert str(gui_app.key_entry.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_toggle_key.cget("state")) == tk.DISABLED
    gui_app._set_controls_locked(False)
    assert str(gui_app.key_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_toggle_key.cget("state")) == tk.NORMAL
    assert str(gui_app.model_combo.cget("state")) == "normal"
    assert str(gui_app.effort_combo.cget("state")) == "readonly"


def test_progressbar_and_listbox_preserve_selection_and_scroll_on_percent(gui_app):
    assert isinstance(gui_app.progress_bar, ttk.Progressbar)
    assert str(gui_app.progress_bar.cget("mode")) == "determinate"

    gui_app.book_queue = [
        {
            "path": f"livro_{i:02d}.epub",
            "status": gui.STATUS_TRADUZINDO if i == 0 else gui.STATUS_PENDENTE,
            "percent": 0 if i == 0 else None,
        }
        for i in range(20)
    ]
    gui_app._refresh_queue_view()
    gui_app.queue_listbox.selection_clear(0, tk.END)
    gui_app.queue_listbox.selection_set(12)
    gui_app.queue_listbox.yview_moveto(0.5)
    gui_app.update()

    sel_before = gui_app.queue_listbox.curselection()
    yview_before = gui_app.queue_listbox.yview()
    assert sel_before == (12,)
    assert yview_before[0] > 0.0

    # Percent tick updates row 0 and progress bar in-place without losing selection/scroll
    gui_app.log_queue.put(("percent", "livro_00.epub", 64))
    gui_app._drain_log_queue()
    gui_app.update()

    assert float(gui_app.progress_bar["value"]) == 64.0
    assert str(gui_app.progress_bar.cget("mode")) == "determinate"
    assert "64%" in gui_app.queue_listbox.get(0)
    assert "64%" in gui_app.progress_lbl.cget("text")
    assert gui_app.queue_listbox.curselection() == sel_before
    assert abs(gui_app.queue_listbox.yview()[0] - yview_before[0]) < 0.01

    # Full refresh also preserves selection and scroll offset
    gui_app._refresh_queue_view()
    gui_app.update()
    assert gui_app.queue_listbox.curselection() == sel_before
    assert abs(gui_app.queue_listbox.yview()[0] - yview_before[0]) < 0.01


def test_stop_translation_debounces_and_queue_finished_persists_summary(
    gui_app, monkeypatch
):
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *args, **kwargs: True)
    gui_app.queue_running = True
    gui_app.stop_requested = False
    gui_app.btn_pause.configure(state=tk.NORMAL)
    gui_app.btn_stop.configure(state=tk.NORMAL)
    gui_app._set_controls_locked(True)

    gui_app.stop_translation()
    gui_app.stop_translation()
    gui_app._drain_log_queue()
    gui_app.update()

    assert str(gui_app.btn_stop.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_pause.cget("state")) == tk.DISABLED
    assert gui_app.progress_lbl.cget("text") == "Cancelando fila..."
    assert str(gui_app.progress_bar.cget("mode")) == "indeterminate"
    log_content = gui_app.log_text.get("1.0", "end-1c")
    assert log_content.count("[CANCELADO]") == 1

    gui_app._on_queue_finished(
        False, summary={"completed": 2, "failed": 1, "canceled": 1}
    )
    gui_app.update()
    summary_text = gui_app.progress_lbl.cget("text")
    assert summary_text == "Concluído: 2 sucesso(s), 1 erro(s), 1 cancelado(s)"
    assert str(gui_app.progress_bar.cget("mode")) == "determinate"
    assert str(gui_app.btn_add_files.cget("state")) == tk.NORMAL


def test_fresh_launch_defaults_and_prefs_persistence_across_restart(
    monkeypatch, tmp_path
):
    prefs_file = tmp_path / ".gui_prefs.json"
    keys_file = tmp_path / ".gui_keys.json"
    monkeypatch.setattr(gui, "load_saved_queue", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_completed", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_key", lambda *a, **kw: "")
    monkeypatch.setattr(gui, "load_saved_dir", lambda *a, **kw: str(tmp_path))
    monkeypatch.setattr(gui, "save_queue_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "save_completed_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "PREFS_FILE", str(prefs_file))
    monkeypatch.setattr(gui, "KEYS_FILE", str(keys_file))
    monkeypatch.setattr(gui, "CONFIG_FILE", str(tmp_path / ".gui_config.txt"))
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda *a, **kw: None)

    try:
        app1 = gui.TranslatorApp()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    try:
        app1.geometry("700x580")
        app1.update()

        # Safe opt-in defaults on fresh launch
        assert app1.single_var.get() is True
        assert app1.resume_var.get() is True
        assert app1.continue_on_error_var.get() is True
        assert app1.cleanup_var.get() is False
        assert app1.gdrive_var.get() is False
        assert app1.gdrive_folder_id_var.get() == ""

        # Drive folder ID field fits inside opts_frame at 700x580
        opts_right = app1.opts_frame.winfo_rootx() + app1.opts_frame.winfo_width()
        entry_right = (
            app1.gdrive_folder_entry.winfo_rootx()
            + app1.gdrive_folder_entry.winfo_width()
        )
        assert entry_right <= opts_right + 2

        # Modify core settings, provider keys, and checkboxes
        app1.engine_var.set("Google Gemini API")
        app1.on_engine_change()
        app1.key_var.set("AIza-gemini-key")

        app1.engine_var.set("OpenAI (API Key)")
        app1.on_engine_change()
        assert app1.key_var.get() == ""
        app1.key_var.set("sk-openai-key")
        app1.model_var.set("gpt-4o")
        app1.effort_var.set("high")
        app1.lang_var.set("en")
        app1.deliver_dir.set(str(tmp_path / "entregas"))

        app1.single_var.set(False)
        app1._save_prefs()
        app1.cleanup_var.set(True)
        app1._on_cleanup_toggle()
        app1.gdrive_var.set(True)
        app1._save_prefs()
        app1.gdrive_folder_id_var.set("folder_reloaded_99")
        app1.update()
        assert prefs_file.exists()
        assert keys_file.exists()
    finally:
        if app1.winfo_exists():
            app1.destroy()

    # Restart and verify all core settings, checkboxes, and isolated provider keys reload
    app2 = gui.TranslatorApp()
    try:
        app2.update()
        assert app2.engine_var.get() == "OpenAI (API Key)"
        assert app2.model_var.get() == "gpt-4o"
        assert app2.effort_var.get() == "high"
        assert app2.lang_var.get() == "en"
        assert app2.deliver_dir.get() == str(tmp_path / "entregas")
        assert app2.key_var.get() == "sk-openai-key"
        assert app2.single_var.get() is False
        assert app2.resume_var.get() is True
        assert app2.continue_on_error_var.get() is True
        assert app2.cleanup_var.get() is True
        assert app2.gdrive_var.get() is True
        assert app2.gdrive_folder_id_var.get() == "folder_reloaded_99"

        # Switching to Gemini loads Gemini key without leaking OpenAI key
        app2.engine_var.set("Google Gemini API")
        app2.on_engine_change()
        assert app2.key_var.get() == "AIza-gemini-key"

        # Switching to Claude shows empty key (no cross-provider leak)
        app2.engine_var.set("Claude (Anthropic API Key)")
        app2.on_engine_change()
        assert app2.key_var.get() == ""
    finally:
        if app2.winfo_exists():
            app2.destroy()


def test_key_reveal_toggle_and_env_status_caption(gui_app, monkeypatch):
    for names in gui.FORMAT_ENV_KEYS.values():
        for name in names:
            monkeypatch.delenv(name, raising=False)

    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-only-secret")
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.update()

    assert gui_app.key_var.get() == ""
    assert "OPENAI_API_KEY" in gui_app.key_status_lbl.cget("text")
    assert "sk-env-only-secret" not in gui_app.key_status_lbl.cget("text")
    assert gui_app.key_entry.cget("show") == "*"
    assert gui_app.btn_toggle_key.cget("text") == "Mostrar"

    gui_app._toggle_key_visibility()
    assert gui_app.key_entry.cget("show") == ""
    assert gui_app.btn_toggle_key.cget("text") == "Ocultar"

    gui_app._toggle_key_visibility()
    assert gui_app.key_entry.cget("show") == "*"
    assert gui_app.btn_toggle_key.cget("text") == "Mostrar"


def test_cleanup_and_gdrive_default_to_opt_in_false(gui_app):
    assert gui_app.cleanup_var.get() is False
    assert gui_app.gdrive_var.get() is False


def test_disabled_action_buttons_muted_and_checkboxes_have_focus_rings(gui_app):
    # Idle state: pause and stop buttons are disabled with muted neutral colors and non-hand cursor
    for btn in (gui_app.btn_pause, gui_app.btn_stop):
        assert str(btn.cget("state")) == tk.DISABLED
        assert str(btn.cget("bg")).lower() == gui.ACTION_BTN_DISABLED_BG
        assert str(btn.cget("fg")).lower() == gui.ACTION_BTN_DISABLED_FG
        assert str(btn.cget("cursor")) != "hand2"

    # Active state restores active colors and hand2 cursor
    gui_app._set_action_button_state(
        gui_app.btn_pause,
        True,
        active_bg=gui.ACTION_BTN_PAUSE_BG,
        active_fg=gui.ACTION_BTN_PAUSE_FG,
    )
    gui_app._set_action_button_state(
        gui_app.btn_stop,
        True,
        active_bg=gui.ACTION_BTN_STOP_BG,
        active_fg=gui.ACTION_BTN_STOP_FG,
    )
    assert str(gui_app.btn_pause.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_pause.cget("bg")).lower() == gui.ACTION_BTN_PAUSE_BG
    assert str(gui_app.btn_pause.cget("cursor")) == "hand2"
    assert str(gui_app.btn_stop.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_stop.cget("bg")).lower() == gui.ACTION_BTN_STOP_BG
    assert str(gui_app.btn_stop.cget("cursor")) == "hand2"

    # Queue finished restores muted disabled styling and non-hand cursor
    gui_app._on_queue_finished(
        False, summary={"completed": 1, "failed": 0, "canceled": 0}
    )
    for btn in (gui_app.btn_pause, gui_app.btn_stop):
        assert str(btn.cget("state")) == tk.DISABLED
        assert str(btn.cget("bg")).lower() == gui.ACTION_BTN_DISABLED_BG
        assert str(btn.cget("cursor")) != "hand2"

    # All five option checkboxes have a visible >= 1px keyboard focus ring
    assert len(gui_app._option_checkbuttons) == 5
    for chk in gui_app._option_checkbuttons:
        assert int(chk.cget("highlightthickness")) >= 1
        assert str(chk.cget("highlightcolor")) != ""


def test_remove_selected_last_paused_item_syncs_pause_flag_and_run_button(
    gui_app, monkeypatch
):
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **kw: True)
    gui_app.book_queue = [
        {"path": "pausado.epub", "status": gui.STATUS_PAUSADO, "percent": 40},
        {"path": "falhou.epub", "status": gui.STATUS_ERRO, "percent": None},
    ]
    gui_app.paused = True
    gui_app._refresh_queue_view()
    gui_app._update_run_button_label()
    assert gui_app.btn_run.cget("text") == "\u23f5 CONTINUAR FILA"

    gui_app.queue_listbox.selection_clear(0, tk.END)
    gui_app.queue_listbox.selection_set(0)
    gui_app.remove_selected()
    gui_app.update()

    assert gui_app.paused is False
    assert gui_app.btn_run.cget("text") == "\u25b6 INICIAR FILA DE TRADU\u00c7\u00c3O"
    assert [item["path"] for item in gui_app.book_queue] == ["falhou.epub"]


def test_sample_button_and_quality_controls_fit_at_700x580_and_150_dpi(gui_app):
    base_scaling = float(gui_app.tk.call("tk", "scaling"))
    try:
        for scale_factor in (1.0, 1.5):
            gui_app.tk.call("tk", "scaling", base_scaling * scale_factor)
            gui_app.geometry("700x580")
            gui_app.update()
            win_right = gui_app.winfo_rootx() + 700
            bf_right = gui_app.btn_frame.winfo_rootx() + gui_app.btn_frame.winfo_width()
            for widget in (
                gui_app.btn_run,
                gui_app.btn_sample,
                gui_app.btn_pause,
                gui_app.btn_stop,
            ):
                assert widget.winfo_width() > 0
                assert widget.winfo_rootx() + widget.winfo_width() <= bf_right + 2
                assert widget.winfo_rootx() + widget.winfo_width() <= win_right + 2

            opts_right = (
                gui_app.opts_frame.winfo_rootx() + gui_app.opts_frame.winfo_width()
            )
            for widget in (
                gui_app.btn_glossary_clear,
                gui_app.btn_prompt_edit,
                gui_app.btn_prompt_clear,
                gui_app.sample_count_spin,
            ):
                assert widget.winfo_width() > 0
                assert widget.winfo_rootx() + widget.winfo_width() <= opts_right + 2
    finally:
        if gui_app.winfo_exists():
            gui_app.tk.call("tk", "scaling", base_scaling)


def test_engine_switch_updates_quality_and_batch_api_controls(gui_app):
    # OpenAI: glossary + prompt enabled, batch_api disabled
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    assert str(gui_app.glossary_entry.cget("state")) == tk.NORMAL
    assert str(gui_app.glossary_auto_chk.cget("state")) == tk.NORMAL
    assert str(gui_app.prompt_combo.cget("state")) == "normal"
    assert str(gui_app.batch_api_chk.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_sample.cget("state")) == tk.NORMAL

    # Claude: prompt + batch_api enabled, glossary disabled
    gui_app.engine_var.set("Claude (Anthropic API Key)")
    gui_app.on_engine_change()
    assert str(gui_app.glossary_entry.cget("state")) == tk.DISABLED
    assert str(gui_app.glossary_auto_chk.cget("state")) == tk.DISABLED
    assert str(gui_app.prompt_combo.cget("state")) == "normal"
    assert str(gui_app.batch_api_chk.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_sample.cget("state")) == tk.NORMAL

    # Google Tradutor: glossary + prompt + batch_api disabled, sample enabled
    gui_app.engine_var.set("Google Tradutor (Grátis / Sem API Key)")
    gui_app.on_engine_change()
    assert str(gui_app.glossary_entry.cget("state")) == tk.DISABLED
    assert str(gui_app.prompt_combo.cget("state")) == tk.DISABLED
    assert str(gui_app.batch_api_chk.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_sample.cget("state")) == tk.NORMAL

    # Antigravity: all quality controls and sample disabled
    gui_app.engine_var.set("Antigravity CLI (Agent / bbm-plan)")
    gui_app.on_engine_change()
    assert str(gui_app.glossary_entry.cget("state")) == tk.DISABLED
    assert str(gui_app.prompt_combo.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_prompt_clear.cget("state")) == tk.DISABLED
    assert str(gui_app.batch_api_chk.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_sample.cget("state")) == tk.DISABLED


def test_prompt_clear_button_resets_to_default_and_respects_plan_preview_busy(
    gui_app, monkeypatch
):
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    assert str(gui_app.btn_prompt_clear.cget("state")) == tk.NORMAL

    gui_app.prompt_var.set("prompt_template.json")
    gui_app.update()
    assert "{text}" in gui_app.prompt_status_lbl.cget("text")

    # Clicking Limpar resets prompt to default label and updates status immediately
    gui_app.btn_prompt_clear.invoke()
    gui_app.update()
    assert gui_app.prompt_var.get() == gui.PROMPT_DEFAULT_LABEL
    assert "padrão" in gui_app.prompt_status_lbl.cget("text").lower()

    # Plan preview running disables btn_prompt_clear and blocks prompt/glossary handlers
    gui_app.prompt_var.set("prompt_template.json")
    gui_app.glossary_path_var.set("glossario.txt")
    gui_app.plan_preview_running = True
    gui_app._set_controls_locked(True)
    gui_app.update()

    assert str(gui_app.btn_prompt_clear.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_prompt_edit.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_prompt_browse.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_glossary_clear.cget("state")) == tk.DISABLED

    # Also verify _update_quality_controls_for_engine keeps btn_prompt_clear disabled while plan_preview_running
    gui_app._update_quality_controls_for_engine()
    assert str(gui_app.btn_prompt_clear.cget("state")) == tk.DISABLED

    called = []
    monkeypatch.setattr(
        gui.filedialog,
        "askopenfilename",
        lambda *a, **kw: called.append("open") or "ignored.json",
    )
    monkeypatch.setattr(
        gui,
        "PromptEditorDialog",
        lambda *a, **kw: called.append("edit"),
    )

    gui_app._choose_glossary_file()
    gui_app._clear_glossary_file()
    gui_app._choose_prompt_file()
    gui_app._clear_prompt_file()
    gui_app._edit_prompt_dialog()

    assert called == []
    assert gui_app.prompt_var.get() == "prompt_template.json"
    assert gui_app.glossary_path_var.get() == "glossario.txt"

    gui_app.plan_preview_running = False
    gui_app._set_controls_locked(False)
    gui_app.update()
    assert str(gui_app.btn_prompt_clear.cget("state")) == tk.NORMAL


def test_quality_prefs_persist_across_restart_and_sample_dialog(monkeypatch, tmp_path):
    prefs_file = tmp_path / ".gui_prefs.json"
    keys_file = tmp_path / ".gui_keys.json"
    gloss_file = tmp_path / "termos.txt"
    gloss_file.write_text(
        "Fremen -> Fremen\nShai-Hulud -> Shai-Hulud\n", encoding="utf-8"
    )

    monkeypatch.setattr(gui, "load_saved_queue", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_completed", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_key", lambda *a, **kw: "")
    monkeypatch.setattr(gui, "load_saved_dir", lambda *a, **kw: str(tmp_path))
    monkeypatch.setattr(gui, "save_queue_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "save_completed_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "PREFS_FILE", str(prefs_file))
    monkeypatch.setattr(gui, "KEYS_FILE", str(keys_file))
    monkeypatch.setattr(gui, "CONFIG_FILE", str(tmp_path / ".gui_config.txt"))

    try:
        app1 = gui.TranslatorApp()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    try:
        app1.engine_var.set("OpenAI (API Key)")
        app1.on_engine_change()
        app1.glossary_path_var.set(str(gloss_file))
        app1.glossary_auto_var.set(True)
        app1.prompt_var.set("prompt_template.json")
        app1.sample_count_var.set("15")
        app1.batch_api_var.set(True)
        app1._save_prefs()
        app1.update()

        assert "2 termos válidos" in app1.glossary_status_lbl.cget("text")
        assert "{text}" in app1.prompt_status_lbl.cget("text")
        assert app1.btn_sample.cget("text") == "Testar Amostra (15)"
    finally:
        if app1.winfo_exists():
            app1.destroy()

    app2 = gui.TranslatorApp()
    try:
        app2.update()
        assert app2.glossary_path_var.get() == str(gloss_file)
        assert app2.glossary_auto_var.get() is True
        assert app2.prompt_var.get() == "prompt_template.json"
        assert app2.sample_count_var.get() == "15"
        assert app2.batch_api_var.get() is True

        sample_file = tmp_path / "livro_bilingual.epub"
        sample_file.write_text("preview", encoding="utf-8")
        dlg = gui.SamplePreviewDialog(
            app2, str(sample_file), 15, source_path=str(tmp_path / "livro.epub")
        )
        app2.update()
        assert dlg.path_var.get() == str(sample_file)
        assert "15" in dlg.count_lbl.cget("text")
        assert str(dlg.path_entry.cget("state")) == "readonly"
        assert str(dlg.btn_open_file.cget("state")) == tk.NORMAL
        assert str(dlg.btn_open_folder.cget("state")) == tk.NORMAL
        dlg.destroy()
    finally:
        if app2.winfo_exists():
            app2.destroy()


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


def test_upper_canvas_scrolls_focused_controls_into_view_and_row_tab_order(gui_app):
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.update()

    # Row-by-row left-to-right Tab order across opts_frame
    expected_opts_order = [
        gui_app.engine_combo,
        gui_app.key_entry,
        gui_app.btn_toggle_key,
        gui_app.model_combo,
        gui_app.lang_entry,
        gui_app.effort_combo,
        gui_app.deliver_entry,
        gui_app.btn_deliver_dir,
    ]
    observed = [expected_opts_order[0]]
    cur = expected_opts_order[0]
    for _ in range(len(expected_opts_order) - 1):
        cur = cur.tk_focusNext()
        observed.append(cur)
    assert observed == expected_opts_order

    controls = (
        expected_opts_order
        + list(gui_app._option_checkbuttons)
        + [gui_app.gdrive_folder_entry]
    )
    for geom in ("820x700", "700x580"):
        gui_app.geometry(geom)
        gui_app.queue_listbox.focus_force()
        gui_app.upper_canvas.yview_moveto(0.0)
        gui_app.update()

        bbox = gui_app.upper_canvas.bbox("all")
        total_h = bbox[3] - bbox[1]
        canvas_h = gui_app.upper_canvas.winfo_height()
        assert total_h > canvas_h

        for widget in controls:
            widget.focus_force()
            gui_app.update()
            y0, y1 = gui_app.upper_canvas.yview()
            view_top = y0 * total_h
            view_bottom = y1 * total_h
            widget_top = widget.winfo_rooty() - gui_app.upper_frame.winfo_rooty()
            widget_bottom = widget_top + widget.winfo_height()
            assert widget_top >= view_top - 2, f"{widget} clipped above at {geom}"
            assert widget_bottom <= view_bottom + 2, f"{widget} clipped below at {geom}"

        # Focusing a bottom checkbox scrolled the canvas down
        assert gui_app.upper_canvas.yview()[0] > 0.0

        # Focusing back to the top control scrolls back up
        gui_app.engine_combo.focus_force()
        gui_app.update()
        y0, _ = gui_app.upper_canvas.yview()
        engine_top = (
            gui_app.engine_combo.winfo_rooty() - gui_app.upper_frame.winfo_rooty()
        )
        assert engine_top >= y0 * total_h - 2


def test_btn_run_disabled_contrast_and_cursor_in_preflight_and_execution(
    gui_app, monkeypatch, tmp_path
):
    assert (
        _contrast_ratio(gui.ACTION_BTN_DISABLED_FG, gui.ACTION_BTN_DISABLED_BG) >= 4.5
    )

    # Idle state: btn_run enabled with active colors and hand2 cursor
    assert str(gui_app.btn_run.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_run.cget("bg")).lower() == gui.ACTION_BTN_RUN_BG
    assert str(gui_app.btn_run.cget("fg")).lower() == gui.ACTION_BTN_RUN_FG
    assert str(gui_app.btn_run.cget("cursor")) == "hand2"

    # Simulate PDF preflight transition
    pdf = tmp_path / "livro.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    gui_app.book_queue = [
        {
            "path": str(pdf),
            "status": gui.STATUS_PENDENTE,
            "percent": None,
            "pdf_epub": gui.pej.PdfEpubSettings(mode=gui.pej.MODE_CONVERT).to_dict(),
        }
    ]
    gui_app._refresh_queue_view()

    class _NoopThread:
        def __init__(self, target=None, daemon=None):
            self.target = target

        def start(self):
            return None

    monkeypatch.setattr(gui.threading, "Thread", _NoopThread)
    gui_app.start_queue()
    gui_app.update()
    assert gui_app.queue_checking is True
    assert str(gui_app.btn_run.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_run.cget("bg")).lower() == gui.ACTION_BTN_DISABLED_BG
    assert (
        str(gui_app.btn_run.cget("disabledforeground")).lower()
        == gui.ACTION_BTN_DISABLED_FG
    )
    assert str(gui_app.btn_run.cget("cursor")) == "arrow"

    # Preflight failure restores btn_run active styling
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda *a, **kw: None)
    gui_app._on_queue_preflight_done(
        gui.pej.PreflightReport(missing=[gui.pej.Missing("Pandoc", "instale")])
    )
    gui_app.update()
    assert str(gui_app.btn_run.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_run.cget("bg")).lower() == gui.ACTION_BTN_RUN_BG
    assert str(gui_app.btn_run.cget("cursor")) == "hand2"

    # Active execution disables btn_run with high-contrast muted style and arrow cursor
    gui_app._begin_queue_execution()
    gui_app.update()
    assert gui_app.queue_running is True
    assert str(gui_app.btn_run.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_run.cget("bg")).lower() == gui.ACTION_BTN_DISABLED_BG
    assert (
        str(gui_app.btn_run.cget("disabledforeground")).lower()
        == gui.ACTION_BTN_DISABLED_FG
    )
    assert str(gui_app.btn_run.cget("cursor")) == "arrow"


def test_queue_toolbar_selection_states_and_pdf_activation(gui_app, monkeypatch):
    # Empty queue: only Add is enabled
    assert str(gui_app.btn_add_files.cget("state")) == tk.NORMAL
    for btn in (
        gui_app.btn_remove_selected,
        gui_app.btn_clear_queue,
        gui_app.btn_pdf_epub,
        gui_app.btn_move_up,
        gui_app.btn_move_down,
    ):
        assert str(btn.cget("state")) == tk.DISABLED

    gui_app.book_queue = [
        {"path": "a.epub", "status": gui.STATUS_PENDENTE, "percent": None},
        {"path": "b.pdf", "status": gui.STATUS_PENDENTE, "percent": None},
        {"path": "c.epub", "status": gui.STATUS_PENDENTE, "percent": None},
    ]
    gui_app._refresh_queue_view()
    gui_app.update()

    # Non-empty, no selection: Add and Clear enabled; selection actions disabled
    assert str(gui_app.btn_add_files.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_clear_queue.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_remove_selected.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_pdf_epub.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_move_up.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_move_down.cget("state")) == tk.DISABLED

    # Select first item (non-PDF): remove & move_down enabled; pdf_epub & move_up disabled
    gui_app.queue_listbox.selection_set(0)
    gui_app.queue_listbox.event_generate("<<ListboxSelect>>")
    gui_app.update()
    assert str(gui_app.btn_remove_selected.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_pdf_epub.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_move_up.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_move_down.cget("state")) == tk.NORMAL

    # Select middle item (PDF): remove, pdf_epub, move_up, move_down all enabled
    gui_app.queue_listbox.selection_clear(0, tk.END)
    gui_app.queue_listbox.selection_set(1)
    gui_app.queue_listbox.event_generate("<<ListboxSelect>>")
    gui_app.update()
    assert str(gui_app.btn_remove_selected.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_pdf_epub.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_move_up.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_move_down.cget("state")) == tk.NORMAL

    # Pressing Return and double-clicking single PDF item opens PdfEpubDialog
    opened = []
    monkeypatch.setattr(
        gui_app, "open_pdf_epub_dialog", lambda: opened.append("dialog")
    )
    gui_app.queue_listbox.focus_force()
    gui_app.update()
    gui_app.queue_listbox.event_generate("<Return>")
    gui_app.update()
    assert len(opened) == 1

    bbox = gui_app.queue_listbox.bbox(1)
    assert bbox is not None
    cx, cy = bbox[0] + 10, bbox[1] + bbox[3] // 2
    gui_app.queue_listbox.event_generate("<ButtonPress-1>", x=cx, y=cy)
    gui_app.queue_listbox.event_generate("<ButtonRelease-1>", x=cx, y=cy)
    gui_app.queue_listbox.event_generate("<ButtonPress-1>", x=cx, y=cy)
    gui_app.queue_listbox.event_generate("<ButtonRelease-1>", x=cx, y=cy)
    gui_app.update()
    assert len(opened) == 2

    # Selecting non-PDF item does NOT open PdfEpubDialog on Return
    gui_app.queue_listbox.selection_clear(0, tk.END)
    gui_app.queue_listbox.selection_set(0)
    gui_app.queue_listbox.event_generate("<<ListboxSelect>>")
    gui_app.queue_listbox.event_generate("<Return>")
    gui_app.update()
    assert len(opened) == 2

    # Multi-selection disables move and pdf_epub while keeping remove enabled
    gui_app.queue_listbox.selection_set(0, 1)
    gui_app.queue_listbox.event_generate("<<ListboxSelect>>")
    gui_app.update()
    assert str(gui_app.btn_remove_selected.cget("state")) == tk.NORMAL
    assert str(gui_app.btn_pdf_epub.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_move_up.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_move_down.cget("state")) == tk.DISABLED


def test_completed_toolbar_selection_and_upload_states(gui_app):
    assert len(gui_app._completed_action_buttons) == 6
    # Empty completed list: all 6 buttons disabled
    for btn in gui_app._completed_action_buttons:
        assert str(btn.cget("state")) == tk.DISABLED

    gui_app.completed_books = [
        {"name": "livro1.epub", "path": "livro1.epub", "completed_at": "01/01/2026"},
    ]
    gui_app._refresh_completed_view()
    gui_app.update()

    # Non-empty, no selection: only Limpar Historico enabled
    assert str(gui_app.btn_clear_completed.cget("state")) == tk.NORMAL
    for btn in (
        gui_app.btn_open_completed_folder,
        gui_app.btn_open_completed_file,
        gui_app.btn_gdrive_upload,
        gui_app.btn_deliver_completed,
        gui_app.btn_remove_completed,
    ):
        assert str(btn.cget("state")) == tk.DISABLED

    # Selecting an item enables all 6 buttons
    gui_app.completed_listbox.selection_set(0)
    gui_app.completed_listbox.event_generate("<<ListboxSelect>>")
    gui_app.update()
    for btn in gui_app._completed_action_buttons:
        assert str(btn.cget("state")) == tk.NORMAL

    # Active Drive upload disables only btn_gdrive_upload while keeping others enabled
    gui_app.gdrive_uploading = True
    gui_app._sync_completed_toolbar_state()
    assert str(gui_app.btn_gdrive_upload.cget("state")) == tk.DISABLED
    assert str(gui_app.btn_open_completed_file.cget("state")) == tk.NORMAL


def test_destructive_confirmation_dialogs_default_to_no(gui_app, monkeypatch, tmp_path):
    calls = []

    def _capture_askyesno(title, msg, **kwargs):
        calls.append((title, kwargs.get("default")))
        return False

    monkeypatch.setattr(gui.messagebox, "askyesno", _capture_askyesno)

    # 1. clear_completed
    gui_app.completed_books = [
        {"name": "livro1.epub", "path": str(tmp_path / "livro1.epub")}
    ]
    gui_app.clear_completed()

    # 2. on_close (queue_running branch)
    gui_app.queue_running = True
    gui_app.on_close()
    gui_app.queue_running = False

    # 3. on_close (sample_running branch)
    gui_app.sample_running = True
    gui_app.on_close()
    gui_app.sample_running = False

    # 4. stop_translation
    gui_app.queue_running = True
    gui_app.stop_requested = False
    gui_app.stop_translation()
    gui_app.queue_running = False

    # 5. deliver_selected_completed overwrite confirmation
    src = tmp_path / "livro1.epub"
    src.write_text("translated", encoding="utf-8")
    dest_dir = tmp_path / "dest"
    dest_dir.mkdir()
    (dest_dir / "livro1.epub").write_text("existing", encoding="utf-8")
    gui_app._refresh_completed_view()
    gui_app.completed_listbox.selection_set(0)
    monkeypatch.setattr(gui.filedialog, "askdirectory", lambda *a, **kw: str(dest_dir))
    gui_app.deliver_selected_completed()

    assert len(calls) == 5
    for title, default_btn in calls:
        assert default_btn == gui.messagebox.NO, f"{title!r} missing default=NO"


def test_log_console_sticky_autoscroll_and_jump_to_bottom(gui_app):
    assert gui_app.log_autoscroll_var.get() is True

    # Populate enough lines so the terminal overflows vertically
    for i in range(60):
        gui_app.log(f"linha {i:03d}\n")
    gui_app._drain_log_queue()
    gui_app.update()
    assert gui_app.log_text.yview()[1] >= 0.99

    # Scroll up above the bottom and verify new log ticks do NOT jump back to END
    gui_app.log_text.yview_moveto(0.1)
    gui_app.update()
    y_before = gui_app.log_text.yview()
    assert y_before[1] < 0.99

    gui_app.log("nova linha durante leitura\n")
    gui_app._drain_log_queue()
    gui_app.update()
    assert gui_app.log_text.yview()[1] < 0.99
    assert str(gui_app.log_text.cget("state")) == tk.DISABLED

    # Clicking 'Ir ao fim' scrolls to bottom and resumes auto-scroll
    gui_app.scroll_log_to_bottom()
    gui_app.update()
    assert gui_app.log_autoscroll_var.get() is True
    assert gui_app.log_text.yview()[1] >= 0.99

    gui_app.log("linha apos voltar ao fim\n")
    gui_app._drain_log_queue()
    gui_app.update()
    assert gui_app.log_text.yview()[1] >= 0.99

    # Unchecking Auto-rolar stops auto-scrolling even when at the bottom
    gui_app.log_autoscroll_var.set(False)
    for i in range(20):
        gui_app.log(f"extra {i:02d}\n")
    gui_app._drain_log_queue()
    gui_app.update()
    assert gui_app.log_text.yview()[1] < 0.99


def test_context_selector_and_chapter_picker_layout_and_engine_compatibility(gui_app):
    # Fits cleanly inside opts_frame at 700x580 under 1.0x and 1.5x DPI scaling
    base_scaling = float(gui_app.tk.call("tk", "scaling"))
    try:
        for scale_factor in (1.0, 1.5):
            gui_app.tk.call("tk", "scaling", base_scaling * scale_factor)
            gui_app.geometry("700x580")
            gui_app.update()
            opts_right = (
                gui_app.opts_frame.winfo_rootx() + gui_app.opts_frame.winfo_width()
            )
            for widget in (
                gui_app.context_mode_combo,
                gui_app.btn_epub_chapters,
                gui_app.btn_epub_chapters_clear,
                gui_app.chapter_filter_badge_lbl,
            ):
                assert widget.winfo_width() > 0
                assert widget.winfo_rootx() + widget.winfo_width() <= opts_right + 2
    finally:
        if gui_app.winfo_exists():
            gui_app.tk.call("tk", "scaling", base_scaling)

    # OpenAI: all 3 context options enabled
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    assert str(gui_app.context_mode_combo.cget("state")) == "readonly"
    assert tuple(gui_app.context_mode_combo.cget("values")) == (
        "Desativado",
        "Janela anterior",
        "Sessão",
    )
    gui_app.context_mode_var.set("session")
    assert gui_app.context_mode_label_var.get() == "Sessão"

    # Gemini: session unsupported -> downgraded to Desativado, only window allowed
    gui_app.engine_var.set("Google Gemini API")
    gui_app.on_engine_change()
    assert str(gui_app.context_mode_combo.cget("state")) == "readonly"
    assert tuple(gui_app.context_mode_combo.cget("values")) == (
        "Desativado",
        "Janela anterior",
    )
    assert gui_app.context_mode_var.get() == ""
    assert gui_app.context_mode_label_var.get() == "Desativado"

    # Google Tradutor: non-LLM -> context combobox disabled
    gui_app.engine_var.set("Google Tradutor (Grátis / Sem API Key)")
    gui_app.on_engine_change()
    assert str(gui_app.context_mode_combo.cget("state")) == tk.DISABLED

    # Antigravity: non-make_book -> context combobox disabled
    gui_app.engine_var.set("Antigravity CLI (Agent / bbm-plan)")
    gui_app.on_engine_change()
    assert str(gui_app.context_mode_combo.cget("state")) == tk.DISABLED

    # Claude with Batch API toggled on -> context combobox disabled
    gui_app.engine_var.set("Claude (Anthropic API Key)")
    gui_app.batch_api_var.set(False)
    gui_app.on_engine_change()
    assert str(gui_app.context_mode_combo.cget("state")) == "readonly"
    gui_app.batch_api_var.set(True)
    gui_app._on_batch_api_toggle()
    assert str(gui_app.context_mode_combo.cget("state")) == tk.DISABLED
    gui_app.batch_api_var.set(False)
    gui_app._on_batch_api_toggle()
    assert str(gui_app.context_mode_combo.cget("state")) == "readonly"


def test_context_mode_persists_across_restart(monkeypatch, tmp_path):
    prefs_file = tmp_path / ".gui_prefs.json"
    keys_file = tmp_path / ".gui_keys.json"
    monkeypatch.setattr(gui, "load_saved_queue", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_completed", lambda *a, **kw: [])
    monkeypatch.setattr(gui, "load_saved_key", lambda *a, **kw: "")
    monkeypatch.setattr(gui, "load_saved_dir", lambda *a, **kw: str(tmp_path))
    monkeypatch.setattr(gui, "save_queue_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "save_completed_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui, "PREFS_FILE", str(prefs_file))
    monkeypatch.setattr(gui, "KEYS_FILE", str(keys_file))
    monkeypatch.setattr(gui, "CONFIG_FILE", str(tmp_path / ".gui_config.txt"))

    try:
        app1 = gui.TranslatorApp()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    try:
        app1.engine_var.set("OpenAI (API Key)")
        app1.on_engine_change()
        app1.context_mode_label_var.set("Sessão")
        app1._on_context_combo_selected()
        assert app1.context_mode_var.get() == "session"
        assert app1._build_run_config().context_mode == "session"
    finally:
        if app1.winfo_exists():
            app1.destroy()

    app2 = gui.TranslatorApp()
    try:
        app2.update()
        assert app2.context_mode_var.get() == "session"
        assert app2.context_mode_label_var.get() == "Sessão"
        assert app2._build_run_config().context_mode == "session"
    finally:
        if app2.winfo_exists():
            app2.destroy()


def _iter_descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from _iter_descendants(child)


def test_no_gray_labels_and_muted_text_color_contrast(gui_app, monkeypatch):
    from book_maker import gui_dialogs, gui_state

    assert gui_state.MUTED_TEXT_COLOR == "#555555"
    assert gui_dialogs.MUTED_TEXT_COLOR == gui_state.MUTED_TEXT_COLOR
    assert gui.MUTED_TEXT_COLOR == gui_state.MUTED_TEXT_COLOR
    assert _contrast_ratio(gui.MUTED_TEXT_COLOR, "#f0f0f0") >= 4.5
    assert _contrast_ratio(gui.MUTED_TEXT_COLOR, "#d9d9d9") >= 4.5

    def _assert_no_gray_labels():
        for widget in _iter_descendants(gui_app):
            if isinstance(widget, (tk.Label, ttk.Label)):
                fg = str(widget.cget("foreground")).strip().lower()
                assert fg not in {
                    "gray",
                    "grey",
                    "#808080",
                }, f"Low-contrast gray foreground on {widget!r}: {fg!r}"

    _assert_no_gray_labels()

    # Verify dynamic status transitions also use MUTED_TEXT_COLOR
    for names in gui.FORMAT_ENV_KEYS.values():
        for name in names:
            monkeypatch.delenv(name, raising=False)

    gui_app.engine_var.set("Google Tradutor (Grátis / Sem API Key)")
    gui_app.on_engine_change()
    gui_app.update()
    assert (
        str(gui_app.key_status_lbl.cget("foreground")).lower() == gui.MUTED_TEXT_COLOR
    )
    assert (
        str(gui_app.glossary_status_lbl.cget("foreground")).lower()
        == gui.MUTED_TEXT_COLOR
    )
    assert (
        str(gui_app.prompt_status_lbl.cget("foreground")).lower()
        == gui.MUTED_TEXT_COLOR
    )
    _assert_no_gray_labels()

    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.key_var.set("")
    gui_app.glossary_path_var.set("")
    gui_app.prompt_var.set(gui.PROMPT_DEFAULT_LABEL)
    gui_app.update()
    assert (
        str(gui_app.key_status_lbl.cget("foreground")).lower() == gui.MUTED_TEXT_COLOR
    )
    assert (
        str(gui_app.glossary_status_lbl.cget("foreground")).lower()
        == gui.MUTED_TEXT_COLOR
    )
    assert (
        str(gui_app.prompt_status_lbl.cget("foreground")).lower()
        == gui.MUTED_TEXT_COLOR
    )
    _assert_no_gray_labels()


def test_action_bar_buttons_have_visible_focus_rings(gui_app):
    action_buttons = (
        gui_app.btn_run,
        gui_app.btn_sample,
        gui_app.btn_plan_preview,
        gui_app.btn_pause,
        gui_app.btn_stop,
    )
    for btn in action_buttons:
        assert int(btn.cget("highlightthickness")) > 0
        assert str(btn.cget("highlightcolor")).lower() == "#0d631b"
        assert str(btn.cget("highlightbackground")) != ""
