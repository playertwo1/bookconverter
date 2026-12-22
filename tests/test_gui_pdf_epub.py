"""GUI: PDF -> EPUB na fila (parametros por item, comandos, pre-checagens).

Sem Tk, sem docling, sem Pandoc e sem provedor: so a logica pura e a fila,
como em test_gui_queue.py.
"""

import json
import sys
from pathlib import Path
from queue import Queue
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from pdf_synth import DIGITAL, make_pdf  # noqa: E402
from test_gui_queue import gui  # noqa: E402

from book_maker import pdf_epub_job as job  # noqa: E402

CONVERT = job.PdfEpubSettings(mode=job.MODE_CONVERT)
CODEX = "Codex CLI (ChatGPT Plus)"


@pytest.fixture
def pdfs(tmp_path):
    folder = tmp_path / "Meus Livros é Ç"
    folder.mkdir()
    a = make_pdf(folder / "Livro A.pdf", (DIGITAL, DIGITAL, DIGITAL))
    b = make_pdf(folder / "Física Básica.pdf", (DIGITAL,))
    return a, b


# ----------------------------------------------------- fila e persistencia
def test_each_pdf_keeps_its_own_parameters_after_reopening_the_queue(tmp_path, pdfs):
    a, b = pdfs
    first = job.PdfEpubSettings(
        mode=job.MODE_CONVERT, pages="1-2", ocr=True, ocr_lang="por,en"
    )
    second = job.PdfEpubSettings(mode=job.MODE_TRANSLATE, parser=job.PARSER_DOCLING)
    state = tmp_path / "queue.json"
    gui.save_queue_state(
        [
            {
                "path": str(a),
                "status": gui.STATUS_PENDENTE,
                "percent": None,
                "pdf_epub": first.to_dict(),
            },
            {
                "path": str(b),
                "status": gui.STATUS_PENDENTE,
                "percent": None,
                "pdf_epub": second.to_dict(),
            },
        ],
        str(state),
    )
    loaded = gui.load_saved_queue(str(state))
    assert gui.pdf_epub_item_settings(loaded[0]) == first
    assert gui.pdf_epub_item_settings(loaded[1]) == second
    assert loaded[0]["pdf_epub"]["ocr_lang"] == "por,en"


def test_old_jobs_without_parameters_still_load_and_keep_the_old_route(tmp_path, pdfs):
    a, _ = pdfs
    state = tmp_path / "queue.json"
    state.write_text(
        json.dumps([{"path": str(a), "status": "pausado", "percent": 40}]),
        encoding="utf-8",
    )
    loaded = gui.load_saved_queue(str(state))
    assert loaded == [{"path": str(a), "status": "pausado", "percent": 40}]
    assert gui.pdf_epub_item_settings(loaded[0]) is None
    # the old route's command is exactly what it was: no --to-epub
    cmd = gui.build_translate_command("py", str(a), CODEX, "pt-br")
    assert "--to-epub" not in cmd and "--pdf-parser" not in cmd


def test_hand_edited_garbage_is_dropped_not_trusted(tmp_path, pdfs):
    a, _ = pdfs
    state = tmp_path / "queue.json"
    state.write_text(
        json.dumps(
            [
                {
                    "path": str(a),
                    "status": "pendente",
                    "pdf_epub": {
                        "mode": "rm -rf",
                        "parser": "evil",
                        "pages": "1; calc",
                        "ocr_lang": "x y;z",
                    },
                }
            ]
        ),
        encoding="utf-8",
    )
    settings = gui.pdf_epub_item_settings(gui.load_saved_queue(str(state))[0])
    assert settings == job.PdfEpubSettings()  # the safe defaults


def test_no_secret_or_run_marker_reaches_the_queue_file(tmp_path, pdfs):
    a, _ = pdfs
    item = {
        "path": str(a),
        "status": gui.STATUS_PENDENTE,
        "percent": None,
        "pdf_epub": dict(
            CONVERT.to_dict(), api_key="sk-secret", datalab_key="dl-secret"
        ),
        "_datalab_confirmed": True,
        "_new_bundle": True,
        "key": "sk-secret",
    }
    state = tmp_path / "queue.json"
    gui.save_queue_state([item], str(state))
    text = state.read_text(encoding="utf-8")
    assert "sk-secret" not in text and "dl-secret" not in text
    assert "_new_bundle" not in text and "_datalab_confirmed" not in text


def test_a_pdf_in_the_queue_is_not_a_pdf_job_until_the_sheet_is_saved(pdfs):
    a, _ = pdfs
    assert gui.pdf_epub_item_settings({"path": str(a)}) is None
    assert (
        gui.pdf_epub_item_settings(
            {"path": "livro.epub", "pdf_epub": CONVERT.to_dict()}
        )
        is None
    )


# ------------------------------------------------------------------ argv
def test_convert_command_is_an_argv_list_with_spaces_and_accents(pdfs):
    a, b = pdfs
    settings = job.PdfEpubSettings(
        mode=job.MODE_CONVERT, pages="2-3", ocr=True, ocr_lang="por"
    )
    cmd = job.build_pdf_epub_command("C:/Py Thon/python.exe", b, settings)
    assert isinstance(cmd, list) and all(isinstance(t, str) for t in cmd)
    assert cmd[cmd.index("--book_name") + 1] == str(b)  # one element, no quoting
    assert "Física Básica.pdf" in cmd[cmd.index("--book_name") + 1]
    assert cmd[:3] == ["C:/Py Thon/python.exe", "-m", "book_maker.pipeline.pdf_convert"]
    assert ["--mode", "convert", "--pdf-parser", "docling"] == cmd[5:9]
    assert "--pdf-ocr" in cmd and cmd[cmd.index("--ocr-lang") + 1] == "por"
    assert "--api_format" not in cmd and "--key" not in cmd  # no AI, no key
    assert "--confirm-datalab" not in cmd


def test_ocr_is_off_by_default_and_lang_needs_ocr():
    cmd = job.build_pdf_epub_command("py", "a.pdf", job.PdfEpubSettings(ocr_lang="en"))
    assert "--pdf-ocr" not in cmd and "--ocr-lang" not in cmd


def test_datalab_flag_only_with_a_confirmation():
    s = job.PdfEpubSettings(parser=job.PARSER_DATALAB)
    assert "--confirm-datalab" not in job.build_pdf_epub_command("py", "a.pdf", s)
    assert "--confirm-datalab" in job.build_pdf_epub_command(
        "py", "a.pdf", s, datalab_confirmed=True
    )


def test_translate_command_reuses_the_to_epub_route(pdfs):
    a, _ = pdfs
    s = job.PdfEpubSettings(
        mode=job.MODE_TRANSLATE, pages="1-5", ocr=True, ocr_lang="en"
    )
    cmd = gui.build_pdf_epub_translate_command(
        "py", str(a), "OpenAI (API Key)", "pt-br", s, api_key="sk-x", model="gpt-6-luna"
    )
    assert cmd[cmd.index("--book_name") + 1] == str(a)
    assert "--to-epub" in cmd and cmd[cmd.index("--pdf-parser") + 1] == "docling"
    assert "--single_translate" not in cmd and "--resume" not in cmd
    assert cmd[cmd.index("--pages") + 1] == "1-5" and "--pdf-ocr" in cmd
    assert "--source_lang" not in cmd
    assert "python_exe" not in cmd


def test_pdf_route_args_forwards_source_language_when_set():
    s = job.PdfEpubSettings(mode=job.MODE_TRANSLATE, source_language=" en ")
    args = job.pdf_route_args(s)
    assert args[args.index("--source_lang") + 1] == "en"


def test_pdf_route_args_omits_source_language_when_blank():
    for blank in ("", "   "):
        s = job.PdfEpubSettings(mode=job.MODE_TRANSLATE, source_language=blank)
        assert "--source_lang" not in job.pdf_route_args(s)


def test_translate_command_forwards_source_language_when_set(pdfs):
    a, _ = pdfs
    s = job.PdfEpubSettings(mode=job.MODE_TRANSLATE, source_language="en")
    cmd = gui.build_pdf_epub_translate_command(
        "py", str(a), "OpenAI (API Key)", "pt-br", s, api_key="sk-x", model="gpt-6-luna"
    )
    assert cmd[cmd.index("--source_lang") + 1] == "en"


def test_translate_command_omits_source_language_when_blank(pdfs):
    a, _ = pdfs
    s = job.PdfEpubSettings(mode=job.MODE_TRANSLATE, source_language="   ")
    cmd = gui.build_pdf_epub_translate_command(
        "py", str(a), "OpenAI (API Key)", "pt-br", s, api_key="sk-x", model="gpt-6-luna"
    )
    assert "--source_lang" not in cmd


def test_command_log_never_shows_a_key():
    cmd = [
        "py",
        "make_book.py",
        "--key",
        "sk-secret",
        "--img-key=img-secret",
        "--language",
        "pt-br",
    ]
    shown = " ".join(job.redact_command(cmd))
    assert "sk-secret" not in shown and "img-secret" not in shown
    assert "--language pt-br" in shown


def test_docling_runs_cannot_see_a_datalab_key():
    env = {"DATALAB_API_KEY": "dl", "PATH": "p"}
    assert "DATALAB_API_KEY" not in job.child_environment(env, CONVERT)
    kept = job.child_environment(env, job.PdfEpubSettings(parser=job.PARSER_DATALAB))
    assert kept["DATALAB_API_KEY"] == "dl"
    assert job.child_environment(env, CONVERT)["PYTHONUTF8"] == "1"


# --------------------------------------------------------------- validacao
def test_datalab_is_blocked_without_key_and_without_consent():
    s = job.PdfEpubSettings(parser=job.PARSER_DATALAB)
    problems = job.validate_settings(s, environ={})
    assert any("DATALAB_API_KEY" in p for p in problems)
    assert any("Confirme" in p for p in problems)
    assert (
        job.validate_settings(
            s, environ={"DATALAB_API_KEY": "k"}, datalab_confirmed=True
        )
        == []
    )
    text = job.datalab_confirmation_text("C:/Livros/Física.pdf", s, page_count=10)
    assert "Datalab" in text and "cobra por pagina" in text and "Física.pdf" in text


def test_sample_rules():
    assert (
        job.validate_settings(job.PdfEpubSettings(mode=job.MODE_SAMPLE, pages="1-2"))
        == []
    )
    assert job.validate_settings(job.PdfEpubSettings(mode=job.MODE_SAMPLE, pages="1-3"))
    assert job.validate_settings(
        job.PdfEpubSettings(mode=job.MODE_SAMPLE, pages="5"), page_count=3
    )
    assert job.validate_settings(
        job.PdfEpubSettings(mode=job.MODE_SAMPLE, parser=job.PARSER_DATALAB)
    )
    assert job.validate_settings(job.PdfEpubSettings(pages="0-2"))


def test_sample_default_pages_follow_the_page_count(pdfs):
    a, b = pdfs
    assert job.default_sample_pages(job.pdf_page_count(a)) == "1-2"
    assert job.default_sample_pages(job.pdf_page_count(b)) == "1"
    assert job.pdf_page_count(a) == 3


def test_translate_confirmation_names_language_provider_model_and_the_cost_warning():
    text = job.translate_confirmation_text("pt-br", CODEX, "gpt-6-luna")
    for needle in ("pt-br", CODEX, "gpt-6-luna", "ENVIADOS", "custo"):
        assert needle in text


# ------------------------------------------------------------ pre-checagens
def _spec(present):
    return lambda name: object() if name in present else None


def test_preflight_names_what_is_missing_and_installs_nothing():
    ran = []
    report = job.preflight_pdf_route(
        find_spec=_spec(set()),
        which=lambda n: None,
        environ={},
        home="C:/nobody",
        pandoc_runner=lambda *a, **k: ran.append(a),
    )
    names = [m.name for m in report.missing]
    assert names == ["Extra PDF (docling)", "Pandoc"]
    assert ran == []  # nothing was executed to install or download
    assert "Falta o seguinte (nada foi instalado" in report.text()
    assert "nao e traducao local" in report.notes[0]


def test_preflight_models_and_old_pandoc(tmp_path):
    hub = tmp_path / "hub"
    hub.mkdir()
    runner = lambda argv, **k: SimpleNamespace(stdout="pandoc 3.1.9\n")  # noqa: E731
    report = job.preflight_pdf_route(
        find_spec=_spec({"docling", "pypdfium2"}),
        which=lambda n: "pandoc",
        environ={"HF_HUB_CACHE": str(hub)},
        pandoc_runner=runner,
    )
    assert [m.name for m in report.missing] == ["Modelos do Docling", "Pandoc"]
    assert "3.1.9" in report.missing[1].how
    (hub / "models--docling-project--docling-layout-heron").mkdir()
    ok = job.preflight_pdf_route(
        find_spec=_spec({"docling", "pypdfium2"}),
        which=lambda n: "pandoc",
        environ={"HF_HUB_CACHE": str(hub)},
        pandoc_runner=lambda argv, **k: SimpleNamespace(stdout="pandoc 3.2.1\n"),
    )
    assert ok.ok


def test_gui_preflight_reads_the_child_report_and_reports_a_failed_check():
    payload = job.PreflightReport(
        missing=[job.Missing("Pandoc", "instale", "30 MB")]
    ).to_dict()
    seen = {}

    def runner(argv, **kw):
        seen["argv"] = argv
        return SimpleNamespace(stdout="noise\n" + json.dumps(payload) + "\n")

    report = gui.run_pdf_preflight("py", "docling", runner=runner)
    assert (
        seen["argv"][1:3] == ["-m", "book_maker.pipeline.pdf_convert"]
        and "--check" in seen["argv"]
    )
    assert report.missing[0].line() == "- Pandoc: instale (tamanho aproximado: 30 MB)"

    def boom(*a, **k):
        raise OSError("sem python")

    assert not gui.run_pdf_preflight("py", "docling", runner=boom).ok


def test_scan_pages_message_offers_ocr():
    assert "Ativar OCR" in job.pages_without_text_message([2, 5], False)
    assert "lidas por OCR" in job.pages_without_text_message([2], True)
    assert job.pages_without_text_message([], False) == ""


def test_sample_summary_counts_structure():
    text = (
        "# Titulo\n\ntexto\n\n## Parte\n\n![fig](assets/a.png)\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n"
        "$$ E = mc^2 $$\n\n```\n# nao e titulo\n```\n"
    )
    s = job.summarize_markdown(text)
    assert (s["headings"], s["images"], s["tables"], s["formulas"]) == (2, 1, 1, 1)


# ------------------------------------------------------------------ entrega
def test_delivery_copy_is_safe_and_asks_before_replacing(tmp_path):
    book = tmp_path / "Livro_converted.epub"
    book.write_bytes(b"BOOK")
    folder = tmp_path / "Entrega é"
    dest = job.deliver_copy(str(book), str(folder))
    assert Path(dest).read_bytes() == b"BOOK" and book.read_bytes() == b"BOOK"
    book.write_bytes(b"NEW")
    with pytest.raises(FileExistsError):
        job.deliver_copy(str(book), str(folder))
    assert Path(dest).read_bytes() == b"BOOK"  # nothing replaced without a yes
    job.deliver_copy(str(book), str(folder), overwrite=True)
    assert Path(dest).read_bytes() == b"NEW"
    assert not list(folder.glob("*.part"))


# -------------------------------------------------------- execucao da fila
def _app(tmp_path, pdf, settings, run_result, stop=False):
    app = SimpleNamespace(
        book_queue=[
            {
                "path": str(pdf),
                "status": gui.STATUS_PENDENTE,
                "percent": None,
                "pdf_epub": settings.to_dict(),
            }
        ],
        completed_books=[],
        stop_requested=stop,
        pause_requested=False,
        paused=False,
        queue_running=True,
        engine_var=SimpleNamespace(get=lambda: CODEX),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: ""),
        cleanup_var=SimpleNamespace(get=lambda: True),
        gdrive_var=SimpleNamespace(get=lambda: True),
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
    app._deliver_if_asked = lambda book: None
    app._run_pdf_epub_book = lambda *a: run_result
    return app


def _drain(app, monkeypatch):
    with monkeypatch.context() as mp:
        mp.setattr(gui, "save_queue_state", lambda *a, **k: None)
        mp.setattr(gui, "save_completed_state", lambda *a, **k: None)
        gui.TranslatorApp._drain_log_queue(app)


def test_convert_completes_without_deleting_the_pdf_or_uploading(
    tmp_path, pdfs, monkeypatch
):
    a, _ = pdfs
    book = a.with_name("Livro A_converted.epub")
    book.write_bytes(b"EPUB")
    uploads = []
    monkeypatch.setattr(gui, "upload_to_gdrive", lambda *x, **k: uploads.append(x))
    app = _app(tmp_path, a, CONVERT, (True, str(book)))
    gui.TranslatorApp._run_queue(app)
    events = list(app.log_queue.queue)
    assert ("book_completed", str(a), str(book)) in events
    assert (
        a.exists() and book.exists()
    )  # the cleanup that deletes the original never ran
    assert uploads == []  # no automatic upload


def test_cancel_marks_nothing_as_a_finished_book(tmp_path, pdfs, monkeypatch):
    a, _ = pdfs
    app = _app(tmp_path, a, CONVERT, (False, None))

    def cancelled(*args):
        app.stop_requested = True
        return (False, None)

    app._run_pdf_epub_book = cancelled
    gui.TranslatorApp._run_queue(app)
    events = list(app.log_queue.queue)
    _drain(app, monkeypatch)
    assert app.book_queue[0]["status"] == gui.STATUS_CANCELADO
    assert "book_completed" not in [e[0] for e in events]


def test_a_success_without_any_epub_is_an_error_not_a_book(tmp_path, pdfs, monkeypatch):
    a, _ = pdfs
    app = _app(tmp_path, a, CONVERT, (True, str(a.with_name("nao existe.epub"))))
    gui.TranslatorApp._run_queue(app)
    events = list(app.log_queue.queue)
    _drain(app, monkeypatch)
    assert app.book_queue[0]["status"] == gui.STATUS_ERRO
    assert "book_completed" not in [e[0] for e in events]


def test_edited_source_pauses_the_item_with_its_own_label(tmp_path, pdfs, monkeypatch):
    a, _ = pdfs
    app = _app(tmp_path, a, CONVERT, (False, None))

    def edited(*args):
        app.last_stop_status = "edited"
        return (False, None)

    app._run_pdf_epub_book = edited
    gui.TranslatorApp._run_queue(app)
    events = list(app.log_queue.queue)
    _drain(app, monkeypatch)
    item = app.book_queue[0]
    assert item["status"] == gui.STATUS_PAUSADO and "source.md editado" in item["note"]
    assert "book_completed" not in [e[0] for e in events]
    assert gui.parse_stop_status("BBM_STATUS: edited") is None  # not an engine word


def _runner_app(item, calls):
    app = SimpleNamespace(
        model_var=SimpleNamespace(get=lambda: ""),
        effort_var=SimpleNamespace(get=lambda: ""),
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))

    def run_process(cmd, key, env=None, line_hook=None):
        calls.append((cmd, env))
        return True, "x"

    app._run_process = run_process
    app.last_stop_status = None
    return app


def test_convert_process_gets_no_key_no_shell_and_no_datalab_variable(
    pdfs, monkeypatch
):
    a, _ = pdfs
    monkeypatch.setenv("DATALAB_API_KEY", "dl-secret")
    calls = []
    app = _runner_app({"path": str(a)}, calls)
    ok, _ = gui.TranslatorApp._run_pdf_epub_book(
        app, {"path": str(a)}, CONVERT, CODEX, "pt-br", ""
    )
    cmd, env = calls[0]
    assert ok and isinstance(cmd, list) and str(a) in cmd
    assert "DATALAB_API_KEY" not in env
    logged = "".join(t[1] for t in app.log_queue.queue)
    assert "dl-secret" not in logged


def test_datalab_item_runs_only_with_its_own_confirmation(pdfs, monkeypatch):
    a, _ = pdfs
    monkeypatch.setenv("DATALAB_API_KEY", "dl-secret")
    s = job.PdfEpubSettings(parser=job.PARSER_DATALAB)
    calls = []
    app = _runner_app({"path": str(a)}, calls)
    gui.TranslatorApp._run_pdf_epub_book(app, {"path": str(a)}, s, CODEX, "pt-br", "")
    assert "--confirm-datalab" not in calls[0][0]
    app._datalab_ok = {str(a)}
    gui.TranslatorApp._run_pdf_epub_book(app, {"path": str(a)}, s, CODEX, "pt-br", "")
    assert "--confirm-datalab" in calls[1][0]
    assert "dl-secret" not in " ".join(calls[1][0])  # the key stays in the environment


def test_edit_choices_become_flags_once(pdfs):
    a, _ = pdfs
    calls = []
    app = _runner_app({}, calls)
    item = {"path": str(a), "_keep_edited": True}
    gui.TranslatorApp._run_pdf_epub_book(app, item, CONVERT, CODEX, "pt-br", "")
    assert "--keep-edited-source" in calls[0][0] and "_keep_edited" not in item


# --------------------------------------------------- confirmacoes antes de rodar
def _confirm_app(item):
    return SimpleNamespace(
        book_queue=[item],
        engine_var=SimpleNamespace(get=lambda: "OpenAI (API Key)"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        model_var=SimpleNamespace(get=lambda: "gpt-6-luna"),
    )


def test_translate_needs_an_explicit_yes_and_a_no_runs_nothing(pdfs, monkeypatch):
    a, _ = pdfs
    asked = []
    monkeypatch.setattr(
        gui.messagebox, "askyesno", lambda title, text: asked.append(text) or False
    )
    monkeypatch.setattr(
        gui, "run_pdf_preflight", lambda *a, **k: pytest.fail("preflight after a no")
    )
    item = {
        "path": str(a),
        "status": gui.STATUS_PENDENTE,
        "pdf_epub": job.PdfEpubSettings(mode=job.MODE_TRANSLATE).to_dict(),
    }
    app = _confirm_app(item)
    assert gui.TranslatorApp._collect_pdf_epub_parsers(app) is None
    assert "pt-br" in asked[0] and "gpt-6-luna" in asked[0] and "OpenAI" in asked[0]


def test_convert_needs_no_confirmation_but_checks_requirements(pdfs, monkeypatch):
    a, _ = pdfs
    saved, started = _patch_start_queue_side_effects(monkeypatch)
    monkeypatch.setattr(
        gui.messagebox, "askyesno", lambda *x: pytest.fail("no dialog expected")
    )
    shown = []
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda t, m: shown.append(m))
    missing = job.PreflightReport(missing=[job.Missing("Pandoc", "instale")])
    monkeypatch.setattr(gui, "run_pdf_preflight", lambda *a, **k: missing)
    item = {
        "path": str(a),
        "status": gui.STATUS_PENDENTE,
        "pdf_epub": CONVERT.to_dict(),
    }
    app = _start_queue_app([item], api_key="")
    gui.TranslatorApp.start_queue(app)
    gui.TranslatorApp._drain_log_queue(app)
    assert "Pandoc" in shown[0] and "nada foi instalado" in shown[0]
    assert saved == [] and started == [] and app.queue_running is False

    monkeypatch.setattr(gui, "run_pdf_preflight", lambda *a, **k: job.PreflightReport())
    gui.TranslatorApp.start_queue(app)
    gui.TranslatorApp._drain_log_queue(app)
    assert len(saved) == 1 and len(started) == 1 and app.queue_running is True


def test_datalab_item_is_blocked_by_a_refusal_and_by_a_missing_key(pdfs, monkeypatch):
    a, _ = pdfs
    s = job.PdfEpubSettings(parser=job.PARSER_DATALAB)
    item = {"path": str(a), "status": gui.STATUS_PENDENTE, "pdf_epub": s.to_dict()}
    monkeypatch.delenv("DATALAB_API_KEY", raising=False)
    asked = []
    monkeypatch.setattr(
        gui.messagebox, "askyesno", lambda t, m: asked.append(m) or False
    )
    app = _confirm_app(item)
    assert gui.TranslatorApp._collect_pdf_epub_parsers(app) is None
    assert "ENVIADO" in asked[0] and "cobra por pagina" in asked[0]
    # confirmed, but there is no key: still blocked, nothing sent
    errors = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda t, m: True)
    monkeypatch.setattr(gui.messagebox, "showerror", lambda t, m: errors.append(m))
    assert gui.TranslatorApp._collect_pdf_epub_parsers(app) is None
    assert "DATALAB_API_KEY" in errors[0]


def test_a_sample_job_cannot_be_queued_as_a_book(pdfs, monkeypatch):
    a, _ = pdfs
    errors = []
    monkeypatch.setattr(gui.messagebox, "showerror", lambda t, m: errors.append(m))
    item = {
        "path": str(a),
        "status": gui.STATUS_PENDENTE,
        "pdf_epub": job.PdfEpubSettings(mode=job.MODE_SAMPLE).to_dict(),
    }
    assert gui.TranslatorApp._collect_pdf_epub_parsers(_confirm_app(item)) is None
    assert "amostra" in errors[0]


def _start_queue_app(
    items,
    *,
    engine="OpenAI (API Key)",
    api_key="sk-test",
    paused=False,
    lang="pt-br",
    model="gpt-6-luna",
):
    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        paused=paused,
        stop_requested=False,
        pause_requested=False,
        book_queue=items,
        engine_var=SimpleNamespace(get=lambda: engine),
        key_var=SimpleNamespace(get=lambda: api_key),
        lang_var=SimpleNamespace(get=lambda: lang),
        model_var=SimpleNamespace(get=lambda: model),
        btn_run=SimpleNamespace(configure=lambda **kw: None),
        btn_pause=SimpleNamespace(configure=lambda **kw: None),
        btn_stop=SimpleNamespace(configure=lambda **kw: None),
        progress_lbl=SimpleNamespace(configure=lambda **kw: None),
        log_queue=Queue(),
        log_text=_FakeText(),
        _append_log_text=lambda text: None,
        winfo_exists=lambda: True,
        after=lambda *args: None,
        _drain_log_queue=lambda: None,
        log_cleared=False,
        refreshed=False,
    )
    app.clear_log = lambda: setattr(app, "log_cleared", True)
    app._refresh_queue_view = lambda: setattr(app, "refreshed", True)
    app._run_queue = lambda: None
    return app


def _patch_start_queue_side_effects(monkeypatch):
    saved = []
    started = []

    class FakeThread:
        def __init__(self, target=None, daemon=None):
            self.target = target
            self.daemon = daemon

        def start(self):
            if getattr(self.target, "__name__", "") == "check_preflight":
                self.target()
            else:
                started.append(self.target)

    monkeypatch.setattr(gui, "save_queue_state", lambda q: saved.append(list(q)))
    monkeypatch.setattr(gui.threading, "Thread", FakeThread)
    return saved, started


@pytest.mark.parametrize("status", [gui.STATUS_ERRO, gui.STATUS_CANCELADO])
def test_start_queue_retries_datalab_convert_with_consent_and_flag(
    pdfs, monkeypatch, status
):
    a, _ = pdfs
    monkeypatch.setenv("DATALAB_API_KEY", "dl-secret")
    saved, started = _patch_start_queue_side_effects(monkeypatch)
    asked = []
    monkeypatch.setattr(
        gui.messagebox, "askyesno", lambda t, m: asked.append((t, m)) or True
    )
    monkeypatch.setattr(gui, "run_pdf_preflight", lambda *a, **k: job.PreflightReport())

    settings = job.PdfEpubSettings(mode=job.MODE_CONVERT, parser=job.PARSER_DATALAB)
    item = {
        "path": str(a),
        "status": status,
        "percent": 35,
        "pdf_epub": settings.to_dict(),
    }
    app = _start_queue_app([item], api_key="")

    gui.TranslatorApp.start_queue(app)
    assert item["status"] == status and saved == [] and started == []
    gui.TranslatorApp._drain_log_queue(app)

    assert len(asked) == 1 and "Datalab" in asked[0][0]
    assert app._datalab_ok == {str(a)}
    assert item["status"] == gui.STATUS_PENDENTE and item["percent"] is None
    assert len(saved) == 1 and len(started) == 1

    calls = []
    runner = _runner_app(item, calls)
    runner._datalab_ok = app._datalab_ok
    gui.TranslatorApp._run_pdf_epub_book(runner, item, settings, CODEX, "pt-br", "")
    assert "--confirm-datalab" in calls[0][0]


@pytest.mark.parametrize("status", [gui.STATUS_ERRO, gui.STATUS_CANCELADO])
def test_start_queue_retries_datalab_translate_with_both_prompts(
    pdfs, monkeypatch, status
):
    a, _ = pdfs
    monkeypatch.setenv("DATALAB_API_KEY", "dl-secret")
    saved, started = _patch_start_queue_side_effects(monkeypatch)
    asked = []
    monkeypatch.setattr(
        gui.messagebox, "askyesno", lambda t, m: asked.append((t, m)) or True
    )
    monkeypatch.setattr(gui, "run_pdf_preflight", lambda *a, **k: job.PreflightReport())

    settings = job.PdfEpubSettings(mode=job.MODE_TRANSLATE, parser=job.PARSER_DATALAB)
    item = {
        "path": str(a),
        "status": status,
        "percent": 50,
        "pdf_epub": settings.to_dict(),
    }
    app = _start_queue_app([item], api_key="sk-test")

    gui.TranslatorApp.start_queue(app)
    gui.TranslatorApp._drain_log_queue(app)

    assert len(asked) == 2
    assert "Datalab" in asked[0][0]
    assert "traducao" in asked[1][0].lower()
    assert app._datalab_ok == {str(a)}
    assert item["status"] == gui.STATUS_PENDENTE and item["percent"] is None
    assert len(saved) == 1 and len(started) == 1


@pytest.mark.parametrize("status", [gui.STATUS_ERRO, gui.STATUS_CANCELADO])
@pytest.mark.parametrize("is_pdf_translate", [True, False])
def test_start_queue_missing_api_key_preserves_retry_status(
    pdfs, monkeypatch, status, is_pdf_translate
):
    a, _ = pdfs
    saved, started = _patch_start_queue_side_effects(monkeypatch)
    errors = []
    monkeypatch.setattr(gui.messagebox, "showerror", lambda t, m: errors.append(m))
    monkeypatch.setattr(
        gui.messagebox, "askyesno", lambda *x: pytest.fail("no dialog expected")
    )
    monkeypatch.setattr(
        gui, "run_pdf_preflight", lambda *a, **k: pytest.fail("no preflight expected")
    )

    item = {"path": str(a), "status": status, "percent": 60}
    if is_pdf_translate:
        item["pdf_epub"] = job.PdfEpubSettings(mode=job.MODE_TRANSLATE).to_dict()
    app = _start_queue_app([item], engine="OpenAI (API Key)", api_key="   ")

    gui.TranslatorApp.start_queue(app)

    assert errors and "API Key" in errors[0]
    assert item["status"] == status and item["percent"] == 60
    assert saved == [] and started == [] and app.queue_running is False


@pytest.mark.parametrize("status", [gui.STATUS_ERRO, gui.STATUS_CANCELADO])
def test_start_queue_declined_second_prompt_clears_datalab_ok_and_preserves_state(
    pdfs, monkeypatch, status
):
    a, b = pdfs
    monkeypatch.setenv("DATALAB_API_KEY", "dl-secret")
    saved, started = _patch_start_queue_side_effects(monkeypatch)
    answers = iter([True, False])
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda t, m: next(answers))
    monkeypatch.setattr(
        gui, "run_pdf_preflight", lambda *a, **k: pytest.fail("no preflight after no")
    )

    first = {
        "path": str(a),
        "status": status,
        "percent": 20,
        "pdf_epub": job.PdfEpubSettings(
            mode=job.MODE_CONVERT, parser=job.PARSER_DATALAB
        ).to_dict(),
    }
    second = {
        "path": str(b),
        "status": gui.STATUS_CANCELADO,
        "percent": 80,
        "pdf_epub": job.PdfEpubSettings(mode=job.MODE_TRANSLATE).to_dict(),
    }
    app = _start_queue_app([first, second], api_key="sk-test")

    gui.TranslatorApp.start_queue(app)

    assert app._datalab_ok == set()
    assert first["status"] == status and first["percent"] == 20
    assert second["status"] == gui.STATUS_CANCELADO and second["percent"] == 80
    assert saved == [] and started == [] and app.queue_running is False


@pytest.mark.parametrize("status", [gui.STATUS_ERRO, gui.STATUS_CANCELADO])
def test_start_queue_failed_preflight_clears_datalab_ok_and_preserves_state(
    pdfs, monkeypatch, status
):
    a, _ = pdfs
    monkeypatch.setenv("DATALAB_API_KEY", "dl-secret")
    saved, started = _patch_start_queue_side_effects(monkeypatch)
    warnings = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda t, m: True)
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda t, m: warnings.append(m))
    missing = job.PreflightReport(missing=[job.Missing("Pandoc", "instale")])
    monkeypatch.setattr(gui, "run_pdf_preflight", lambda *a, **k: missing)

    item = {
        "path": str(a),
        "status": status,
        "percent": 45,
        "pdf_epub": job.PdfEpubSettings(
            mode=job.MODE_CONVERT, parser=job.PARSER_DATALAB
        ).to_dict(),
    }
    app = _start_queue_app([item], api_key="")

    gui.TranslatorApp.start_queue(app)
    gui.TranslatorApp._drain_log_queue(app)

    assert warnings and "Pandoc" in warnings[0]
    assert app._datalab_ok == set()
    assert item["status"] == status and item["percent"] == 45
    assert (
        saved == []
        and started == []
        and app.queue_running is False
        and app.queue_checking is False
    )


def test_start_queue_paused_resume_ignores_error_canceled_and_completed_items(
    pdfs, monkeypatch
):
    a, b = pdfs
    saved, started = _patch_start_queue_side_effects(monkeypatch)
    preflight_parsers = []
    monkeypatch.setattr(
        gui.messagebox, "askyesno", lambda *x: pytest.fail("no dialog expected")
    )
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda *x: pytest.fail("no error expected")
    )
    monkeypatch.setattr(
        gui,
        "run_pdf_preflight",
        lambda py, parser: preflight_parsers.append(parser) or job.PreflightReport(),
    )

    paused_item = {
        "path": str(a),
        "status": gui.STATUS_PAUSADO,
        "percent": 55,
        "pdf_epub": CONVERT.to_dict(),
    }
    error_item = {
        "path": str(b),
        "status": gui.STATUS_ERRO,
        "percent": 40,
        "pdf_epub": job.PdfEpubSettings(
            mode=job.MODE_TRANSLATE, parser=job.PARSER_DATALAB
        ).to_dict(),
    }
    canceled_item = {
        "path": str(b),
        "status": gui.STATUS_CANCELADO,
        "percent": 15,
        "pdf_epub": job.PdfEpubSettings(
            mode=job.MODE_CONVERT, parser=job.PARSER_DATALAB
        ).to_dict(),
    }
    done_item = {
        "path": str(b),
        "status": gui.STATUS_CONCLUIDO,
        "percent": 100,
        "pdf_epub": job.PdfEpubSettings(
            mode=job.MODE_TRANSLATE, parser=job.PARSER_DATALAB
        ).to_dict(),
    }
    app = _start_queue_app(
        [paused_item, error_item, canceled_item, done_item],
        engine="OpenAI (API Key)",
        api_key="",
        paused=True,
    )

    gui.TranslatorApp.start_queue(app)
    gui.TranslatorApp._drain_log_queue(app)

    assert preflight_parsers == [job.PARSER_DOCLING]
    assert app._datalab_ok == set()
    assert paused_item["status"] == gui.STATUS_PAUSADO and paused_item["percent"] == 55
    assert error_item["status"] == gui.STATUS_ERRO and error_item["percent"] == 40
    assert (
        canceled_item["status"] == gui.STATUS_CANCELADO
        and canceled_item["percent"] == 15
    )
    assert done_item["status"] == gui.STATUS_CONCLUIDO
    assert len(saved) == 1 and len(started) == 1 and app.queue_running is True


def test_sample_runs_through_the_local_command_only(pdfs, monkeypatch):
    sample = job.PdfEpubSettings(mode=job.MODE_SAMPLE, pages="1-2")
    cmd = job.build_pdf_epub_command("py", pdfs[0], sample)
    assert (
        cmd[cmd.index("--mode") + 1] == "sample"
        and cmd[cmd.index("--pdf-parser") + 1] == "docling"
    )
    assert "--api_format" not in cmd and "--key" not in cmd
    assert job.parse_sample_line(job.SAMPLE_SOURCE_PREFIX + " C:/x/source.md") == (
        "source",
        "C:/x/source.md",
    )
    assert job.parse_sample_line(job.SAMPLE_SUMMARY_PREFIX + ' {"pages": "1-2"}') == (
        "summary",
        {"pages": "1-2"},
    )
    assert (
        job.parse_saved_line("Converted book saved: C:/a b/é.epub") == "C:/a b/é.epub"
    )


# -------------------------------------------- tarefas assincronas e dialogo
class _FakeVar:
    def __init__(self, value):
        self._value = value

    def get(self):
        return self._value

    def set(self, value):
        self._value = value


class _FakeWidget:
    def __init__(self):
        self.config = {}
        self.states = []

    def configure(self, **kwargs):
        self.config.update(kwargs)
        if "state" in kwargs:
            self.states.append(kwargs["state"])


class _FakeText:
    def __init__(self):
        self.chunks = []

    def insert(self, _index, text):
        self.chunks.append(text)

    def index(self, _spec):
        return f"{len(''.join(self.chunks).splitlines()) + 1}.0"

    def delete(self, *_args):
        self.chunks.clear()

    def see(self, *_args):
        pass


def _drain_until_empty(app, timeout=3.0):
    import time

    deadline = time.monotonic() + timeout
    while app.log_queue.empty() and time.monotonic() < deadline:
        time.sleep(0.01)
    gui.TranslatorApp._drain_log_queue(app)


def test_pdf_page_count_fallback_scans_in_bounded_chunks_across_boundaries(
    tmp_path, monkeypatch
):
    import builtins

    monkeypatch.setitem(sys.modules, "pypdfium2", None)
    chunk_size = 256
    monkeypatch.setattr(job, "_PAGE_SCAN_CHUNK_SIZE", chunk_size)
    monkeypatch.setattr(job, "_PAGE_SCAN_OVERLAP", 64)

    # Construct a file where:
    # 1) /Type /Page spans chunk 1 -> chunk 2 boundary
    # 2) /Type /Pages spans chunk 2 -> chunk 3 boundary (must NOT be counted)
    # 3) /Type /Page sits at the very end of the file
    part1 = b"x" * (chunk_size - 5) + b"/Type /Page\n"
    pad2 = b"y" * (chunk_size * 2 - len(part1) - len(b"/Type /Page"))
    part2 = pad2 + b"/Type /Pages\n"
    part3 = b"z" * 40 + b"/Type /Page"
    pdf_path = tmp_path / "chunked.pdf"
    pdf_path.write_bytes(part1 + part2 + part3)

    read_sizes = []
    real_open = builtins.open

    class _TrackingFile:
        def __init__(self, inner):
            self._inner = inner

        def read(self, size=-1):
            read_sizes.append(size)
            return self._inner.read(size)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self._inner.close()

    def tracking_open(file, mode="r", *args, **kwargs):
        handle = real_open(file, mode, *args, **kwargs)
        if Path(file) == pdf_path and "b" in mode:
            return _TrackingFile(handle)
        return handle

    monkeypatch.setattr(builtins, "open", tracking_open)

    assert job.pdf_page_count(pdf_path) == 2
    assert read_sizes and all(s == chunk_size for s in read_sizes)


def test_upload_to_gdrive_enforces_timeout_and_logs_error(monkeypatch, tmp_path):
    import subprocess

    book = tmp_path / "livro.epub"
    book.write_text("ok", encoding="utf-8")
    seen_kwargs = {}
    logs = []

    def fake_run(cmd, **kwargs):
        seen_kwargs.update(kwargs)
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs["timeout"])

    monkeypatch.setenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", "folder-timeout-test")
    monkeypatch.setattr(gui.subprocess, "run", fake_run)
    monkeypatch.setattr(gui, "find_gdrive_cmd", lambda: "gdrive")

    ok = gui.upload_to_gdrive(
        str(book), folder_id="folder_timeout_test", log_callback=logs.append, timeout=12
    )
    assert ok is False
    assert seen_kwargs["shell"] is False
    assert seen_kwargs["timeout"] == 12
    assert any("Tempo limite excedido" in line and "12s" in line for line in logs)


def test_upload_selected_completed_to_gdrive_runs_in_daemon_thread(
    monkeypatch, tmp_path
):
    import threading

    translated = tmp_path / "livro_bilingual.epub"
    translated.write_text("ok", encoding="utf-8")

    main_tid = threading.get_ident()
    worker_info = {}
    started = threading.Event()
    release = threading.Event()
    infos = []

    def fake_upload(path, folder_id=None, log_callback=None):
        worker_info["tid"] = threading.get_ident()
        worker_info["daemon"] = threading.current_thread().daemon
        worker_info["folder_id"] = folder_id
        if log_callback:
            log_callback(f"[GDRIVE] Enviando {path}\n")
        started.set()
        release.wait(timeout=3)
        return True

    monkeypatch.setattr(gui, "upload_to_gdrive", fake_upload)
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda *args: infos.append(args))

    btn = _FakeWidget()
    log_text = _FakeText()
    app = SimpleNamespace(
        completed_listbox=SimpleNamespace(curselection=lambda: (0,)),
        completed_books=[{"name": translated.name, "path": str(translated)}],
        gdrive_folder_id_var=SimpleNamespace(get=lambda: "folder_daemon_test"),
        btn_gdrive_upload=btn,
        gdrive_uploading=False,
        log_queue=Queue(),
        log_text=log_text,
        _append_log_text=lambda text: log_text.insert("end", text),
        winfo_exists=lambda: True,
        after=lambda *args: None,
        _drain_log_queue=lambda: None,
    )
    app.log = lambda text: app.log_queue.put(("log", text))

    gui.TranslatorApp.upload_selected_completed_to_gdrive(app)
    assert started.wait(timeout=3)
    assert app.gdrive_uploading is True
    assert btn.config["state"] == gui.tk.DISABLED
    assert worker_info["tid"] != main_tid
    assert worker_info["daemon"] is True

    # Log line renders while upload is still running
    gui.TranslatorApp._drain_log_queue(app)
    assert any("[GDRIVE]" in chunk for chunk in log_text.chunks)
    assert infos == []

    release.set()
    _drain_until_empty(app)
    assert app.gdrive_uploading is False
    assert btn.config["state"] == gui.tk.NORMAL
    assert len(infos) == 1


def test_run_sample_counts_pages_once_off_ui_thread_and_surfaces_error(
    pdfs, monkeypatch
):
    import threading

    a, _ = pdfs
    main_tid = threading.get_ident()
    page_count_threads = []
    preflight_threads = []
    busy_calls = []
    errors = []
    done_event = threading.Event()

    def fake_page_count(path):
        page_count_threads.append(threading.get_ident())
        return 3

    def fake_preflight(*args, **kwargs):
        preflight_threads.append(threading.get_ident())
        return job.PreflightReport()

    monkeypatch.setattr(job, "pdf_page_count", fake_page_count)
    monkeypatch.setattr(gui, "run_pdf_preflight", fake_preflight)
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda title, msg, **kw: errors.append((title, msg)),
    )

    dialog = SimpleNamespace(
        winfo_exists=lambda: True,
        set_busy=lambda busy, text="": busy_calls.append((busy, text)),
    )
    progress_lbl = _FakeWidget()
    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        sample_running=False,
        _pdf_epub_dialog=dialog,
        progress_lbl=progress_lbl,
        log_queue=Queue(),
        log_text=_FakeText(),
        _append_log_text=lambda text: None,
        winfo_exists=lambda: True,
        after=lambda *args: None,
        _drain_log_queue=lambda: None,
    )
    app.log = lambda text: app.log_queue.put(("log", text))

    def fake_run_process(cmd, book_path, env=None, line_hook=None):
        done_event.set()
        return False, None

    app._run_process = fake_run_process

    gui.TranslatorApp.run_sample(
        app, str(a), job.PdfEpubSettings(mode=job.MODE_SAMPLE, pages="")
    )
    assert busy_calls[0][0] is True
    assert done_event.wait(timeout=3)

    # Wait until sample_error is queued, then drain on main thread
    import time

    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if any(
            isinstance(ev, tuple) and ev[0] == "sample_error"
            for ev in list(app.log_queue.queue)
        ):
            break
        time.sleep(0.01)

    gui.TranslatorApp._drain_log_queue(app)
    assert len(page_count_threads) == 1
    assert page_count_threads[0] != main_tid
    assert len(preflight_threads) == 1
    assert preflight_threads[0] != main_tid
    assert busy_calls[-1] == (False, "")
    assert app.sample_running is False
    assert len(errors) == 1
    assert "amostra" in errors[0][1].lower()


def test_start_queue_disables_run_button_runs_preflight_async_and_restores_on_failure(
    pdfs, monkeypatch
):
    import threading

    a, _ = pdfs
    main_tid = threading.get_ident()
    preflight_info = {}
    started = threading.Event()
    release = threading.Event()
    warnings = []

    def fake_preflight(py, parser):
        preflight_info["tid"] = threading.get_ident()
        preflight_info["daemon"] = threading.current_thread().daemon
        started.set()
        release.wait(timeout=3)
        return job.PreflightReport(missing=[job.Missing("Pandoc", "instale")])

    monkeypatch.setattr(gui, "run_pdf_preflight", fake_preflight)
    monkeypatch.setattr(
        gui.messagebox, "showwarning", lambda t, m: warnings.append((t, m))
    )

    btn_run = _FakeWidget()
    progress_lbl = _FakeWidget()
    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        paused=False,
        book_queue=[
            {
                "path": str(a),
                "status": gui.STATUS_PENDENTE,
                "percent": None,
                "pdf_epub": CONVERT.to_dict(),
            }
        ],
        engine_var=_FakeVar(CODEX),
        lang_var=_FakeVar("pt-br"),
        model_var=_FakeVar(""),
        key_var=_FakeVar(""),
        btn_run=btn_run,
        btn_pause=_FakeWidget(),
        btn_stop=_FakeWidget(),
        progress_lbl=progress_lbl,
        log_queue=Queue(),
        log_text=_FakeText(),
        _append_log_text=lambda text: None,
        clear_log=lambda: None,
        winfo_exists=lambda: True,
        after=lambda *args: None,
        _drain_log_queue=lambda: None,
        _refresh_queue_view=lambda: None,
        _run_queue=lambda: pytest.fail(
            "_run_queue must not start after failed preflight"
        ),
    )

    gui.TranslatorApp.start_queue(app)
    assert started.wait(timeout=3)
    assert app.queue_checking is True
    assert btn_run.config["state"] == gui.tk.DISABLED
    assert "Verificando" in progress_lbl.config["text"]
    assert preflight_info["tid"] != main_tid
    assert preflight_info["daemon"] is True

    release.set()
    _drain_until_empty(app)
    assert app.queue_checking is False
    assert app.queue_running is False
    assert btn_run.config["state"] == gui.tk.NORMAL
    assert progress_lbl.config["text"] == ""
    assert len(warnings) == 1 and "Pandoc" in warnings[0][1]


def test_start_queue_runs_queue_after_async_preflight_succeeds(pdfs, monkeypatch):
    import threading

    a, _ = pdfs
    ran = threading.Event()
    monkeypatch.setattr(
        gui, "run_pdf_preflight", lambda py, parser: job.PreflightReport()
    )
    monkeypatch.setattr(gui, "save_queue_state", lambda *args, **kwargs: None)

    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        paused=False,
        book_queue=[
            {
                "path": str(a),
                "status": gui.STATUS_PENDENTE,
                "percent": None,
                "pdf_epub": CONVERT.to_dict(),
            }
        ],
        engine_var=_FakeVar(CODEX),
        lang_var=_FakeVar("pt-br"),
        model_var=_FakeVar(""),
        key_var=_FakeVar(""),
        btn_run=_FakeWidget(),
        btn_pause=_FakeWidget(),
        btn_stop=_FakeWidget(),
        progress_lbl=_FakeWidget(),
        log_queue=Queue(),
        log_text=_FakeText(),
        _append_log_text=lambda text: None,
        clear_log=lambda: None,
        winfo_exists=lambda: True,
        after=lambda *args: None,
        _drain_log_queue=lambda: None,
        _refresh_queue_view=lambda: None,
        _run_queue=lambda: ran.set(),
    )

    gui.TranslatorApp.start_queue(app)
    _drain_until_empty(app)
    assert ran.wait(timeout=3)
    assert app.queue_checking is False
    assert app.queue_running is True


def test_open_pdf_epub_dialog_focuses_existing_dialog_instead_of_duplicating(
    pdfs, monkeypatch
):
    a, _ = pdfs
    created = []
    lifted = []
    focused = []

    class _FakeDialog:
        def __init__(self, app, item):
            created.append(item)

        def winfo_exists(self):
            return True

        def lift(self):
            lifted.append(True)

        def focus_force(self):
            focused.append(True)

    monkeypatch.setattr(gui, "PdfEpubDialog", _FakeDialog)
    app = SimpleNamespace(
        _pdf_epub_dialog=None,
        queue_running=False,
        queue_checking=False,
        queue_listbox=SimpleNamespace(curselection=lambda: (0,)),
        book_queue=[{"path": str(a), "status": gui.STATUS_PENDENTE}],
    )

    gui.TranslatorApp.open_pdf_epub_dialog(app)
    gui.TranslatorApp.open_pdf_epub_dialog(app)

    assert len(created) == 1
    assert lifted == [True]
    assert focused == [True]


def test_pdf_epub_dialog_datalab_disables_ocr_and_save_checks_real_env(
    pdfs, monkeypatch
):
    a, _ = pdfs
    monkeypatch.delenv("DATALAB_API_KEY", raising=False)
    errors = []
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda t, m, parent=None: errors.append(m)
    )

    dlg = SimpleNamespace(
        app=SimpleNamespace(book_queue=[], _refresh_queue_view=lambda: None),
        item={"path": str(a)},
        mode_var=_FakeVar(job.MODE_CONVERT),
        parser_var=_FakeVar(job.PARSER_DOCLING),
        pages_var=_FakeVar(""),
        ocr_var=_FakeVar(True),
        ocr_lang_var=_FakeVar("por"),
        src_lang_var=_FakeVar(""),
        ocr_check=_FakeWidget(),
        ocr_lang_entry=_FakeWidget(),
        destroy=lambda: None,
    )
    dlg._settings = lambda mode=None: gui.PdfEpubDialog._settings(dlg, mode=mode)

    dlg.parser_var.set(job.PARSER_DATALAB)
    gui.PdfEpubDialog._on_parser_change(dlg)
    assert dlg.ocr_var.get() is False
    assert dlg.ocr_lang_var.get() == ""
    assert dlg.ocr_check.config["state"] == gui.tk.DISABLED
    assert dlg.ocr_lang_entry.config["state"] == gui.tk.DISABLED

    gui.PdfEpubDialog._save(dlg)
    assert len(errors) == 1 and "DATALAB_API_KEY" in errors[0]
    assert "pdf_epub" not in dlg.item

    dlg.parser_var.set(job.PARSER_DOCLING)
    gui.PdfEpubDialog._on_parser_change(dlg)
    assert dlg.ocr_check.config["state"] == gui.tk.NORMAL
    assert dlg.ocr_lang_entry.config["state"] == gui.tk.DISABLED

    dlg.ocr_var.set(True)
    gui.PdfEpubDialog._on_parser_change(dlg)
    assert dlg.ocr_lang_entry.config["state"] == gui.tk.NORMAL

    dlg.ocr_var.set(False)
    gui.PdfEpubDialog._on_parser_change(dlg)
    assert dlg.ocr_lang_entry.config["state"] == gui.tk.DISABLED


def test_pdf_epub_dialog_check_runs_async_and_guards_destroyed_dialog(monkeypatch):
    import threading

    main_tid = threading.get_ident()
    preflight_info = {}
    started = threading.Event()
    release = threading.Event()
    shown = []

    def fake_preflight(py, parser):
        preflight_info["tid"] = threading.get_ident()
        preflight_info["daemon"] = threading.current_thread().daemon
        started.set()
        release.wait(timeout=3)
        return job.PreflightReport(notes=["Tudo pronto"])

    monkeypatch.setattr(gui, "run_pdf_preflight", fake_preflight)
    monkeypatch.setattr(
        gui.messagebox, "showinfo", lambda t, m, parent=None: shown.append(m)
    )

    alive = {"value": True}
    btn = _FakeWidget()
    status_lbl = _FakeWidget()
    app = SimpleNamespace(
        log_queue=Queue(),
        log_text=_FakeText(),
        _append_log_text=lambda text: None,
        winfo_exists=lambda: True,
        after=lambda *args: None,
        _drain_log_queue=lambda: None,
    )
    dlg = SimpleNamespace(
        app=app,
        _busy=False,
        parser_var=_FakeVar(job.PARSER_DOCLING),
        _action_buttons=[btn],
        status_lbl=status_lbl,
        winfo_exists=lambda: alive["value"],
    )
    dlg.set_busy = lambda busy, text="": gui.PdfEpubDialog.set_busy(dlg, busy, text)
    dlg._on_preflight_done = lambda report: gui.PdfEpubDialog._on_preflight_done(
        dlg, report
    )

    # First run: dialog stays open -> re-enables buttons and shows info
    gui.PdfEpubDialog._check(dlg)
    assert started.wait(timeout=3)
    assert dlg._busy is True
    assert btn.config["state"] == gui.tk.DISABLED
    assert "Verificando" in status_lbl.config["text"]
    assert preflight_info["tid"] != main_tid
    assert preflight_info["daemon"] is True

    release.set()
    _drain_until_empty(app)
    assert dlg._busy is False
    assert btn.config["state"] == gui.tk.NORMAL
    assert status_lbl.config["text"] == ""
    assert len(shown) == 1 and "Tudo pronto" in shown[0]

    # Second run: dialog is closed before preflight finishes -> safely ignored
    started.clear()
    release.clear()
    gui.PdfEpubDialog._check(dlg)
    assert started.wait(timeout=3)
    alive["value"] = False
    release.set()
    _drain_until_empty(app)
    assert len(shown) == 1


# ------------------------------------------- captura de EPUB bilingue e paginas
def test_parse_saved_line_accepts_to_epub_copy_message():
    from book_maker.pipeline.messages import TO_EPUB_COPY

    target = "C:/Meus Livros/Física Básica_pages-1-5_bilingual.epub"
    line = TO_EPUB_COPY.format(path=target)
    assert job.parse_saved_line(line) == target
    assert job.parse_saved_line(f"  {line}  ") == target
    assert job.parse_saved_line(job.BILINGUAL_EPUB_SAVED_PREFIX + "   ") is None


def test_bilingual_epub_path_matches_to_epub_selection_stem(pdfs):
    from book_maker.pipeline.to_epub import epub_path

    a, _ = pdfs
    assert Path(job.bilingual_epub_path(str(a))) == epub_path(a)
    assert Path(job.bilingual_epub_path(str(a), "1-5")) == epub_path(a, "1-5")
    assert Path(job.bilingual_epub_path(str(a), "1 - 5")) == epub_path(a, "1 - 5")


def test_run_process_prefers_final_bilingual_epub_over_earlier_markdown(
    pdfs, monkeypatch
):
    from book_maker.pipeline.messages import TO_EPUB_COPY

    a, _ = pdfs
    md_path = a.parent / "Livro A_book" / "book_bilingual.md"
    epub_path = a.with_name("Livro A_bilingual.epub")

    class FakeProc:
        def __init__(self, lines):
            self.stdout = iter(lines)
            self.returncode = 0

        def wait(self):
            return 0

    lines = [
        f"Bilingual book saved: {md_path}\n",
        TO_EPUB_COPY.format(path=epub_path) + "\n",
    ]
    monkeypatch.setattr(
        gui.subprocess, "Popen", lambda *args, **kwargs: FakeProc(lines)
    )

    app = SimpleNamespace(
        running_proc=None,
        pause_requested=False,
        last_stop_status=None,
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_percent = lambda *args: None

    ok, saved = gui.TranslatorApp._run_process(app, ["py", "make_book.py"], str(a))
    assert ok is True
    assert saved == str(epub_path)


def test_run_queue_rejects_markdown_capture_when_epub_is_missing(
    tmp_path, pdfs, monkeypatch
):
    a, _ = pdfs
    bundle = a.parent / "Livro A_book"
    bundle.mkdir()
    md = bundle / "book_bilingual.md"
    md.write_text("# Livro\n\nTraducao\n", encoding="utf-8")

    delivered = []
    translate = job.PdfEpubSettings(mode=job.MODE_TRANSLATE, pages="1-5")
    app = _app(tmp_path, a, translate, (True, str(md)))
    app._deliver_if_asked = lambda book: delivered.append(book)

    gui.TranslatorApp._run_queue(app)
    events = list(app.log_queue.queue)
    _drain(app, monkeypatch)

    assert app.book_queue[0]["status"] == gui.STATUS_ERRO
    assert delivered == []
    assert "book_completed" not in [e[0] for e in events]


def test_run_queue_resolves_paged_bilingual_epub_when_saved_book_is_missing(
    tmp_path, pdfs, monkeypatch
):
    a, _ = pdfs
    full_epub = a.with_name("Livro A_bilingual.epub")
    full_epub.write_bytes(b"FULL")
    paged_epub = a.with_name("Livro A_pages-1-5_bilingual.epub")
    paged_epub.write_bytes(b"PAGED")

    delivered = []
    translate = job.PdfEpubSettings(mode=job.MODE_TRANSLATE, pages="1 - 5")
    app = _app(tmp_path, a, translate, (True, None))
    app._deliver_if_asked = lambda book: delivered.append(book)

    gui.TranslatorApp._run_queue(app)
    events = list(app.log_queue.queue)
    _drain(app, monkeypatch)

    assert app.book_queue == []
    assert app.completed_books[0]["path"] == str(paged_epub)
    assert delivered == [str(paged_epub)]
    assert ("book_completed", str(a), str(paged_epub)) in events


def test_find_translated_book_locates_paged_epubs_and_skips_temp(tmp_path):
    pdf = tmp_path / "Livro A.pdf"
    pdf.write_bytes(b"%PDF")

    temp_paged = tmp_path / "Livro A_pages-1-5_bilingual_temp.epub"
    temp_paged.write_bytes(b"TEMP")
    assert gui.find_translated_book(str(pdf)) is None

    paged_epub = tmp_path / "Livro A_pages-1-5_bilingual.epub"
    paged_epub.write_bytes(b"PAGED")

    # Directory scan finds paged bilingual EPUB even when pages is omitted
    assert gui.find_translated_book(str(pdf)) == str(paged_epub)

    # When both full-book and paged EPUB exist, passing pages selects the paged one
    full_epub = tmp_path / "Livro A_bilingual.epub"
    full_epub.write_bytes(b"FULL")
    assert gui.find_translated_book(str(pdf), pages="1 - 5") == str(paged_epub)
    assert gui.find_translated_book(str(pdf)) == str(full_epub)

    # Also resolves paged converted EPUB when pages is passed
    paged_epub.unlink()
    full_epub.unlink()
    paged_converted = tmp_path / "Livro A_pages-2-3_converted.epub"
    paged_converted.write_bytes(b"CONV")
    assert gui.find_translated_book(str(pdf), pages="2-3") == str(paged_converted)


def test_preflight_locks_controls_and_animates_indeterminate_bar(pdfs, monkeypatch):
    import threading

    a, _ = pdfs
    started = threading.Event()
    release = threading.Event()
    engine_restored = []

    def fake_preflight(py, parser):
        started.set()
        release.wait(timeout=3)
        return job.PreflightReport(missing=[job.Missing("Pandoc", "instale")])

    monkeypatch.setattr(gui, "run_pdf_preflight", fake_preflight)
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda *args: None)

    class FakeBar:
        def __init__(self):
            self.mode = "determinate"
            self.value = 0
            self.running = False

        def configure(self, **kw):
            if "mode" in kw:
                self.mode = kw["mode"]
            if "value" in kw:
                self.value = kw["value"]

        def start(self, interval=None):
            self.running = True

        def stop(self):
            self.running = False

    queue_btns = [_FakeWidget() for _ in range(6)]
    opt_checks = [_FakeWidget() for _ in range(5)]
    engine_combo = _FakeWidget()
    lang_entry = _FakeWidget()
    deliver_entry = _FakeWidget()
    btn_deliver_dir = _FakeWidget()
    key_entry = _FakeWidget()
    model_combo = _FakeWidget()
    effort_combo = _FakeWidget()
    bar = FakeBar()

    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        paused=False,
        book_queue=[
            {
                "path": str(a),
                "status": gui.STATUS_PENDENTE,
                "percent": None,
                "pdf_epub": CONVERT.to_dict(),
            }
        ],
        engine_var=_FakeVar(CODEX),
        lang_var=_FakeVar("pt-br"),
        model_var=_FakeVar(""),
        key_var=_FakeVar(""),
        btn_run=_FakeWidget(),
        btn_pause=_FakeWidget(),
        btn_stop=_FakeWidget(),
        progress_lbl=_FakeWidget(),
        progress_bar=bar,
        _queue_action_buttons=queue_btns,
        _option_checkbuttons=opt_checks,
        engine_combo=engine_combo,
        lang_entry=lang_entry,
        deliver_entry=deliver_entry,
        btn_deliver_dir=btn_deliver_dir,
        key_entry=key_entry,
        model_combo=model_combo,
        effort_combo=effort_combo,
        on_engine_change=lambda: engine_restored.append(True),
        log_queue=Queue(),
        log_text=_FakeText(),
        _append_log_text=lambda text: None,
        clear_log=lambda: None,
        winfo_exists=lambda: True,
        after=lambda *args: None,
        _drain_log_queue=lambda: None,
        _refresh_queue_view=lambda: None,
        _run_queue=lambda *args: pytest.fail("_run_queue must not run"),
    )

    gui.TranslatorApp.start_queue(app)
    assert started.wait(timeout=3)
    assert bar.mode == "indeterminate" and bar.running is True
    for w in (
        queue_btns
        + opt_checks
        + [
            engine_combo,
            lang_entry,
            deliver_entry,
            btn_deliver_dir,
            key_entry,
            model_combo,
            effort_combo,
        ]
    ):
        assert w.config["state"] == gui.tk.DISABLED

    release.set()
    _drain_until_empty(app)
    assert bar.mode == "determinate" and bar.running is False and bar.value == 0
    for w in queue_btns + opt_checks + [lang_entry, deliver_entry, btn_deliver_dir]:
        assert w.config["state"] == gui.tk.NORMAL
    assert engine_combo.config["state"] == "readonly"
    assert engine_restored == [True]


def test_run_pdf_epub_book_uses_run_config_without_live_tk_reads(pdfs):
    a, _ = pdfs
    calls = []

    def forbidden():
        raise AssertionError("Must not read live Tk var when run_config is passed")

    app = SimpleNamespace(
        model_var=SimpleNamespace(get=forbidden),
        effort_var=SimpleNamespace(get=forbidden),
        log_queue=Queue(),
        last_stop_status=None,
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._run_process = lambda cmd, key, env=None, line_hook=None: (
        calls.append(cmd) or True,
        "x",
    )
    cfg = gui.RunConfig(
        engine="OpenAI (API Key)",
        lang="pt-br",
        api_key="sk-test",
        model="gpt-6-luna",
        effort="high",
        deliver_dir="",
        single_mode=True,
        resume_wanted=True,
        continue_on_error=True,
        cleanup=False,
        gdrive_upload=False,
    )
    s = job.PdfEpubSettings(mode=job.MODE_TRANSLATE)
    ok, _ = gui.TranslatorApp._run_pdf_epub_book(
        app, {"path": str(a)}, s, cfg.engine, cfg.lang, cfg.api_key, cfg
    )
    assert ok is True
    assert "gpt-6-luna" in calls[0]
    assert "high" in calls[0]


def test_pdf_epub_dialog_on_close_prompts_while_busy_or_sample_running(monkeypatch):
    destroyed = []
    prompts = []
    cancelled_samples = []
    answer = {"value": False}

    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda title, msg, parent=None: (
            prompts.append((title, msg, parent)),
            answer["value"],
        )[1],
    )

    app = SimpleNamespace(
        sample_running=False,
        cancel_sample=lambda: cancelled_samples.append(True) or True,
    )
    dlg = SimpleNamespace(
        app=app,
        _busy=True,
        _active_task="preflight",
        _preflight_cancel_event=None,
        _preflight_proc=None,
        _preflight_token=1,
        set_busy=lambda busy, text="": setattr(dlg, "_busy", bool(busy)),
        destroy=lambda: destroyed.append(True),
    )

    # Declining the prompt keeps the dialog open while busy
    gui.PdfEpubDialog._on_close(dlg)
    assert len(prompts) == 1
    assert prompts[0][2] is dlg
    assert destroyed == []

    # Declining while sample is running also keeps the dialog open
    dlg._busy = False
    dlg._active_task = None
    app.sample_running = True
    gui.PdfEpubDialog._on_close(dlg)
    assert len(prompts) == 2
    assert cancelled_samples == []
    assert destroyed == []

    # Confirming while sample is running cancels the sample and closes the dialog
    answer["value"] = True
    gui.PdfEpubDialog._on_close(dlg)
    assert len(prompts) == 3
    assert cancelled_samples == [True]
    assert destroyed == [True]

    # Allowed immediately without prompt when neither busy nor running a sample
    destroyed.clear()
    app.sample_running = False
    dlg._busy = False
    gui.PdfEpubDialog._on_close(dlg)
    assert len(prompts) == 3
    assert destroyed == [True]


def test_start_queue_and_open_pdf_epub_dialog_block_while_sample_running(
    pdfs, monkeypatch
):
    a, _ = pdfs
    created = []

    class _FakeDialog:
        def __init__(self, app, item):
            created.append(item)

    monkeypatch.setattr(gui, "PdfEpubDialog", _FakeDialog)
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda *args, **kwargs: pytest.fail("showerror must not be called"),
    )
    monkeypatch.setattr(
        gui.messagebox,
        "showinfo",
        lambda *args, **kwargs: pytest.fail("showinfo must not be called"),
    )

    app = SimpleNamespace(
        _pdf_epub_dialog=None,
        queue_running=False,
        queue_checking=False,
        sample_running=True,
        paused=False,
        book_queue=[{"path": str(a), "status": gui.STATUS_PENDENTE}],
        queue_listbox=SimpleNamespace(curselection=lambda: (0,)),
        _run_queue=lambda: pytest.fail("_run_queue must not start during sample"),
    )

    gui.TranslatorApp.start_queue(app)
    assert app.queue_running is False
    assert app.queue_checking is False

    gui.TranslatorApp.open_pdf_epub_dialog(app)
    assert created == []
    assert app._pdf_epub_dialog is None


def test_run_process_uses_local_proc_handle_and_preserves_replaced_running_proc(
    pdfs, monkeypatch
):
    a, _ = pdfs

    class FakeProc:
        def __init__(self, lines, on_read=None):
            self._lines = lines
            self._on_read = on_read
            self.returncode = 0
            self.waited = False

        @property
        def stdout(self):
            for line in self._lines:
                if self._on_read:
                    self._on_read()
                yield line

        def wait(self):
            self.waited = True
            return self.returncode

    # Case 1: app.running_proc is cleared to None mid-stream
    app = SimpleNamespace(
        running_proc=None,
        pause_requested=False,
        last_stop_status=None,
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_percent = lambda *args: None

    proc_cleared = FakeProc(
        ["line 1\n"],
        on_read=lambda: setattr(app, "running_proc", None),
    )
    monkeypatch.setattr(gui.subprocess, "Popen", lambda *args, **kwargs: proc_cleared)

    ok, _ = gui.TranslatorApp._run_process(app, ["py", "make_book.py"], str(a))
    assert ok is True
    assert proc_cleared.waited is True
    assert app.running_proc is None

    # Case 2: app.running_proc is replaced by another proc mid-stream -> finally preserves it
    other_proc = object()
    proc_replaced = FakeProc(
        ["line 1\n"],
        on_read=lambda: setattr(app, "running_proc", other_proc),
    )
    monkeypatch.setattr(gui.subprocess, "Popen", lambda *args, **kwargs: proc_replaced)

    ok, _ = gui.TranslatorApp._run_process(app, ["py", "make_book.py"], str(a))
    assert ok is True
    assert proc_replaced.waited is True
    assert app.running_proc is other_proc

    # Case 3: normal completion clears app.running_proc
    app.running_proc = None
    proc_normal = FakeProc(["line 1\n"])
    monkeypatch.setattr(gui.subprocess, "Popen", lambda *args, **kwargs: proc_normal)

    ok, _ = gui.TranslatorApp._run_process(app, ["py", "make_book.py"], str(a))
    assert ok is True
    assert proc_normal.waited is True
    assert app.running_proc is None


def test_on_close_prompts_and_terminates_active_sample_without_pause_requested(
    monkeypatch,
):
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
        sample_running=True,
        pause_requested=False,
        running_proc=FakeProc(),
        book_queue=[{"path": "a.pdf"}],
        completed_books=[],
        destroy=lambda: destroyed.append(True),
    )

    # Declining the prompt keeps the window open and leaves the sample running
    gui.TranslatorApp.on_close(app)
    assert len(prompts) == 1
    assert terminated == []
    assert app.pause_requested is False
    assert saved_queue == []
    assert saved_completed == []
    assert destroyed == []

    # Confirming terminates the sample subprocess without setting pause_requested
    answer["value"] = True
    gui.TranslatorApp.on_close(app)
    assert len(prompts) == 2
    assert terminated == [True]
    assert app.pause_requested is False
    assert len(saved_queue) == 1
    assert len(saved_completed) == 1
    assert destroyed == [True]


def test_missing_epub_sets_persistent_note_and_retry_clears_it(
    tmp_path, pdfs, monkeypatch
):
    a, _ = pdfs
    app = _app(tmp_path, a, CONVERT, (True, str(a.with_name("nao existe.epub"))))
    gui.TranslatorApp._run_queue(app)
    _drain(app, monkeypatch)

    item = app.book_queue[0]
    assert item["status"] == gui.STATUS_ERRO
    assert item["note"] == "Nenhum EPUB gerado após conversão"
    assert gui.queue_item_label(item) == "Nenhum EPUB gerado após conversão"

    state = tmp_path / "queue.json"
    gui.save_queue_state(app.book_queue, str(state))
    loaded = gui.load_saved_queue(str(state))
    assert loaded[0]["note"] == "Nenhum EPUB gerado após conversão"
    assert gui.queue_item_label(loaded[0]) == "Nenhum EPUB gerado após conversão"

    saved, started = _patch_start_queue_side_effects(monkeypatch)
    retry_app = _start_queue_app(loaded, api_key="")
    gui.TranslatorApp._begin_queue_execution(retry_app)
    assert loaded[0]["status"] == gui.STATUS_PENDENTE
    assert "note" not in loaded[0]
    assert len(saved) == 1 and len(started) == 1


def test_run_sample_keeps_sample_running_until_drain_and_blocks_overlap(
    pdfs, monkeypatch
):
    import threading
    import time

    a, _ = pdfs
    worker_threads = []
    orig_thread = threading.Thread

    def capture_thread(*args, **kwargs):
        t = orig_thread(*args, **kwargs)
        worker_threads.append(t)
        return t

    monkeypatch.setattr(gui.threading, "Thread", capture_thread)
    monkeypatch.setattr(job, "pdf_page_count", lambda _p: 2)
    monkeypatch.setattr(gui, "run_pdf_preflight", lambda *a, **k: job.PreflightReport())
    infos = []
    errors = []
    monkeypatch.setattr(
        gui.messagebox, "showinfo", lambda *args, **kw: infos.append(args)
    )
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda *args, **kw: errors.append(args)
    )

    busy_calls = []
    dialog = SimpleNamespace(
        winfo_exists=lambda: True,
        set_busy=lambda busy, text="": busy_calls.append((busy, text)),
    )
    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        sample_running=False,
        _pdf_epub_dialog=dialog,
        progress_lbl=_FakeWidget(),
        log_queue=Queue(),
        _append_log_text=lambda _text: None,
        winfo_exists=lambda: False,
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._run_process = lambda *args, **kwargs: (False, None)

    gui.TranslatorApp.run_sample(
        app, str(a), job.PdfEpubSettings(mode=job.MODE_SAMPLE, pages="")
    )
    assert len(worker_threads) == 1
    worker_threads[0].join(timeout=3)
    assert not worker_threads[0].is_alive()

    # Worker has exited, but sample_running remains True until main-thread drain
    assert app.sample_running is True
    # Overlapping sample attempt is blocked
    gui.TranslatorApp.run_sample(
        app, str(a), job.PdfEpubSettings(mode=job.MODE_SAMPLE, pages="")
    )
    assert len(worker_threads) == 1
    assert len(infos) == 1

    # Main-thread drain clears sample_running via _finish_sample_ui
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline and app.log_queue.empty():
        time.sleep(0.01)
    gui.TranslatorApp._drain_log_queue(app)
    assert app.sample_running is False
    assert busy_calls[-1] == (False, "")
    assert len(errors) == 1


def test_run_sample_queues_fallback_error_on_unexpected_worker_exit(pdfs, monkeypatch):
    import threading

    a, _ = pdfs
    worker_threads = []
    orig_thread = threading.Thread

    def capture_thread(*args, **kwargs):
        t = orig_thread(*args, **kwargs)
        worker_threads.append(t)
        return t

    def abort_worker(_path):
        raise SystemExit(1)

    errors = []
    monkeypatch.setattr(threading, "excepthook", lambda _args: None)
    monkeypatch.setattr(gui.threading, "Thread", capture_thread)
    monkeypatch.setattr(job, "pdf_page_count", abort_worker)
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda *args, **kw: errors.append(args)
    )

    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        sample_running=False,
        _pdf_epub_dialog=None,
        progress_lbl=_FakeWidget(),
        log_queue=Queue(),
        _append_log_text=lambda _text: None,
        winfo_exists=lambda: False,
    )
    app.log = lambda text: app.log_queue.put(("log", text))

    gui.TranslatorApp.run_sample(
        app, str(a), job.PdfEpubSettings(mode=job.MODE_SAMPLE, pages="")
    )
    worker_threads[0].join(timeout=3)

    assert app.sample_running is True
    gui.TranslatorApp._drain_log_queue(app)
    assert app.sample_running is False
    assert len(errors) == 1
    assert "inesperadamente" in errors[0][1].lower()


@pytest.mark.parametrize("status", [gui.STATUS_ERRO, gui.STATUS_CANCELADO])
def test_collect_pdf_epub_parsers_defaults_to_runnable_retry_items(
    pdfs, monkeypatch, status
):
    a, _ = pdfs
    monkeypatch.setenv("DATALAB_API_KEY", "dl-secret")
    asked = []
    monkeypatch.setattr(
        gui.messagebox, "askyesno", lambda t, m: asked.append(t) or True
    )
    item = {
        "path": str(a),
        "status": status,
        "pdf_epub": job.PdfEpubSettings(
            mode=job.MODE_CONVERT, parser=job.PARSER_DATALAB
        ).to_dict(),
    }
    app = _confirm_app(item)

    parsers = gui.TranslatorApp._collect_pdf_epub_parsers(app)

    assert parsers == {job.PARSER_DATALAB}
    assert app._datalab_ok == {str(a)}
    assert len(asked) == 1 and "Datalab" in asked[0]


def test_run_pdf_preflight_popen_tracks_process_and_cancels(monkeypatch):
    import subprocess
    import threading

    seen = {"procs": [], "terminated": False, "kwargs": None}
    started = threading.Event()
    cancel_event = threading.Event()

    class FakePopen:
        def __init__(self, argv, **kwargs):
            seen["argv"] = argv
            seen["kwargs"] = kwargs
            self._alive = True
            started.set()

        def poll(self):
            return None if self._alive else -15

        def terminate(self):
            seen["terminated"] = True
            self._alive = False

        def kill(self):
            self._alive = False

        def communicate(self, timeout=None):
            if self._alive:
                raise subprocess.TimeoutExpired(seen["argv"], timeout or 0.1)
            return ("", "")

    monkeypatch.setattr(gui.subprocess, "Popen", FakePopen)

    result_holder = {}

    def worker():
        result_holder["report"] = gui.run_pdf_preflight(
            "py",
            "docling",
            cancel_event=cancel_event,
            on_process=lambda p: seen["procs"].append(p),
        )

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    assert started.wait(timeout=2)
    cancel_event.set()
    t.join(timeout=2)
    assert not t.is_alive()
    assert result_holder["report"] is None
    assert seen["terminated"] is True
    assert seen["kwargs"]["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert len(seen["procs"]) == 2
    assert seen["procs"][0] is not None and seen["procs"][1] is None


def test_pdf_epub_dialog_modeless_layout_shortcuts_and_ocr_coupling(pdfs, monkeypatch):
    a, _ = pdfs
    saved = []
    refreshed = []
    monkeypatch.setattr(gui, "save_queue_state", lambda q: saved.append(list(q)))
    monkeypatch.setattr(job, "pdf_page_count", lambda _p: 10)

    try:
        root = gui.tk.Tk()
    except gui.tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    root.tk.call("tk", "scaling", 96.0 / 72.0)
    root.withdraw()
    try:
        item = {"path": str(a), "status": gui.STATUS_PENDENTE}
        root.book_queue = [item]
        root._refresh_queue_view = lambda: refreshed.append(True)
        root.sample_running = False
        root._pdf_epub_dialog = None

        dlg = gui.PdfEpubDialog(root, item)
        root._pdf_epub_dialog = dlg
        dlg.update_idletasks()

        # Modeless and transient
        assert dlg.grab_current() is None
        assert bool(dlg.transient())
        assert tuple(bool(x) for x in dlg.resizable()) == (True, False)

        # Fits within 700x580 minimum window bounds
        assert dlg.winfo_reqwidth() <= 700
        assert dlg.winfo_reqheight() <= 580
        min_w, min_h = dlg.minsize()
        assert min_w <= 700 and min_h <= 580

        # Stacked wrapped hints and Cancel button
        assert int(dlg.pages_hint_lbl.cget("wraplength")) >= 200
        assert int(dlg.src_lang_hint_lbl.cget("wraplength")) >= 200
        assert dlg.btn_cancel.cget("text") == "Cancelar"
        assert dlg.btn_cancel not in dlg._action_buttons

        # OCR coupling: disabled by default under Docling until Ativar OCR is checked
        assert str(dlg.ocr_check.cget("state")) == "normal"
        assert str(dlg.ocr_lang_entry.cget("state")) == "disabled"
        dlg.ocr_var.set(True)
        assert str(dlg.ocr_lang_entry.cget("state")) == "normal"
        dlg.ocr_var.set(False)
        assert str(dlg.ocr_lang_entry.cget("state")) == "disabled"

        # Datalab disables both
        dlg.ocr_var.set(True)
        dlg.ocr_lang_var.set("por")
        dlg.parser_var.set(job.PARSER_DATALAB)
        assert dlg.ocr_var.get() is False
        assert dlg.ocr_lang_var.get() == ""
        assert str(dlg.ocr_check.cget("state")) == "disabled"
        assert str(dlg.ocr_lang_entry.cget("state")) == "disabled"

        # Switching back to Docling keeps ocr_lang_entry disabled until OCR toggled on
        dlg.parser_var.set(job.PARSER_DOCLING)
        assert str(dlg.ocr_check.cget("state")) == "normal"
        assert str(dlg.ocr_lang_entry.cget("state")) == "disabled"

        # Escape / Cancel on modified idle dialog prompts before closing
        ask_calls = []
        discard_answer = [False]
        monkeypatch.setattr(
            gui.messagebox,
            "askyesno",
            lambda title, msg, **kw: (
                ask_calls.append((title, msg, kw)),
                discard_answer[0],
            )[1],
        )
        dlg.pages_var.set("1-2")
        dlg._on_close()
        assert dlg.winfo_exists()
        assert len(ask_calls) == 1
        assert ask_calls[0][2].get("default") == gui.messagebox.NO
        assert ask_calls[0][2].get("parent") is dlg
        assert "pdf_epub" not in item
        assert saved == []

        discard_answer[0] = True
        dlg._on_close()
        assert not dlg.winfo_exists()
        assert "pdf_epub" not in item
        assert saved == []

        # Re-open and press Return -> saves settings to item["pdf_epub"]
        dlg2 = gui.PdfEpubDialog(root, item)
        dlg2.pages_var.set("1-2")
        dlg2._on_return()
        assert not dlg2.winfo_exists()
        assert item["pdf_epub"]["pages"] == "1-2"
        assert len(saved) == 1
        assert refreshed == [True]
    finally:
        root.destroy()


def test_pdf_epub_dialog_cancel_preflight_suppresses_late_callback(monkeypatch):
    import threading

    started = threading.Event()
    release = threading.Event()
    shown = []
    terminated = []

    class FakeProc:
        def poll(self):
            return None

        def terminate(self):
            terminated.append(True)

    fake_proc = FakeProc()

    def fake_preflight(py, parser, *, cancel_event=None, on_process=None):
        if on_process is not None:
            on_process(fake_proc)
        started.set()
        release.wait(timeout=3)
        # Simulate a late report returned even after cancellation
        return job.PreflightReport(notes=["Stale report"])

    monkeypatch.setattr(gui, "run_pdf_preflight", fake_preflight)
    monkeypatch.setattr(
        gui.messagebox, "showinfo", lambda t, m, parent=None: shown.append(m)
    )

    btn = _FakeWidget()
    cancel_task_btn = _FakeWidget()
    status_lbl = _FakeWidget()
    logs = []
    app = SimpleNamespace(
        sample_running=False,
        log_queue=Queue(),
        log=lambda text: logs.append(text),
        log_text=_FakeText(),
        _append_log_text=lambda text: None,
        winfo_exists=lambda: True,
        after=lambda *args: None,
        _drain_log_queue=lambda: None,
    )
    dlg = SimpleNamespace(
        app=app,
        _busy=False,
        _active_task=None,
        _preflight_cancel_event=None,
        _preflight_proc=None,
        _preflight_token=0,
        parser_var=_FakeVar(job.PARSER_DOCLING),
        _action_buttons=[btn],
        btn_cancel_task=cancel_task_btn,
        status_lbl=status_lbl,
        winfo_exists=lambda: True,
    )
    dlg.set_busy = lambda busy, text="": gui.PdfEpubDialog.set_busy(dlg, busy, text)
    dlg._on_preflight_done = lambda report, token=None: (
        gui.PdfEpubDialog._on_preflight_done(dlg, report, token=token)
    )

    gui.PdfEpubDialog._check(dlg)
    assert started.wait(timeout=3)
    assert dlg._busy is True
    assert cancel_task_btn.config["state"] == gui.tk.NORMAL
    stale_token = dlg._preflight_token

    # Cancel active preflight
    assert gui.PdfEpubDialog._cancel_active_task(dlg) is True
    assert terminated == [True]
    assert dlg._busy is False
    assert btn.config["state"] == gui.tk.NORMAL
    assert cancel_task_btn.config["state"] == gui.tk.DISABLED

    # Release worker and also enqueue a late pdf_preflight_done with the stale token
    release.set()
    app.log_queue.put(
        ("pdf_preflight_done", dlg, job.PreflightReport(notes=["Late"]), stale_token)
    )
    _drain_until_empty(app)
    assert shown == []


def test_cancel_sample_terminates_process_clears_ui_and_suppresses_stale_events(
    pdfs, monkeypatch
):
    import threading

    a, _ = pdfs
    proc_started = threading.Event()
    proc_release = threading.Event()
    terminated = []
    shown_results = []
    shown_errors = []

    class FakeProc:
        def poll(self):
            return None

        def terminate(self):
            terminated.append(True)
            proc_release.set()

    monkeypatch.setattr(job, "pdf_page_count", lambda _p: 2)
    monkeypatch.setattr(gui, "run_pdf_preflight", lambda *a, **k: job.PreflightReport())
    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda *args, **kw: shown_errors.append((args, kw)),
    )
    monkeypatch.setattr(
        gui.messagebox,
        "showwarning",
        lambda *args, **kw: shown_errors.append((args, kw)),
    )

    busy_calls = []
    dialog = SimpleNamespace(
        winfo_exists=lambda: True,
        set_busy=lambda busy, text="": busy_calls.append((busy, text)),
    )
    progress_lbl = _FakeWidget()
    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        sample_running=False,
        _sample_cancel_event=None,
        _sample_preflight_proc=None,
        _sample_token=0,
        running_proc=None,
        _pdf_epub_dialog=dialog,
        progress_lbl=progress_lbl,
        log_queue=Queue(),
        _append_log_text=lambda _text: None,
        _show_sample_result=lambda src, summ: shown_results.append((src, summ)),
        winfo_exists=lambda: False,
    )
    app.log = lambda text: app.log_queue.put(("log", text))

    def fake_run_process(cmd, book_path, env=None, line_hook=None):
        app.running_proc = FakeProc()
        proc_started.set()
        proc_release.wait(timeout=3)
        app.running_proc = None
        return False, None

    app._run_process = fake_run_process

    gui.TranslatorApp.run_sample(
        app, str(a), job.PdfEpubSettings(mode=job.MODE_SAMPLE, pages="1-2")
    )
    assert proc_started.wait(timeout=3)
    stale_token = app._sample_token
    assert app.sample_running is True

    # Cancel active sample
    assert gui.TranslatorApp.cancel_sample(app) is True
    assert terminated == [True]
    assert app.sample_running is False
    assert busy_calls[-1] == (False, "")
    assert progress_lbl.config["text"] == ""

    # Late stale events must be ignored
    app.log_queue.put(("progress_label", "Stale label", stale_token))
    app.log_queue.put(("sample_done", "/tmp/source.md", {}, stale_token))
    app.log_queue.put(("sample_error", "Amostra", "Stale error", "error", stale_token))
    gui.TranslatorApp._drain_log_queue(app)

    assert progress_lbl.config["text"] == ""
    assert shown_results == []
    assert shown_errors == []


def test_sample_error_and_result_messageboxes_parent_to_dialog_or_app(monkeypatch):
    calls = []

    monkeypatch.setattr(
        gui.messagebox,
        "showerror",
        lambda title, msg, parent=None: calls.append(("error", title, parent)),
    )
    monkeypatch.setattr(
        gui.messagebox,
        "showwarning",
        lambda title, msg, parent=None: calls.append(("warning", title, parent)),
    )
    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda title, msg, parent=None: calls.append(("askyesno", title, parent))
        or True,
    )
    monkeypatch.setattr(
        gui.os,
        "startfile",
        lambda _p: (_ for _ in ()).throw(OSError("no viewer")),
        raising=False,
    )

    dialog = SimpleNamespace(winfo_exists=lambda: True)
    app = SimpleNamespace(
        _pdf_epub_dialog=dialog,
        log=lambda _text: None,
    )

    gui.TranslatorApp._show_sample_error(app, "Amostra", "erro", level="error")
    gui.TranslatorApp._show_sample_error(app, "Req", "aviso", level="warning")
    gui.TranslatorApp._show_sample_result(app, "/tmp/source.md", {"pages": "1-2"})

    assert [c[2] for c in calls] == [dialog, dialog, dialog, dialog]

    # When dialog is closed, parent falls back to app
    calls.clear()
    app._pdf_epub_dialog = None
    gui.TranslatorApp._show_sample_error(app, "Amostra", "erro", level="error")
    gui.TranslatorApp._show_sample_result(app, "/tmp/source.md", {"pages": "1-2"})
    assert [c[2] for c in calls] == [app, app, app]


def test_pdf_epub_dialog_on_close_unsaved_changes_unit(monkeypatch):
    prompts = []
    answer = [False]
    destroyed = []

    def _fake_askyesno(title, msg, **kw):
        prompts.append((title, msg, kw))
        return answer[0]

    monkeypatch.setattr(gui.messagebox, "askyesno", _fake_askyesno)

    current = [job.PdfEpubSettings()]
    dlg = SimpleNamespace(
        app=SimpleNamespace(sample_running=False),
        _busy=False,
        _initial_settings=job.PdfEpubSettings(),
        _settings=lambda: current[0],
        destroy=lambda: destroyed.append(True),
    )

    # Unmodified idle dialog closes immediately without prompting
    gui.PdfEpubDialog._on_close(dlg)
    assert prompts == []
    assert len(destroyed) == 1

    # Modified idle dialog prompts with default=NO and stays open when declined
    current[0] = job.PdfEpubSettings(pages="1-2", ocr=True, ocr_lang="por")
    gui.PdfEpubDialog._on_close(dlg)
    assert len(prompts) == 1
    assert prompts[0][0] == "Descartar alterações?"
    assert prompts[0][2].get("default") == gui.messagebox.NO
    assert prompts[0][2].get("parent") is dlg
    assert len(destroyed) == 1

    # Confirming discard destroys the dialog
    answer[0] = True
    gui.PdfEpubDialog._on_close(dlg)
    assert len(prompts) == 2
    assert len(destroyed) == 2

    # Active task takes precedence over unsaved changes (only one prompt)
    prompts.clear()
    destroyed.clear()
    dlg._busy = True
    dlg._active_task = "preflight"
    dlg._preflight_cancel_event = None
    dlg._preflight_proc = None
    dlg._preflight_token = 1
    dlg.set_busy = lambda busy, text="": setattr(dlg, "_busy", bool(busy))
    answer[0] = True
    gui.PdfEpubDialog._on_close(dlg)
    assert len(prompts) == 1
    assert prompts[0][0] == "Operacao em andamento"
    assert len(destroyed) == 1


def test_pdf_epub_dialog_clear_confirms_and_guards_empty_settings_unit(monkeypatch):
    prompts = []
    answer = [False]
    saved = []
    refreshed = []
    destroyed = []

    def _fake_askyesno(title, msg, **kw):
        prompts.append((title, msg, kw))
        return answer[0]

    monkeypatch.setattr(gui.messagebox, "askyesno", _fake_askyesno)
    monkeypatch.setattr(gui, "save_queue_state", lambda q: saved.append(list(q)))

    # 1. No saved pdf_epub -> no-op, no prompt, no queue save, no destroy
    item_empty = {"path": "/tmp/a.pdf", "status": gui.STATUS_PENDENTE}
    app = SimpleNamespace(
        book_queue=[item_empty],
        _refresh_queue_view=lambda: refreshed.append(True),
    )
    dlg_empty = SimpleNamespace(
        app=app,
        item=item_empty,
        destroy=lambda: destroyed.append(True),
    )
    gui.PdfEpubDialog._clear(dlg_empty)
    assert prompts == []
    assert saved == []
    assert refreshed == []
    assert destroyed == []

    # 2. Saved pdf_epub + declined -> prompts with default=NO and keeps settings intact
    saved_dict = job.PdfEpubSettings(pages="1-3").to_dict()
    item_saved = {
        "path": "/tmp/a.pdf",
        "status": gui.STATUS_PENDENTE,
        "pdf_epub": dict(saved_dict),
    }
    app.book_queue = [item_saved]
    dlg_saved = SimpleNamespace(
        app=app,
        item=item_saved,
        destroy=lambda: destroyed.append(True),
    )
    gui.PdfEpubDialog._clear(dlg_saved)
    assert len(prompts) == 1
    assert prompts[0][0] == "Remover ficha?"
    assert prompts[0][2].get("default") == gui.messagebox.NO
    assert prompts[0][2].get("parent") is dlg_saved
    assert item_saved["pdf_epub"] == saved_dict
    assert saved == []
    assert refreshed == []
    assert destroyed == []

    # 3. Saved pdf_epub + confirmed -> removes pdf_epub, saves, refreshes, destroys
    answer[0] = True
    gui.PdfEpubDialog._clear(dlg_saved)
    assert len(prompts) == 2
    assert "pdf_epub" not in item_saved
    assert len(saved) == 1
    assert refreshed == [True]
    assert destroyed == [True]
