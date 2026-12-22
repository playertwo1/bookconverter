"""Unit and Tk tests for GlossaryEditorDialog and main-window glossary editor wiring."""

import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_gui_queue import gui  # noqa: E402

from book_maker import gui_dialogs  # noqa: E402
from book_maker.glossary import Glossary, GlossaryEntry  # noqa: E402


def _walk_widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk_widgets(child)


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


def test_validate_glossary_row_blocks_empty_and_malformed_inputs():
    entry, err = gui_dialogs.validate_glossary_row("  Arrakis ", " Duna ", " planeta ")
    assert err is None
    assert entry == GlossaryEntry("Arrakis", "Duna", "planeta")

    entry_no_note, err = gui_dialogs.validate_glossary_row("Fremen", "Fremen", "")
    assert err is None
    assert entry_no_note == GlossaryEntry("Fremen", "Fremen", "")

    for term, translation, note, expected_substr in (
        ("", "", "", "Termo"),
        ("", "Duna", "", "Termo"),
        ("Arrakis", "", "", "Tradução"),
        ("Arrakis -> Dune", "Duna", "", "->"),
        ("Arrakis \u2192 Dune", "Duna", "", "\u2192"),
        ("Arrakis #1", "Duna", "", "#"),
        ("Arrakis", "Duna # nota", "", "#"),
        ("Arrakis\nLine2", "Duna", "", "quebras de linha"),
        ("Arrakis", "Duna\nLine2", "", "quebras de linha"),
        ("Arrakis", "Duna", "nota\n2", "quebras de linha"),
    ):
        bad, msg = gui_dialogs.validate_glossary_row(term, translation, note)
        assert bad is None
        assert msg is not None and expected_substr in msg


def test_find_duplicate_glossary_terms_is_case_insensitive():
    entries = [
        GlossaryEntry("Arrakis", "Duna"),
        GlossaryEntry("Fremen", "Fremen"),
        GlossaryEntry("arrakis", "Arrakis"),
        GlossaryEntry("ARRAKIS", "Duna"),
        GlossaryEntry("fremen", "Homens Livres"),
    ]
    assert gui_dialogs.find_duplicate_glossary_terms(entries) == ["arrakis", "fremen"]


def test_validate_and_serialize_glossary_entries_roundtrip(tmp_path):
    entries = [
        GlossaryEntry("Paul Atreides", "Paul Atreides", "protagonista"),
        GlossaryEntry("Bene Gesserit", "Bene Gesserit", ""),
        GlossaryEntry("北京", "Pequim", "capital"),
    ]
    validated, err = gui_dialogs.validate_glossary_entries(entries)
    assert err is None
    assert validated == entries

    serialized = gui_dialogs.serialize_glossary_entries(validated)
    assert serialized == (
        "Paul Atreides \u2192 Paul Atreides # protagonista\n"
        "Bene Gesserit \u2192 Bene Gesserit\n"
        "北京 \u2192 Pequim # capital\n"
    )

    out_path = tmp_path / "glossario_utf8.txt"
    out_path.write_text(serialized, encoding="utf-8")

    parsed = Glossary.from_file(out_path)
    assert list(parsed.entries) == entries

    checked, check_err = gui.validate_glossary_file(str(out_path))
    assert check_err is None
    assert checked is not None
    assert len(checked) == 3


def test_validate_glossary_entries_blocks_duplicates_and_empty_rows():
    validated, err = gui_dialogs.validate_glossary_entries(
        [
            GlossaryEntry("Dune", "Duna"),
            GlossaryEntry("dune", "Dunas"),
        ]
    )
    assert validated is None
    assert err is not None and "duplicado" in err.lower()

    validated_empty, err_empty = gui_dialogs.validate_glossary_entries(
        [GlossaryEntry("Dune", "")]
    )
    assert validated_empty is None
    assert err_empty is not None and "Tradução" in err_empty


# ---------------------------------------------------------------------------
# Tk GUI tests (skipped automatically when no display is available)
# ---------------------------------------------------------------------------


def test_glossary_editor_create_new_and_save_utf8(gui_app, tmp_path, monkeypatch):
    target = tmp_path / "novo_glossario.txt"
    monkeypatch.setattr(
        gui_dialogs.filedialog,
        "asksaveasfilename",
        lambda *a, **kw: str(target),
    )

    dlg = gui.GlossaryEditorDialog(gui_app, initial_path="")
    try:
        dlg.update()
        assert dlg.entries == []
        assert "Novo glossário" in dlg.file_lbl.cget("text")

        # Add first entry with note
        dlg.term_var.set("Shai-Hulud")
        dlg.translation_var.set("Shai-Hulud")
        dlg.note_var.set("verme da areia")
        assert dlg._add_entry() is True

        # Add second entry without note
        dlg.term_var.set("Spice Melange")
        dlg.translation_var.set("Especiaria Melange")
        dlg.note_var.set("")
        assert dlg._add_entry() is True

        assert len(dlg.tree.get_children()) == 2
        assert dlg.count_lbl.cget("text") == "2 termos"

        # Save prompts file dialog because current_path is empty
        assert dlg._save() is True
        assert dlg.result_path == str(target)
        assert not dlg.winfo_exists()
    finally:
        if dlg.winfo_exists():
            dlg.destroy()

    assert target.exists()
    content = target.read_text(encoding="utf-8")
    assert "Shai-Hulud \u2192 Shai-Hulud # verme da areia\n" in content
    assert "Spice Melange \u2192 Especiaria Melange\n" in content

    glossary, err = gui.validate_glossary_file(str(target))
    assert err is None
    assert len(glossary) == 2


def test_glossary_editor_loads_searches_edits_removes_and_saves_in_place(
    gui_app, tmp_path
):
    gloss_file = tmp_path / "existente.txt"
    gloss_file.write_text(
        "Arrakis -> Arrakis # planeta\n"
        "Fremen -> Fremen\n"
        "Kwisatz Haderach -> Kwisatz Haderach # título\n",
        encoding="utf-8",
    )

    dlg = gui.GlossaryEditorDialog(gui_app, initial_path=str(gloss_file))
    try:
        dlg.update()
        assert len(dlg.entries) == 3
        assert len(dlg.tree.get_children()) == 3

        # Search filters visible rows without losing underlying entries
        dlg.search_var.set("planeta")
        dlg.update()
        assert dlg.tree.get_children() == ("0",)
        assert dlg.count_lbl.cget("text") == "1/3 termos"

        # Clear search
        dlg.btn_clear_search.invoke()
        dlg.update()
        assert len(dlg.tree.get_children()) == 3

        # Edit row 0 (Arrakis -> Duna)
        dlg.tree.selection_set("0")
        dlg.update()
        assert dlg._edit_or_update_entry() is True
        assert dlg.btn_edit.cget("text") == "Atualizar"
        dlg.translation_var.set("Duna")
        dlg.note_var.set("planeta deserto")
        assert dlg._edit_or_update_entry() is True
        assert dlg.entries[0] == GlossaryEntry("Arrakis", "Duna", "planeta deserto")

        # Remove row 1 (Fremen)
        dlg.tree.selection_set("1")
        dlg.update()
        assert dlg._remove_selected_entry() is True
        assert [e.term for e in dlg.entries] == ["Arrakis", "Kwisatz Haderach"]

        # Add a new row
        dlg.term_var.set("Gom Jabbar")
        dlg.translation_var.set("Gom Jabbar")
        dlg.note_var.set("agulha envenenada")
        assert dlg._add_entry() is True

        # Save in place (no filedialog needed)
        assert dlg._save() is True
        assert dlg.result_path == str(gloss_file)
    finally:
        if dlg.winfo_exists():
            dlg.destroy()

    reloaded, err = gui.validate_glossary_file(str(gloss_file))
    assert err is None
    assert list(reloaded.entries) == [
        GlossaryEntry("Arrakis", "Duna", "planeta deserto"),
        GlossaryEntry("Kwisatz Haderach", "Kwisatz Haderach", "título"),
        GlossaryEntry("Gom Jabbar", "Gom Jabbar", "agulha envenenada"),
    ]


def test_glossary_editor_blocks_invalid_rows_and_duplicates_with_inline_feedback(
    gui_app, tmp_path, monkeypatch
):
    saved = []
    monkeypatch.setattr(
        gui_dialogs.filedialog,
        "asksaveasfilename",
        lambda *a, **kw: saved.append(True) or str(tmp_path / "should_not_save.txt"),
    )

    dlg = gui.GlossaryEditorDialog(gui_app, initial_path="")
    try:
        dlg.update()

        # Empty term is blocked
        dlg.term_var.set("")
        dlg.translation_var.set("Duna")
        assert dlg._add_entry() is False
        assert "Termo" in dlg.error_lbl.cget("text")
        assert dlg.entries == []

        # Empty translation is blocked
        dlg.term_var.set("Arrakis")
        dlg.translation_var.set("   ")
        assert dlg._add_entry() is False
        assert "Tradução" in dlg.error_lbl.cget("text")
        assert dlg.entries == []

        # Valid add succeeds and clears error
        dlg.translation_var.set("Duna")
        assert dlg._add_entry() is True
        assert dlg.error_lbl.cget("text") == ""

        # Case-insensitive duplicate is blocked immediately on Add
        dlg.term_var.set("arrakis")
        dlg.translation_var.set("Arrakis")
        assert dlg._add_entry() is False
        assert "duplicado" in dlg.error_lbl.cget("text").lower()
        assert len(dlg.entries) == 1

        # Save also blocks if invalid pending form exists
        dlg.term_var.set("Fremen")
        dlg.translation_var.set("")
        assert dlg._save_as() is False
        assert "Tradução" in dlg.error_lbl.cget("text")
        assert saved == []

        # Clear form and inject duplicate directly to verify pre-save duplicate guard
        dlg._clear_form()
        dlg.entries.append(GlossaryEntry("ARRAKIS", "Outro"))
        assert dlg._save_as() is False
        assert "duplicado" in dlg.error_lbl.cget("text").lower()
        assert saved == []
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_glossary_editor_save_as_writes_new_file_preserving_original(
    gui_app, tmp_path, monkeypatch
):
    orig = tmp_path / "orig.txt"
    orig.write_text("Arrakis -> Arrakis\n", encoding="utf-8")
    copy_path = tmp_path / "copia.txt"
    monkeypatch.setattr(
        gui_dialogs.filedialog,
        "asksaveasfilename",
        lambda *a, **kw: str(copy_path),
    )

    dlg = gui.GlossaryEditorDialog(gui_app, initial_path=str(orig))
    try:
        dlg.update()
        dlg.term_var.set("Fremen")
        dlg.translation_var.set("Fremen")
        assert dlg._add_entry() is True
        assert dlg._save_as() is True
        assert dlg.result_path == str(copy_path)
    finally:
        if dlg.winfo_exists():
            dlg.destroy()

    assert orig.read_text(encoding="utf-8") == "Arrakis -> Arrakis\n"
    reloaded, err = gui.validate_glossary_file(str(copy_path))
    assert err is None
    assert len(reloaded) == 2


def test_main_window_edit_glossary_button_refreshes_path_status_and_respects_busy(
    gui_app, tmp_path, monkeypatch
):
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.update()

    assert str(gui_app.btn_glossary_edit.cget("state")) == tk.NORMAL

    # Fits within opts_frame at 700x580
    opts_right = gui_app.opts_frame.winfo_rootx() + gui_app.opts_frame.winfo_width()
    assert (
        gui_app.btn_glossary_edit.winfo_rootx()
        + gui_app.btn_glossary_edit.winfo_width()
        <= opts_right + 2
    )

    # Opening editor and saving updates glossary_path_var and glossary_status_lbl
    saved_file = tmp_path / "livro_glossario.txt"

    class _FakeSavedDialog:
        def __init__(self, app, initial_path=""):
            self.initial_path = initial_path
            saved_file.write_text(
                "Arrakis \u2192 Duna\nFremen \u2192 Fremen\n", encoding="utf-8"
            )
            self.result_path = str(saved_file)

    monkeypatch.setattr(gui, "GlossaryEditorDialog", _FakeSavedDialog)
    monkeypatch.setattr(gui_app, "wait_window", lambda _dlg: None)

    gui_app.btn_glossary_edit.invoke()
    gui_app.update()
    assert gui_app.glossary_path_var.get() == str(saved_file)
    assert "2 termos válidos" in gui_app.glossary_status_lbl.cget("text")

    # In-place update (same path, now 3 terms) refreshes glossary_status_lbl too
    class _FakeUpdatedInPlaceDialog:
        def __init__(self, app, initial_path=""):
            assert initial_path == str(saved_file)
            saved_file.write_text(
                "Arrakis \u2192 Duna\nFremen \u2192 Fremen\nMentat \u2192 Mentat\n",
                encoding="utf-8",
            )
            self.result_path = str(saved_file)

    monkeypatch.setattr(gui, "GlossaryEditorDialog", _FakeUpdatedInPlaceDialog)
    gui_app.btn_glossary_edit.invoke()
    gui_app.update()
    assert "3 termos válidos" in gui_app.glossary_status_lbl.cget("text")

    # Busy states disable btn_glossary_edit and block _edit_glossary_dialog
    opened = []
    monkeypatch.setattr(
        gui,
        "GlossaryEditorDialog",
        lambda *a, **kw: opened.append(True),
    )
    for flag in (
        "queue_running",
        "queue_checking",
        "sample_running",
        "plan_preview_running",
    ):
        setattr(gui_app, flag, True)
        gui_app._set_controls_locked(True)
        gui_app._update_quality_controls_for_engine()
        assert str(gui_app.btn_glossary_edit.cget("state")) == tk.DISABLED
        gui_app._edit_glossary_dialog()
        setattr(gui_app, flag, False)
        gui_app._set_controls_locked(False)

    assert opened == []

    # Engines without glossary support disable btn_glossary_edit
    gui_app.engine_var.set("Claude (Anthropic API Key)")
    gui_app.on_engine_change()
    assert str(gui_app.btn_glossary_edit.cget("state")) == tk.DISABLED


def test_glossary_editor_modal_ergonomics_and_unsaved_guard(gui_app, monkeypatch):
    dlg = gui.GlossaryEditorDialog(gui_app, initial_path="")
    try:
        dlg.update()
        # No low-contrast 'gray' labels
        for w in _walk_widgets(dlg):
            if isinstance(w, (tk.Label, ttk.Label)):
                assert str(w.cget("foreground") or "").strip().lower() != "gray"

        # Initial focus is term_entry
        assert dlg.focus_lastfor() == dlg.term_entry

        # Modify entries -> Escape prompts to discard; declining keeps dialog open
        dlg.term_var.set("Arrakis")
        dlg.translation_var.set("Duna")
        assert dlg._add_entry() is True

        prompts = []
        monkeypatch.setattr(
            gui_dialogs.messagebox,
            "askyesno",
            lambda *a, **kw: prompts.append(a[0]) or False,
        )
        dlg.term_entry.focus_force()
        dlg.update()
        dlg.term_entry.event_generate("<Escape>")
        dlg.update()
        assert len(prompts) == 1
        assert dlg.winfo_exists()

        # Accepting closes dialog and releases grab
        released = []
        orig_release = dlg.grab_release
        monkeypatch.setattr(
            dlg, "grab_release", lambda: released.append(True) or orig_release()
        )
        monkeypatch.setattr(
            gui_dialogs.messagebox,
            "askyesno",
            lambda *a, **kw: True,
        )
        dlg.term_entry.event_generate("<Escape>")
        dlg.update()
        assert not dlg.winfo_exists()
        assert len(released) >= 1
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_glossary_editor_guards_pending_new_entry_input_on_close(gui_app, monkeypatch):
    dlg = gui.GlossaryEditorDialog(gui_app, initial_path="")
    try:
        dlg.update()
        assert dlg._has_pending_form_changes() is False
        assert dlg._has_unsaved_changes() is False

        # Whitespace-only input does not count as pending changes
        dlg.term_var.set("   ")
        dlg.translation_var.set("  ")
        dlg.note_var.set(" ")
        assert dlg._has_pending_form_changes() is False
        assert dlg._has_unsaved_changes() is False

        # Any non-empty pending field (term, translation, or note) flags unsaved changes
        for var in (dlg.term_var, dlg.translation_var, dlg.note_var):
            dlg._clear_form()
            var.set("rascunho")
            assert dlg._has_pending_form_changes() is True
            assert dlg._has_unsaved_changes() is True

        prompts = []
        monkeypatch.setattr(
            gui_dialogs.messagebox,
            "askyesno",
            lambda *a, **kw: prompts.append(a[0]) or False,
        )
        dlg._request_close()
        dlg.update()
        assert len(prompts) == 1
        assert dlg.winfo_exists()

        monkeypatch.setattr(
            gui_dialogs.messagebox,
            "askyesno",
            lambda *a, **kw: prompts.append(a[0]) or True,
        )
        dlg._request_close()
        dlg.update()
        assert len(prompts) == 2
        assert not dlg.winfo_exists()
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_glossary_editor_row_edit_unsaved_guard_and_escape_behavior(
    gui_app, tmp_path, monkeypatch
):
    gloss_file = tmp_path / "glossario.txt"
    gloss_file.write_text("Arrakis -> Duna # planeta\n", encoding="utf-8")

    # 1. Opening a row for editing without changes does NOT prompt on Cancel
    dlg = gui.GlossaryEditorDialog(gui_app, initial_path=str(gloss_file))
    try:
        dlg.update()
        dlg.tree.selection_set("0")
        dlg.update()
        assert dlg._start_edit_selected() is True
        assert dlg._editing_index == 0
        assert dlg._has_pending_form_changes() is False
        assert dlg._has_unsaved_changes() is False

        prompts = []
        monkeypatch.setattr(
            gui_dialogs.messagebox,
            "askyesno",
            lambda *a, **kw: prompts.append(a[0]) or False,
        )
        dlg._request_close()
        dlg.update()
        assert prompts == []
        assert not dlg.winfo_exists()
    finally:
        if dlg.winfo_exists():
            dlg.destroy()

    # 2. Escape cancels unchanged row edit cleanly without closing dialog;
    #    modified row edit prompts on Escape and Cancel.
    dlg2 = gui.GlossaryEditorDialog(gui_app, initial_path=str(gloss_file))
    try:
        dlg2.update()
        dlg2.tree.selection_set("0")
        dlg2.update()
        assert dlg2._start_edit_selected() is True

        prompts = []
        monkeypatch.setattr(
            gui_dialogs.messagebox,
            "askyesno",
            lambda *a, **kw: prompts.append(a[0]) or False,
        )

        # Escape with unchanged fields cancels row edit, no prompt, dialog stays open
        dlg2.term_entry.focus_force()
        dlg2.update()
        dlg2.term_entry.event_generate("<Escape>")
        dlg2.update()
        assert prompts == []
        assert dlg2.winfo_exists()
        assert dlg2._editing_index is None
        assert dlg2.term_var.get() == ""

        # Start editing again and modify translation
        dlg2.tree.selection_set("0")
        dlg2.update()
        assert dlg2._start_edit_selected() is True
        dlg2.translation_var.set("Duna (editado)")
        assert dlg2._has_pending_form_changes() is True
        assert dlg2._has_unsaved_changes() is True

        # Cancel (_request_close) prompts and keeps dialog open when declined
        dlg2._request_close()
        dlg2.update()
        assert len(prompts) == 1
        assert dlg2.winfo_exists()
        assert dlg2._editing_index == 0

        # Escape prompts; declining keeps editing active
        dlg2.term_entry.focus_force()
        dlg2.update()
        dlg2.term_entry.event_generate("<Escape>")
        dlg2.update()
        assert len(prompts) == 2
        assert dlg2.winfo_exists()
        assert dlg2._editing_index == 0

        # Escape prompts; accepting cancels row edit but keeps dialog open
        monkeypatch.setattr(
            gui_dialogs.messagebox,
            "askyesno",
            lambda *a, **kw: prompts.append(a[0]) or True,
        )
        dlg2.term_entry.event_generate("<Escape>")
        dlg2.update()
        assert len(prompts) == 3
        assert dlg2.winfo_exists()
        assert dlg2._editing_index is None
        assert dlg2.entries[0] == GlossaryEntry("Arrakis", "Duna", "planeta")

        # Second Escape (no longer editing, no unsaved changes) closes dialog cleanly
        dlg2.term_entry.event_generate("<Escape>")
        dlg2.update()
        assert len(prompts) == 3
        assert not dlg2.winfo_exists()
    finally:
        if dlg2.winfo_exists():
            dlg2.destroy()


def test_glossary_editor_clear_search_state_focus_and_empty_states(gui_app):
    dlg = gui.GlossaryEditorDialog(gui_app, initial_path="")
    try:
        dlg.update()

        # Empty glossary: btn_clear_search disabled, empty-state label visible
        assert str(dlg.btn_clear_search.cget("state")) == tk.DISABLED
        assert dlg._empty_state_lbl.winfo_ismapped()
        assert "Nenhum termo" in dlg._empty_state_lbl.cget("text")

        # Whitespace-only search keeps btn_clear_search disabled
        dlg.search_var.set("   ")
        dlg.update()
        assert str(dlg.btn_clear_search.cget("state")) == tk.DISABLED

        # Adding an entry hides empty-state label
        dlg.search_var.set("")
        dlg.term_var.set("Arrakis")
        dlg.translation_var.set("Duna")
        dlg.note_var.set("planeta")
        assert dlg._add_entry() is True
        dlg.update()
        assert not dlg._empty_state_lbl.winfo_ismapped()
        assert str(dlg.btn_clear_search.cget("state")) == tk.DISABLED

        # Zero-match search enables btn_clear_search and shows no-match message
        dlg.search_var.set("inexistente")
        dlg.update()
        assert str(dlg.btn_clear_search.cget("state")) == tk.NORMAL
        assert dlg.tree.get_children() == ()
        assert dlg._empty_state_lbl.winfo_ismapped()
        assert "corresponde" in dlg._empty_state_lbl.cget("text").lower()

        # Clicking btn_clear_search clears query, restores rows, hides label, focuses search_entry
        dlg.term_entry.focus_force()
        dlg.update()
        dlg.btn_clear_search.invoke()
        dlg.update()
        assert dlg.search_var.get() == ""
        assert str(dlg.btn_clear_search.cget("state")) == tk.DISABLED
        assert len(dlg.tree.get_children()) == 1
        assert not dlg._empty_state_lbl.winfo_ismapped()
        assert dlg.focus_lastfor() == dlg.search_entry
    finally:
        if dlg.winfo_exists():
            dlg.destroy()
