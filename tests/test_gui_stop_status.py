"""Fila da GUI: parada do provedor / trecho incompleto nao e sucesso.

Complementa test_gui_queue.py (mesmo modulo, sem instanciar Tk).
"""

import sys
from pathlib import Path
from queue import Queue
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent))

from test_gui_queue import gui  # noqa: E402


def _queue_app(tmp_path, status_after_run, run_result=(False, None)):
    book = tmp_path / "livro.epub"
    book.write_text("orig", encoding="utf-8")
    checkpoint = tmp_path / ".livro.temp.bin"
    checkpoint.write_bytes(b"checkpoint")
    app = SimpleNamespace(
        book_queue=[
            {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        completed_books=[],
        stop_requested=False,
        pause_requested=False,
        paused=False,
        queue_running=True,
        engine_var=SimpleNamespace(get=lambda: "OpenAI (API Key)"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: "sk-x"),
        cleanup_var=SimpleNamespace(get=lambda: True),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        btn_run=SimpleNamespace(configure=lambda **kw: None),
        btn_pause=SimpleNamespace(configure=lambda **kw: None),
        btn_stop=SimpleNamespace(configure=lambda **kw: None),
        progress_lbl=SimpleNamespace(configure=lambda **kw: None),
        _refresh_queue_view=lambda: None,
        _refresh_completed_view=lambda: None,
        _update_run_button_label=lambda: None,
        _append_log_text=lambda _text: None,
        winfo_exists=lambda: False,
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )

    def run_book(*args):
        app.last_stop_status = status_after_run
        return run_result

    app._run_cli_book = run_book
    return app, book, checkpoint


def _drain(app, monkeypatch):
    with monkeypatch.context() as mp:
        mp.setattr(gui, "save_queue_state", lambda *a, **k: None)
        mp.setattr(gui, "save_completed_state", lambda *a, **k: None)
        gui.TranslatorApp._drain_log_queue(app)


def test_stop_status_lines_match_the_engine_contract():
    from book_maker import run_status

    for kind, label in run_status.STATUS_LABELS.items():
        assert gui.parse_stop_status(run_status.status_line(kind)) == kind
        assert gui.STOP_NOTES[kind] == label
    assert gui.parse_stop_status("Bilingual book saved: x") is None
    assert gui.parse_stop_status("") is None


def test_provider_stop_shows_paused_not_success_and_keeps_every_file(
    tmp_path, monkeypatch
):
    app, book, checkpoint = _queue_app(tmp_path, "paused")

    gui.TranslatorApp._run_queue(app)
    events = list(app.log_queue.queue)
    _drain(app, monkeypatch)

    item = app.book_queue[0]
    assert item["status"] == gui.STATUS_PAUSADO
    assert gui.queue_item_label(item) == "Pausado: reconecte ou ajuste o provedor"
    assert book.exists() and checkpoint.exists()  # cleanup never ran
    assert "book_completed" not in [event[0] for event in events]
    assert ("queue_done", True, {"completed": 0, "failed": 0, "canceled": 0}) in events


def test_incomplete_block_shows_the_incomplete_label_not_success(tmp_path, monkeypatch):
    app, book, checkpoint = _queue_app(tmp_path, "incomplete")

    gui.TranslatorApp._run_queue(app)
    _drain(app, monkeypatch)

    item = app.book_queue[0]
    assert item["status"] == gui.STATUS_PAUSADO
    assert gui.queue_item_label(item) == "Trecho incompleto"
    assert book.exists() and checkpoint.exists()


def test_paused_note_survives_save_and_load_and_is_cleared_on_retry(
    tmp_path, monkeypatch
):
    book = tmp_path / "livro.epub"
    book.write_text("orig", encoding="utf-8")
    state = tmp_path / "queue.json"
    gui.save_queue_state(
        [
            {
                "path": str(book),
                "status": gui.STATUS_PAUSADO,
                "percent": 40,
                "note": gui.STOP_NOTES["paused"],
            }
        ],
        str(state),
    )
    loaded = gui.load_saved_queue(str(state))
    assert loaded[0]["note"] == "Pausado: reconecte ou ajuste o provedor"
    assert loaded[0]["status"] == gui.STATUS_PAUSADO

    # retry: the next run drops the note and, once it finishes, completes
    app, _, _ = _queue_app(tmp_path, None, run_result=(True, None))
    app.book_queue = loaded
    app.cleanup_var = SimpleNamespace(get=lambda: False)
    gui.TranslatorApp._run_queue(app)
    status_events = [
        ev
        for ev in list(app.log_queue.queue)
        if ev[0] == "status" and ev[2] == gui.STATUS_TRADUZINDO
    ]
    assert status_events and status_events[0][4] is None
    _drain(app, monkeypatch)
    assert app.book_queue == []
    assert len(app.completed_books) == 1


def test_run_queue_reports_completed_failed_and_canceled_counts(tmp_path):
    b1 = tmp_path / "ok.epub"
    b2 = tmp_path / "fail.epub"
    b3 = tmp_path / "cancel.epub"
    for b in (b1, b2, b3):
        b.write_text("orig", encoding="utf-8")

    app = SimpleNamespace(
        book_queue=[
            {"path": str(b1), "status": gui.STATUS_PENDENTE, "percent": None},
            {"path": str(b2), "status": gui.STATUS_PENDENTE, "percent": None},
            {"path": str(b3), "status": gui.STATUS_PENDENTE, "percent": None},
        ],
        stop_requested=False,
        pause_requested=False,
        engine_var=SimpleNamespace(get=lambda: "OpenAI (API Key)"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: "sk-x"),
        cleanup_var=SimpleNamespace(get=lambda: False),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )

    def fake_run(book_path, *args):
        if book_path == str(b1):
            return True, None
        if book_path == str(b2):
            return False, None
        app.stop_requested = True
        return False, None

    app._run_cli_book = fake_run

    gui.TranslatorApp._run_queue(app)

    events = list(app.log_queue.queue)
    assert ("queue_done", False, {"completed": 1, "failed": 1, "canceled": 1}) in events


def test_queue_item_label_and_refresh_view_display_error_and_canceled_notes():
    inserted = []
    styled = []

    class FakeListbox:
        def delete(self, *_args):
            inserted.clear()

        def insert(self, _end, text):
            inserted.append(text)

        def size(self):
            return len(inserted)

        def itemconfig(self, idx, **kw):
            styled.append((idx, kw))

    summary_cfg = {}
    app = SimpleNamespace(
        book_queue=[
            {
                "path": "C:/livros/pausado.epub",
                "status": gui.STATUS_PAUSADO,
                "percent": 40,
                "note": gui.STOP_NOTES["paused"],
            },
            {
                "path": "C:/livros/fisica.pdf",
                "status": gui.STATUS_ERRO,
                "percent": 0,
                "note": "Nenhum EPUB gerado após conversão",
            },
            {
                "path": "C:/livros/ensaios.epub",
                "status": gui.STATUS_CANCELADO,
                "percent": 20,
                "note": "Cancelado pelo usuário",
            },
        ],
        queue_listbox=FakeListbox(),
        queue_summary_lbl=SimpleNamespace(
            configure=lambda **kw: summary_cfg.update(kw)
        ),
        notebook=SimpleNamespace(tab=lambda *_a, **_k: None),
        tab_queue=object(),
    )

    assert (
        gui.queue_item_label(app.book_queue[1]) == "Nenhum EPUB gerado após conversão"
    )
    assert gui.queue_item_label(app.book_queue[2]) == "Cancelado pelo usuário"

    gui.TranslatorApp._refresh_queue_view(app)

    assert "40% — Pausado: reconecte ou ajuste o provedor" in inserted[0]
    assert (
        inserted[1]
        == f"{gui.STATUS_ICON[gui.STATUS_ERRO]}  fisica.pdf — Nenhum EPUB gerado após conversão"
    )
    assert (
        inserted[2]
        == f"{gui.STATUS_ICON[gui.STATUS_CANCELADO]}  ensaios.epub — Cancelado pelo usuário"
    )
    assert (1, {"fg": "#ba1a1a"}) in styled
    assert (2, {"fg": "#5f5e5e"}) in styled
