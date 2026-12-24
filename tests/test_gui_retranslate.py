"""Testes unitarios e de GUI para a retraducao seletiva de EPUB (--retranslate)."""

import os
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

from ebooklib import epub
import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_gui_queue import gui  # noqa: E402

from book_maker import gui_commands, gui_dialogs, gui_state  # noqa: E402


def _create_sample_epub(path: Path, chapters: list[tuple[str, str, str]]) -> Path:
    book = epub.EpubBook()
    book.set_identifier(f"id-{path.stem}")
    book.set_title(path.stem)
    book.set_language("en")

    spine = ["nav"]
    toc = []
    for file_name, title, body_html in chapters:
        item = epub.EpubHtml(
            title=title,
            file_name=file_name,
            lang="en",
        )
        item.content = f"<html><body><h1>{title}</h1>{body_html}</body></html>"
        book.add_item(item)
        spine.append(item)
        toc.append(item)

    book.toc = tuple(toc)
    book.spine = spine
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    epub.write_epub(str(path), book, {})
    return path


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
# Pure unit tests (no Tk display required)
# ---------------------------------------------------------------------------


def test_build_retranslate_command_auto_chapter_single_paragraph():
    cmd = gui_commands.build_retranslate_command(
        "python",
        "/books/src.epub",
        "/books/src_bilingual.epub",
        chapter_file="",
        start_str="It was the best of times",
        end_str="",
        engine="OpenAI (API Key)",
        lang="pt-br",
        api_key="sk-test",
        model="gpt-4o-mini",
        glossary_path="/books/glossary.txt",
        prompt_arg="prompt_template.json",
        base_dir="/app/repo",
    )

    assert cmd[0] == "python"
    assert cmd[1] == os.path.join("/app/repo", "make_book.py")
    assert cmd[cmd.index("--book_name") + 1] == "/books/src.epub"
    assert cmd[cmd.index("--language") + 1] == "pt-br"
    assert cmd[cmd.index("--api_format") + 1] == "openai"
    assert cmd[cmd.index("--key") + 1] == "sk-test"
    assert cmd[cmd.index("--model") + 1] == "gpt-4o-mini"
    assert cmd[cmd.index("--glossary") + 1] == "/books/glossary.txt"
    assert "--prompt" in cmd

    idx = cmd.index("--retranslate")
    assert cmd[idx + 1 : idx + 5] == [
        "/books/src_bilingual.epub",
        "",
        "It was the best of times",
        "",
    ]


def test_build_retranslate_command_explicit_chapter_and_range():
    cmd = gui_commands.build_retranslate_command(
        "python",
        "/books/src.epub",
        "/books/src_bilingual.epub",
        chapter_file="OEBPS/ch02.xhtml",
        start_str="Start paragraph snippet",
        end_str="End paragraph snippet",
        engine="Claude (Anthropic API Key)",
        lang="Portuguese",
        api_key="sk-ant-test",
        model="claude-sonnet-5",
        translation_color="#1e6091",
        context_mode="window",
        base_dir="/app/repo",
    )

    idx = cmd.index("--retranslate")
    assert cmd[idx + 1 : idx + 5] == [
        "/books/src_bilingual.epub",
        "OEBPS/ch02.xhtml",
        "Start paragraph snippet",
        "End paragraph snippet",
    ]
    assert cmd[cmd.index("--api_format") + 1] == "anthropic"
    assert cmd[cmd.index("--translation_color") + 1] == "#1e6091"
    assert cmd[cmd.index("--use_context") + 1] == "window"


def test_build_retranslate_command_omits_incompatible_flags():
    cmd = gui_commands.build_retranslate_command(
        "python",
        "/books/src.epub",
        "/books/src_bilingual.epub",
        chapter_file="",
        start_str="Opening sentence",
        end_str="Closing sentence",
        engine="Claude (Anthropic API Key)",
        lang="pt-br",
        api_key="sk-ant-test",
        model="claude-sonnet-5",
        batch_api=True,
        test_mode=True,
        test_num=10,
        has_checkpoint=True,
        resume_wanted=True,
        base_dir="/app/repo",
    )

    assert "--batch-api" not in cmd
    assert "--test" not in cmd
    assert "--test_num" not in cmd
    assert "--resume" not in cmd
    assert "--single_translate" not in cmd
    assert "--only_filelist" not in cmd
    assert "--exclude_filelist" not in cmd
    assert "--retranslate" in cmd


def test_build_retranslate_command_validates_required_arguments():
    with pytest.raises(ValueError, match=r"\.epub"):
        gui_commands.build_retranslate_command(
            "python",
            "/books/src.txt",
            "/books/src_bilingual.epub",
            start_str="Hello",
        )

    with pytest.raises(ValueError, match=r"\.epub"):
        gui_commands.build_retranslate_command(
            "python",
            "/books/src.epub",
            "/books/src_bilingual.pdf",
            start_str="Hello",
        )

    with pytest.raises(ValueError, match="texto inicial"):
        gui_commands.build_retranslate_command(
            "python",
            "/books/src.epub",
            "/books/src_bilingual.epub",
            start_str="   ",
        )


def test_validate_retranslate_inputs_messages(tmp_path):
    src = tmp_path / "book.epub"
    trans = tmp_path / "book_bilingual.epub"
    txt = tmp_path / "notes.txt"
    src.write_bytes(b"epub")
    trans.write_bytes(b"epub")
    txt.write_text("hi", encoding="utf-8")

    # Missing all required inputs
    errs = gui_commands.validate_retranslate_inputs("", "", "")
    assert len(errs) == 3
    assert any("EPUB original" in e for e in errs)
    assert any("EPUB traduzido" in e for e in errs)
    assert any("texto inicial" in e for e in errs)

    # Wrong extension & non-existent files
    errs = gui_commands.validate_retranslate_inputs(
        str(txt), str(tmp_path / "missing.epub"), "Hello"
    )
    assert any(".epub" in e for e in errs)
    assert any("não encontrado" in e for e in errs)

    # Identical source and translated EPUB
    errs = gui_commands.validate_retranslate_inputs(str(src), str(src), "Hello")
    assert any("diferente" in e for e in errs)

    # Valid inputs
    assert gui_commands.validate_retranslate_inputs(str(src), str(trans), "Hello") == []


# ---------------------------------------------------------------------------
# Tk / GUI tests (run under xvfb-run)
# ---------------------------------------------------------------------------


def _drain_until(app, predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app._drain_log_queue()
        app.update()
        if predicate():
            return True
        time.sleep(0.02)
    app._drain_log_queue()
    app.update()
    return predicate()


def test_retranslate_dialog_validation_blocks_launch_with_portuguese_feedback(
    gui_app, tmp_path
):
    dlg = gui_dialogs.RetranslateDialog(gui_app)
    try:
        gui_app.update()
        # Submit with empty fields
        dlg._submit()
        gui_app.update()
        assert dlg.winfo_exists()
        assert dlg.result is None
        err = dlg.error_lbl.cget("text")
        assert "EPUB original" in err
        assert "EPUB traduzido" in err
        assert "texto inicial" in err

        # Provide valid EPUB files but leave start text empty
        src = tmp_path / "src.epub"
        trans = tmp_path / "src_bilingual.epub"
        _create_sample_epub(src, [("ch1.xhtml", "Cap 1", "<p>Hello world.</p>")])
        _create_sample_epub(
            trans,
            [("ch1.xhtml", "Cap 1", "<p>Hello world.</p><p>Olá mundo.</p>")],
        )
        dlg.source_epub_var.set(str(src))
        dlg.translated_epub_var.set(str(trans))
        dlg._submit()
        gui_app.update()
        assert dlg.winfo_exists()
        assert dlg.result is None
        assert "texto inicial" in dlg.error_lbl.cget("text")
    finally:
        if dlg.winfo_exists():
            dlg.destroy()


def test_retranslate_dialog_async_chapter_population_and_submit(gui_app, tmp_path):
    src = tmp_path / "story.epub"
    trans = tmp_path / "story_bilingual.epub"
    chapters = [
        ("ch01.xhtml", "Chapter One", "<p>First paragraph.</p>"),
        (
            "ch02.xhtml",
            "Chapter Two",
            "<p>Second paragraph.</p><p>Third paragraph.</p>",
        ),
    ]
    _create_sample_epub(src, chapters)
    _create_sample_epub(trans, chapters)

    caller_threads = []
    real_inspect = gui_state.inspect_epub_chapters

    def _recording_inspect(path):
        caller_threads.append(threading.current_thread().name)
        return real_inspect(path)

    original_inspect = gui.inspect_epub_chapters
    gui.inspect_epub_chapters = _recording_inspect
    try:
        dlg = gui_dialogs.RetranslateDialog(
            gui_app,
            initial_source=str(src),
            initial_translated=str(trans),
        )
        try:
            loaded = _drain_until(
                gui_app,
                lambda: any(c.file_name == "ch02.xhtml" for c in dlg.chapters),
            )
            assert loaded, "Chapters should load asynchronously from EPUB spine"
            assert caller_threads
            assert all(t != threading.main_thread().name for t in caller_threads)

            values = list(dlg.chapter_combo.cget("values"))
            assert values[0] == dlg.AUTO_CHAPTER_LABEL
            assert any("ch01.xhtml" in v for v in values)
            assert any("ch02.xhtml" in v for v in values)
            # Defaults to Auto ("")
            assert dlg.selected_chapter_file() == ""

            # Select explicit chapter 2 and fill range
            ch2_label = next(v for v in values if "ch02.xhtml" in v)
            dlg.chapter_var.set(ch2_label)
            dlg.start_text.insert("1.0", "Second paragraph.")
            dlg.end_text.insert("1.0", "Third paragraph.")
            dlg._on_text_change()
            gui_app.update()

            preview_text = dlg.preview_lbl.cget("text")
            assert "ch02.xhtml" in preview_text
            assert "Intervalo:" in preview_text

            dlg._submit()
            gui_app.update()
            assert not dlg.winfo_exists()
            assert dlg.result == {
                "source_epub": str(src),
                "translated_epub": str(trans),
                "chapter_file": "ch02.xhtml",
                "start_str": "Second paragraph.",
                "end_str": "Third paragraph.",
            }
        finally:
            if dlg.winfo_exists():
                dlg.destroy()
    finally:
        gui.inspect_epub_chapters = original_inspect


def test_retranslate_button_layout_and_busy_guards(gui_app, monkeypatch):
    # Fits cleanly inside opts_frame at 700x580 under 1.0x and 1.5x DPI
    base_scaling = float(gui_app.tk.call("tk", "scaling"))
    try:
        for scale_factor in (1.0, 1.5):
            gui_app.tk.call("tk", "scaling", base_scaling * scale_factor)
            gui_app.geometry("700x580")
            gui_app.update()
            opts_right = (
                gui_app.opts_frame.winfo_rootx() + gui_app.opts_frame.winfo_width()
            )
            btn = gui_app.btn_retranslate_epub
            assert btn.winfo_width() > 0
            assert btn.winfo_rootx() + btn.winfo_width() <= opts_right + 2
    finally:
        if gui_app.winfo_exists():
            gui_app.tk.call("tk", "scaling", base_scaling)

    # Busy guard prevents launching dialog while another job is running
    infos = []
    monkeypatch.setattr(
        gui.messagebox, "showinfo", lambda title, msg, **kw: infos.append((title, msg))
    )
    for flag in ("queue_running", "sample_running", "plan_preview_running"):
        setattr(gui_app, flag, True)
        gui_app.open_retranslate_dialog()
        setattr(gui_app, flag, False)
    assert len(infos) == 3

    # Locking controls disables btn_retranslate_epub and unlocking re-enables it
    gui_app._set_controls_locked(True)
    assert str(gui_app.btn_retranslate_epub.cget("state")) == tk.DISABLED
    gui_app._set_controls_locked(False)
    assert str(gui_app.btn_retranslate_epub.cget("state")) == tk.NORMAL


def test_start_retranslate_runs_background_worker_and_reports_completion(
    gui_app, monkeypatch, tmp_path
):
    src = tmp_path / "src.epub"
    trans = tmp_path / "src_bilingual.epub"
    _create_sample_epub(src, [("ch1.xhtml", "Cap 1", "<p>Old text.</p>")])
    _create_sample_epub(
        trans, [("ch1.xhtml", "Cap 1", "<p>Old text.</p><p>Texto antigo.</p>")]
    )

    gui_app.engine_var.set("Google Tradutor (Grátis / Sem API Key)")
    gui_app.on_engine_change()
    gui_app.batch_api_var.set(True)
    gui_app.resume_var.set(True)

    captured_cmds = []
    info_popups = []
    monkeypatch.setattr(
        gui.messagebox,
        "showinfo",
        lambda title, msg, **kw: info_popups.append((title, msg)),
    )

    def _fake_run_process(cmd, index_or_path, env=None, line_hook=None):
        captured_cmds.append(list(cmd))
        gui_app.log("auto find fixname: ch1.xhtml\n")
        gui_app.log(f"Bilingual book saved: {trans}\n")
        return True, str(trans)

    monkeypatch.setattr(gui_app, "_run_process", _fake_run_process)

    gui_app.start_retranslate(
        source_epub=str(src),
        translated_epub=str(trans),
        chapter_file="",
        start_str="Old text.",
        end_str="",
    )

    done = _drain_until(gui_app, lambda: not gui_app.retranslate_running)
    assert done
    assert len(captured_cmds) == 1
    cmd = captured_cmds[0]
    assert "--retranslate" in cmd
    idx = cmd.index("--retranslate")
    assert cmd[idx + 1 : idx + 5] == [str(trans), "", "Old text.", ""]
    assert "--batch-api" not in cmd
    assert "--test" not in cmd
    assert "--resume" not in cmd

    log_content = gui_app.log_text.get("1.0", "end-1c")
    assert "[RETRADUÇÃO EPUB]" in log_content
    assert "auto find fixname: ch1.xhtml" in log_content
    assert len(info_popups) == 1
    assert "Retradução concluída" in info_popups[0][0]
    assert str(trans) in info_popups[0][1]
    assert str(gui_app.btn_retranslate_epub.cget("state")) == tk.NORMAL


def test_start_retranslate_reports_subprocess_error_cleanly(
    gui_app, monkeypatch, tmp_path
):
    src = tmp_path / "src.epub"
    trans = tmp_path / "src_bilingual.epub"
    _create_sample_epub(src, [("ch1.xhtml", "Cap 1", "<p>Hello.</p>")])
    _create_sample_epub(trans, [("ch1.xhtml", "Cap 1", "<p>Hello.</p>")])

    gui_app.engine_var.set("Google Tradutor (Grátis / Sem API Key)")
    gui_app.on_engine_change()

    error_popups = []
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda title, msg, **kw: error_popups.append((title, msg)),
    )

    def _failing_run_process(cmd, index_or_path, env=None, line_hook=None):
        gui_app.last_error_note = "Trecho não encontrado no EPUB."
        gui_app.log("Error: start_str not found\n")
        return False, None

    monkeypatch.setattr(gui_app, "_run_process", _failing_run_process)

    gui_app.start_retranslate(
        source_epub=str(src),
        translated_epub=str(trans),
        chapter_file="ch1.xhtml",
        start_str="Missing text",
        end_str="",
    )

    done = _drain_until(gui_app, lambda: not gui_app.retranslate_running)
    assert done
    assert len(error_popups) == 1
    assert "Erro na Retradução" in error_popups[0][0]
    assert "Trecho não encontrado" in error_popups[0][1]
    assert str(gui_app.btn_retranslate_epub.cget("state")) == tk.NORMAL


def test_engine_capabilities_retranslate_epub_flag():
    assert not gui.engine_capabilities("Antigravity CLI (Agent / bbm-plan)")[
        "retranslate_epub"
    ]
    for supported_engine in (
        "OpenAI (API Key)",
        "Codex CLI (ChatGPT Pro/Plus)",
        "Claude (Anthropic API Key)",
        "Gemini (API Key)",
        "Google Tradutor (Grátis / Sem API Key)",
    ):
        assert gui.engine_capabilities(supported_engine)["retranslate_epub"]


def test_retranslate_dialog_cancel_dirty_check_unit(monkeypatch):
    from types import SimpleNamespace

    prompts = []
    answer = [False]
    destroyed = []

    def _fake_askyesno(title, msg, **kw):
        prompts.append((title, msg, kw))
        return answer[0]

    monkeypatch.setattr(gui_dialogs.messagebox, "askyesno", _fake_askyesno)

    fields = {"source": "", "translated": "", "start": "", "end": ""}
    fake_dlg = SimpleNamespace(
        source_epub_var=SimpleNamespace(get=lambda: fields["source"]),
        translated_epub_var=SimpleNamespace(get=lambda: fields["translated"]),
        _get_start_text=lambda: fields["start"].strip(),
        _get_end_text=lambda: fields["end"].strip(),
        result="sentinel",
        destroy=lambda: destroyed.append(True),
    )
    fake_dlg._has_unsaved_changes = (
        lambda: gui_dialogs.RetranslateDialog._has_unsaved_changes(fake_dlg)
    )

    # All blank or whitespace-only -> closes immediately without prompting
    fields.update(source="   ", translated="\t", start=" \n ", end="")
    gui_dialogs.RetranslateDialog._on_cancel(fake_dlg)
    assert prompts == []
    assert len(destroyed) == 1
    assert fake_dlg.result is None

    # Each individual field non-empty triggers confirmation
    for field_name, sample_val in (
        ("source", "/tmp/book.epub"),
        ("translated", "/tmp/book_bilingual.epub"),
        ("start", "Opening paragraph snippet"),
        ("end", "Closing paragraph snippet"),
    ):
        fields.update(source="", translated="", start="", end="")
        fields[field_name] = sample_val
        fake_dlg.result = "sentinel"
        prompts.clear()
        destroyed.clear()
        answer[0] = False

        # Declined -> stays open
        gui_dialogs.RetranslateDialog._on_cancel(fake_dlg)
        assert len(prompts) == 1
        assert prompts[0][0] == "Descartar alterações?"
        assert prompts[0][2].get("default") == gui_dialogs.messagebox.NO
        assert prompts[0][2].get("parent") is fake_dlg
        assert destroyed == []
        assert fake_dlg.result == "sentinel"

        # Confirmed -> clears result and destroys
        answer[0] = True
        gui_dialogs.RetranslateDialog._on_cancel(fake_dlg)
        assert len(prompts) == 2
        assert len(destroyed) == 1
        assert fake_dlg.result is None


def test_retranslate_dialog_cancel_confirmation_tk(gui_app, monkeypatch):
    prompts = []
    answer = [False]

    def _fake_askyesno(title, msg, **kw):
        prompts.append((title, msg, kw))
        return answer[0]

    monkeypatch.setattr(gui_dialogs.messagebox, "askyesno", _fake_askyesno)

    # 1. Empty dialog closes immediately on Cancel without prompting
    dlg_empty = gui_dialogs.RetranslateDialog(gui_app)
    try:
        dlg_empty.update()
        dlg_empty.btn_cancel.invoke()
        gui_app.update()
        assert not dlg_empty.winfo_exists()
        assert dlg_empty.result is None
        assert prompts == []
    finally:
        if dlg_empty.winfo_exists():
            dlg_empty.destroy()

    # 2. Dirty dialog prompts on Cancel, Escape, and WM_DELETE_WINDOW
    dlg_dirty = gui_dialogs.RetranslateDialog(gui_app)
    try:
        dlg_dirty.update()
        dlg_dirty.source_epub_var.set("/tmp/source.epub")
        dlg_dirty.start_text.insert("1.0", "First line to retranslate")
        dlg_dirty.update()

        # Cancel declined -> stays open with entered data preserved
        dlg_dirty.btn_cancel.invoke()
        gui_app.update()
        assert dlg_dirty.winfo_exists()
        assert len(prompts) == 1
        assert prompts[-1][0] == "Descartar alterações?"
        assert prompts[-1][2].get("default") == gui_dialogs.messagebox.NO
        assert prompts[-1][2].get("parent") is dlg_dirty
        assert dlg_dirty.source_epub_var.get() == "/tmp/source.epub"
        assert dlg_dirty._get_start_text() == "First line to retranslate"

        # Escape declined -> stays open
        dlg_dirty.source_entry.focus_force()
        dlg_dirty.update()
        dlg_dirty.source_entry.event_generate("<Escape>")
        gui_app.update()
        assert dlg_dirty.winfo_exists()
        assert len(prompts) == 2

        # WM_DELETE_WINDOW declined -> stays open
        wm_cmd = dlg_dirty.protocol("WM_DELETE_WINDOW")
        dlg_dirty.tk.call(wm_cmd)
        gui_app.update()
        assert dlg_dirty.winfo_exists()
        assert len(prompts) == 3

        # Confirming discard closes the dialog
        answer[0] = True
        dlg_dirty.tk.call(wm_cmd)
        gui_app.update()
        assert not dlg_dirty.winfo_exists()
        assert dlg_dirty.result is None
        assert len(prompts) == 4
    finally:
        if dlg_dirty.winfo_exists():
            dlg_dirty.destroy()


def test_retranslate_button_capability_gating_and_antigravity_fallback(
    gui_app, monkeypatch, tmp_path
):
    # Selecting Antigravity disables btn_retranslate_epub and updates compat notice
    gui_app.engine_var.set("Antigravity CLI (Agent / bbm-plan)")
    gui_app.on_engine_change()
    gui_app.update()
    assert str(gui_app.btn_retranslate_epub.cget("state")) == tk.DISABLED
    compat_text = gui_app.quality_compat_lbl.cget("text")
    assert "retradução de EPUB" in compat_text
    assert "Antigravity" in gui_app._retranslate_tooltip.text

    # Locking and unlocking controls keeps btn_retranslate_epub disabled on Antigravity
    gui_app._set_controls_locked(True)
    assert str(gui_app.btn_retranslate_epub.cget("state")) == tk.DISABLED
    gui_app._set_controls_locked(False)
    assert str(gui_app.btn_retranslate_epub.cget("state")) == tk.DISABLED

    # Defensive fallback in start_retranslate still rejects programmatic Antigravity calls
    src = tmp_path / "src.epub"
    trans = tmp_path / "src_bilingual.epub"
    _create_sample_epub(src, [("ch1.xhtml", "Cap 1", "<p>Hello.</p>")])
    _create_sample_epub(trans, [("ch1.xhtml", "Cap 1", "<p>Hello.</p>")])
    errors = []
    launched = []
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda title, msg, **kw: errors.append((title, msg)),
    )
    monkeypatch.setattr(
        gui_app,
        "_run_process",
        lambda *a, **kw: launched.append(a) or (True, str(trans)),
    )
    gui_app.start_retranslate(
        source_epub=str(src),
        translated_epub=str(trans),
        start_str="Hello.",
    )
    assert len(errors) == 1
    assert "Antigravity" in errors[0][1]
    assert launched == []

    # Switching to a supported engine immediately re-enables btn_retranslate_epub
    gui_app.engine_var.set("OpenAI (API Key)")
    gui_app.on_engine_change()
    gui_app.update()
    assert str(gui_app.btn_retranslate_epub.cget("state")) == tk.NORMAL


def test_retranslate_dialog_prefilled_cancel_without_edits_unit(monkeypatch):
    from types import SimpleNamespace

    prompts = []
    destroyed = []
    answer = [False]

    def _fake_askyesno(title, msg, **kw):
        prompts.append((title, msg, kw))
        return answer[0]

    monkeypatch.setattr(gui_dialogs.messagebox, "askyesno", _fake_askyesno)

    fields = {
        "source": "/tmp/orig.epub",
        "translated": "/tmp/orig_bilingual.epub",
        "start": "",
        "end": "",
    }
    fake_dlg = SimpleNamespace(
        _initial_source="/tmp/orig.epub",
        _initial_translated="/tmp/orig_bilingual.epub",
        source_epub_var=SimpleNamespace(get=lambda: fields["source"]),
        translated_epub_var=SimpleNamespace(get=lambda: fields["translated"]),
        _get_start_text=lambda: fields["start"].strip(),
        _get_end_text=lambda: fields["end"].strip(),
        result="sentinel",
        destroy=lambda: destroyed.append(True),
    )
    fake_dlg._has_unsaved_changes = (
        lambda: gui_dialogs.RetranslateDialog._has_unsaved_changes(fake_dlg)
    )

    # Unchanged pre-populated paths (even with extra whitespace) -> no prompt
    fields["source"] = "  /tmp/orig.epub  "
    assert not fake_dlg._has_unsaved_changes()
    gui_dialogs.RetranslateDialog._on_cancel(fake_dlg)
    assert prompts == []
    assert len(destroyed) == 1
    assert fake_dlg.result is None

    # Modifying a pre-populated path triggers prompt
    fields["source"] = "/tmp/other.epub"
    destroyed.clear()
    fake_dlg.result = "sentinel"
    assert fake_dlg._has_unsaved_changes()
    gui_dialogs.RetranslateDialog._on_cancel(fake_dlg)
    assert len(prompts) == 1
    assert destroyed == []

    # Restoring back to initial baseline clears dirty state
    fields["source"] = "/tmp/orig.epub"
    assert not fake_dlg._has_unsaved_changes()

    # Clearing a pre-populated path counts as a change
    fields["translated"] = ""
    assert fake_dlg._has_unsaved_changes()


def test_retranslate_dialog_prefilled_cancel_without_edits_tk(
    gui_app, monkeypatch, tmp_path
):
    prompts = []
    answer = [False]

    def _fake_askyesno(title, msg, **kw):
        prompts.append((title, msg, kw))
        return answer[0]

    monkeypatch.setattr(gui_dialogs.messagebox, "askyesno", _fake_askyesno)

    src = tmp_path / "source.epub"
    trans = tmp_path / "source_bilingual.epub"
    _create_sample_epub(src, [("ch1.xhtml", "Cap 1", "<p>Hello.</p>")])
    _create_sample_epub(trans, [("ch1.xhtml", "Cap 1", "<p>Hello.</p>")])

    # 1. Pre-populated dialog closed without edits -> no prompt
    dlg = gui_dialogs.RetranslateDialog(
        gui_app,
        initial_source=str(src),
        initial_translated=str(trans),
    )
    try:
        dlg.update()
        assert not dlg._has_unsaved_changes()
        dlg.btn_cancel.invoke()
        gui_app.update()
        assert not dlg.winfo_exists()
        assert dlg.result is None
        assert prompts == []
    finally:
        if dlg.winfo_exists():
            dlg.destroy()

    # 2. Pre-populated dialog with edited path or snippet -> prompts before closing
    dlg_edited = gui_dialogs.RetranslateDialog(
        gui_app,
        initial_source=str(src),
        initial_translated=str(trans),
    )
    try:
        dlg_edited.update()
        dlg_edited.start_text.insert("1.0", "Hello.")
        dlg_edited.update()
        assert dlg_edited._has_unsaved_changes()
        dlg_edited.btn_cancel.invoke()
        gui_app.update()
        assert len(prompts) == 1
        assert dlg_edited.winfo_exists()

        answer[0] = True
        dlg_edited.btn_cancel.invoke()
        gui_app.update()
        assert len(prompts) == 2
        assert not dlg_edited.winfo_exists()
    finally:
        if dlg_edited.winfo_exists():
            dlg_edited.destroy()
