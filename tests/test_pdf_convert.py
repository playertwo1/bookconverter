"""PDF -> EPUB without translating, the 2-page sample and the Datalab gate.

Adapters are fakes: no docling, no Pandoc, no provider. What is counted is
the contract -- which stages run, which never do, and what is left on disk.
"""

import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from pdf_synth import DIGITAL, SCAN, LlmCounter, make_pdf, text_layer  # noqa: E402

from book_maker import pdf_epub_job as job  # noqa: E402
from book_maker.pipeline import (
    epub_export,
    pdf_convert,
    to_epub,
    translate,
)  # noqa: E402
from book_maker.pipeline.bundle import Bundle, sha256_text  # noqa: E402
from book_maker.pipeline.errors import PipelineError  # noqa: E402

SOURCE = "# Title\n\nProse of the book.\n\n## Part\n\nMore prose.\n"


@pytest.fixture
def pdf(tmp_path):
    folder = tmp_path / "Livros e Anotações"
    folder.mkdir()
    return make_pdf(folder / "Introdução à Física.pdf", (DIGITAL, DIGITAL, DIGITAL))


@pytest.fixture(autouse=True)
def no_pandoc_lookup(monkeypatch):
    monkeypatch.setattr(pdf_convert, "_pandoc", lambda explicit=None: "pandoc")


@pytest.fixture
def llm(monkeypatch):
    """Anything that could reach a model is replaced by a counter that refuses."""
    counter = LlmCounter()
    monkeypatch.setattr(translate, "translate_bundle", counter)
    monkeypatch.setattr(to_epub, "translate_bundle", counter)
    return counter


def fakes(recorder, *, fail=None, interrupt=False, text=SOURCE):
    def prepare_stage(bundle, source, *, pandoc, pages=None, parser="docling", **kw):
        recorder.append(("prepare", parser, pages, kw.get("ocr"), "structure" in kw))
        bundle.source.write_text(text, encoding="utf-8")
        bundle.update_manifest(
            source={"working_sha256": sha256_text(text)},
            stages={"extract": {"status": "completed"}},
        )

    def figure_stage(bundle, source, policy):
        recorder.append(("figures",))

    def export_stage(bundle, *, pandoc, language=None):
        recorder.append(("export", language, bundle.source.read_text(encoding="utf-8")))
        if interrupt:
            raise KeyboardInterrupt
        if fail:
            raise PipelineError(fail, stage="convert")
        bundle.converted_epub.write_bytes(b"PK-fake-epub")
        return bundle.converted_epub

    return dict(
        prepare_stage=prepare_stage,
        figure_stage=figure_stage,
        export_stage=export_stage,
    )


# ---------------------------------------------------------------- sample
class TestSample:
    def test_two_page_sample_is_local_separate_and_asks_no_model(self, pdf, llm):
        seen = []
        bundle, summary = pdf_convert.sample_pdf(
            pdf,
            text_layer=text_layer,
            prepare_stage=lambda b, s, **kw: (
                seen.append(kw["pages"]),
                b.source.write_text(SOURCE, encoding="utf-8"),
            ),
        )
        assert seen == ["1-2"]  # the real page numbers, 2 at most
        assert bundle.root != pdf_convert.book_bundle_path(pdf)
        assert bundle.root.name.endswith("_amostra-1-2_book")
        assert summary["headings"] == 2 and summary["pages"] == "1-2"
        assert llm.calls == 0
        # nothing final was made beside the PDF or in the bundle
        assert not pdf_convert.converted_epub_path(pdf).exists()
        assert not bundle.converted_epub.exists() and not bundle.epub.exists()
        manifest = bundle.read_manifest()
        assert manifest["sample"] == {"pages": "1-2", "final": False}

    def test_one_page_pdf_samples_one_page(self, tmp_path, llm):
        one = make_pdf(tmp_path / "um.pdf", (DIGITAL,))
        seen = []
        pdf_convert.sample_pdf(
            one,
            text_layer=text_layer,
            prepare_stage=lambda b, s, **kw: (
                seen.append(kw["pages"]),
                b.source.write_text(SOURCE, encoding="utf-8"),
            ),
        )
        assert seen == ["1"]

    def test_selected_pages_and_the_limit_of_two(self, pdf):
        def prepare_stage(b, s, **kw):
            b.source.write_text(SOURCE, encoding="utf-8")

        pdf_convert.sample_pdf(
            pdf, "3", text_layer=text_layer, prepare_stage=prepare_stage
        )
        with pytest.raises(PipelineError, match="at most 2"):
            pdf_convert.sample_pdf(
                pdf, "1-3", text_layer=text_layer, prepare_stage=prepare_stage
            )

    def test_sample_never_uses_datalab(self, pdf):
        with pytest.raises(PipelineError, match="local engine"):
            pdf_convert.sample_pdf(
                pdf, parser="datalab", prepare_stage=lambda *a, **k: 1 / 0
            )

    def test_scanned_page_is_named_and_ocr_is_offered(self, tmp_path):
        mixed = make_pdf(tmp_path / "misto.pdf", (DIGITAL, SCAN))
        bundle, summary = pdf_convert.sample_pdf(
            mixed,
            text_layer=text_layer,
            prepare_stage=lambda b, s, **kw: b.source.write_text(
                SOURCE, encoding="utf-8"
            ),
        )
        assert summary["pages_without_text"] == [2]
        assert "Ativar OCR" in summary["alerts"][0]

    def test_sample_with_ocr_does_not_flag_scans(self, tmp_path):
        scan = make_pdf(tmp_path / "scan.pdf", (SCAN, SCAN))
        _, summary = pdf_convert.sample_pdf(
            scan,
            ocr=True,
            ocr_lang="en",
            text_layer=text_layer,
            prepare_stage=lambda b, s, **kw: b.source.write_text(
                SOURCE, encoding="utf-8"
            ),
        )
        assert summary["pages_without_text"] == []


# --------------------------------------------------------------- convert
class TestConvert:
    def test_convert_makes_the_book_without_key_or_llm(self, pdf, llm):
        rec = []
        out = pdf_convert.convert_pdf(
            pdf, language="en", environ={}, text_layer=text_layer, **fakes(rec)
        )
        assert out == pdf.parent / "Introdução à Física_converted.epub"
        assert out.read_bytes() == b"PK-fake-epub"
        assert (
            "prepare",
            "docling",
            None,
            False,
            False,
        ) in rec  # no structure/LLM pass
        assert [r[0] for r in rec] == ["prepare", "figures", "export"]
        assert rec[-1][1] == "en"  # the original language, untouched
        assert llm.calls == 0
        # the bilingual names were never produced
        assert not list(pdf.parent.glob("*_bilingual*"))

    def test_the_translation_stage_is_not_marked_or_filled(self, pdf):
        pdf_convert.convert_pdf(
            pdf,
            environ={},
            text_layer=text_layer,
            **fakes([]),
        )
        bundle = Bundle(pdf_convert.book_bundle_path(pdf))
        assert not bundle.bilingual_markdown.exists()
        manifest = bundle.read_manifest()
        assert "translate" not in manifest["stages"]
        assert "translation" not in manifest

    def test_real_export_marks_convert_not_translate(self, pdf, monkeypatch):
        bundle = Bundle(pdf_convert.book_bundle_path(pdf)).create()
        bundle.source.write_text(SOURCE, encoding="utf-8")
        report = type(
            "R",
            (),
            dict(
                images=[],
                outline=[],
                top_level_headings=1,
                second_level_headings=1,
                raise_if_problems=lambda s, st: None,
                preserved_lines=lambda s: [],
            ),
        )()
        monkeypatch.setattr(epub_export, "find_pandoc", lambda e=None: "pandoc")
        monkeypatch.setattr(epub_export, "inspect", lambda *a, **k: report)
        monkeypatch.setattr(epub_export, "pandoc_version", lambda e: "pandoc 3.2")
        monkeypatch.setattr(epub_export, "validate_epub", lambda *a, **k: None)
        seen = {}

        def run_tool(argv, stdin_text=None):
            seen["argv"] = argv
            Path(argv[argv.index("-o") + 1]).write_bytes(b"PK-epub")
            return type("P", (), dict(stderr="", stdout=""))()

        monkeypatch.setattr(epub_export, "run_tool", run_tool)
        built = epub_export.export_converted_epub(bundle, language="fr")
        assert built == bundle.converted_epub and built.read_bytes() == b"PK-epub"
        assert "lang=fr" in seen["argv"]
        assert str(bundle.source) in seen["argv"]  # packaged from source.md itself
        manifest = bundle.read_manifest()
        assert manifest["outputs"]["converted_epub"]["translated"] is False
        assert manifest["stages"]["convert"]["status"] == "completed"
        assert (
            "translate" not in manifest["stages"] and "epub" not in manifest["outputs"]
        )
        assert bundle.source.read_text(encoding="utf-8") == SOURCE

    def test_failed_export_keeps_the_book_that_was_there(self, pdf, monkeypatch):
        existing = pdf_convert.converted_epub_path(pdf)
        existing.write_bytes(b"GOOD-BOOK")
        bundle = Bundle(pdf_convert.book_bundle_path(pdf)).create()
        bundle.source.write_text(SOURCE, encoding="utf-8")
        bundle.converted_epub.write_bytes(b"GOOD-BUNDLE-BOOK")
        monkeypatch.setattr(epub_export, "find_pandoc", lambda e=None: "pandoc")
        report = type(
            "R",
            (),
            dict(
                images=[],
                outline=[],
                top_level_headings=1,
                second_level_headings=0,
                raise_if_problems=lambda s, st: None,
                preserved_lines=lambda s: [],
            ),
        )()
        monkeypatch.setattr(epub_export, "inspect", lambda *a, **k: report)

        def run_tool(argv, stdin_text=None):
            Path(argv[argv.index("-o") + 1]).write_bytes(b"half")
            return type(
                "P", (), dict(stderr="Could not fetch resource a.png", stdout="")
            )()

        monkeypatch.setattr(epub_export, "run_tool", run_tool)
        with pytest.raises(PipelineError, match="could not read a resource"):
            epub_export.export_converted_epub(bundle)
        assert existing.read_bytes() == b"GOOD-BOOK"
        assert bundle.converted_epub.read_bytes() == b"GOOD-BUNDLE-BOOK"
        assert not list(bundle.work.glob("*.part"))

    def test_export_error_leaves_the_old_output_and_creates_no_book(self, pdf):
        existing = pdf_convert.converted_epub_path(pdf)
        existing.write_bytes(b"GOOD-BOOK")
        with pytest.raises(PipelineError):
            pdf_convert.convert_pdf(
                pdf, environ={}, text_layer=text_layer, **fakes([], fail="boom")
            )
        assert existing.read_bytes() == b"GOOD-BOOK"
        assert pdf.exists()  # the source PDF and the bundle stay
        assert pdf_convert.book_bundle_path(pdf).is_dir()

    def test_cancel_creates_no_final_book(self, pdf):
        with pytest.raises(KeyboardInterrupt):
            pdf_convert.convert_pdf(
                pdf, environ={}, text_layer=text_layer, **fakes([], interrupt=True)
            )
        assert not pdf_convert.converted_epub_path(pdf).exists()
        assert not list(pdf.parent.glob("*.part"))

    def test_main_reports_cancel_without_a_book(self, pdf, monkeypatch, capsys):
        def interrupted(*a, **k):
            raise KeyboardInterrupt

        monkeypatch.setattr(pdf_convert, "convert_pdf", interrupted)
        code = pdf_convert.main(["--book_name", str(pdf), "--mode", "convert"])
        assert code == 130
        assert job.SAVED_PREFIX not in capsys.readouterr().out

    def test_publish_copy_failure_is_a_pipeline_error_and_leaves_no_partial(
        self, tmp_path
    ):
        built = tmp_path / "b.epub"
        built.write_bytes(b"x")
        blocker = tmp_path / "file"
        blocker.write_bytes(b"")
        with pytest.raises(PipelineError, match="could not save"):
            pdf_convert.publish_copy(built, blocker / "out.epub")
        assert sorted(p.name for p in tmp_path.iterdir()) == ["b.epub", "file"]

    def test_scanned_pages_without_ocr_do_not_make_an_incomplete_book(self, tmp_path):
        mixed = make_pdf(tmp_path / "misto.pdf", (DIGITAL, SCAN, DIGITAL))
        rec = []
        with pytest.raises(PipelineError, match=r"Page\(s\) 2 .*OCR"):
            pdf_convert.convert_pdf(
                mixed, environ={}, text_layer=text_layer, **fakes(rec)
            )
        assert rec == []  # nothing was extracted
        out = pdf_convert.convert_pdf(
            mixed,
            ocr=True,
            ocr_lang="en",
            environ={},
            text_layer=text_layer,
            **fakes(rec),
        )
        assert out.name == "misto_converted.epub"
        assert ("prepare", "docling", None, True, False) in rec

    def test_scan_only_pdf_with_ocr(self, tmp_path):
        scan = make_pdf(tmp_path / "scan.pdf", (SCAN, SCAN))
        out = pdf_convert.convert_pdf(
            scan, ocr=True, environ={}, text_layer=text_layer, **fakes([])
        )
        assert out.is_file()

    def test_output_dir_delivers_there_and_nowhere_else(self, pdf, tmp_path):
        target = tmp_path / "entrega"
        out = pdf_convert.convert_pdf(
            pdf, environ={}, text_layer=text_layer, output_dir=target, **fakes([])
        )
        assert out.parent == target


# ---------------------------------------------------------------- datalab
class TestDatalabGate:
    def test_blocked_without_confirmation_and_sends_nothing(self, pdf):
        rec = []
        with pytest.raises(PipelineError, match="--confirm-datalab"):
            pdf_convert.convert_pdf(
                pdf, parser="datalab", environ={"DATALAB_API_KEY": "k"}, **fakes(rec)
            )
        assert rec == []

    def test_blocked_without_a_key(self, pdf):
        rec = []
        with pytest.raises(PipelineError, match="DATALAB_API_KEY"):
            pdf_convert.convert_pdf(
                pdf, parser="datalab", confirm_datalab=True, environ={}, **fakes(rec)
            )
        assert rec == []

    def test_confirmed_with_key_runs_once_and_is_never_a_fallback(self, pdf):
        rec = []
        pdf_convert.convert_pdf(
            pdf,
            parser="datalab",
            confirm_datalab=True,
            environ={"DATALAB_API_KEY": "k"},
            **fakes(rec),
        )
        assert [r for r in rec if r[0] == "prepare"] == [
            ("prepare", "datalab", None, False, False)
        ]

    def test_local_run_never_switches_to_datalab(self, pdf):
        """A docling failure is a failure: the hosted engine is not tried."""
        calls = []

        def prepare_stage(bundle, source, **kw):
            calls.append(kw.get("parser", "docling"))
            raise PipelineError("docling models missing", stage="extract")

        with pytest.raises(PipelineError):
            pdf_convert.convert_pdf(
                pdf,
                environ={"DATALAB_API_KEY": "k"},
                text_layer=text_layer,
                prepare_stage=prepare_stage,
                figure_stage=lambda *a: None,
                export_stage=lambda *a, **k: 1 / 0,
            )
        assert calls == ["docling"]

    def test_docling_only_flags_are_refused_with_datalab(self, pdf):
        with pytest.raises(PipelineError, match="--pdf-ocr"):
            pdf_convert.convert_pdf(
                pdf,
                parser="datalab",
                ocr=True,
                confirm_datalab=True,
                environ={"DATALAB_API_KEY": "k"},
                **fakes([]),
            )


# ------------------------------------------------------- edited source.md
class TestEditedSource:
    def _bundle_with_edit(self, pdf):
        from book_maker.pipeline.bundle import sha256_file

        bundle = Bundle(pdf_convert.book_bundle_path(pdf)).create()
        original = "# Original\n"
        bundle.source.write_text("# Edited by hand\n\nMine.\n", encoding="utf-8")
        bundle.write_manifest(
            {
                "schema_version": 1,
                "stages": {"extract": {"status": "completed"}},
                "source": {
                    "origin_sha256": sha256_file(pdf),
                    "working_sha256": sha256_text(original),
                },
                # extracted without OCR; this run asks for OCR: a re-extraction
                "extraction": {"provider": "docling", "ocr": False},
                "limitations": [],
            }
        )
        return bundle

    def test_a_reextraction_never_overwrites_the_edited_source(self, pdf, capsys):
        bundle = self._bundle_with_edit(pdf)
        before = bundle.source.read_bytes()
        with pytest.raises(PipelineError, match="edited after extraction"):
            pdf_convert.convert_pdf(
                pdf,
                ocr=True,
                ocr_lang="en",
                environ={},
                text_layer=text_layer,
                figure_stage=lambda *a: None,
                export_stage=lambda *a, **k: 1 / 0,
            )
        assert bundle.source.read_bytes() == before
        assert job.SOURCE_EDITED_PREFIX in capsys.readouterr().out

    def test_keep_edited_source_packages_the_edit_without_extracting(self, pdf):
        bundle = self._bundle_with_edit(pdf)
        rec = []
        pdf_convert.convert_pdf(pdf, keep_edited_source=True, environ={}, **fakes(rec))
        assert [r[0] for r in rec] == ["export"]
        assert "Edited by hand" in rec[0][2]
        assert "Edited by hand" in bundle.source.read_text(encoding="utf-8")

    def test_new_bundle_is_separate_and_leaves_the_edited_one_alone(self, pdf):
        bundle = self._bundle_with_edit(pdf)
        before = bundle.source.read_bytes()
        rec = []
        pdf_convert.convert_pdf(
            pdf, new_bundle=True, environ={}, text_layer=text_layer, **fakes(rec)
        )
        fresh = pdf_convert.book_bundle_path(pdf).with_name(
            pdf_convert.book_bundle_path(pdf).name + "-2"
        )
        assert (
            fresh.is_dir()
            and (fresh / "source.md").read_text(encoding="utf-8") == SOURCE
        )
        assert bundle.source.read_bytes() == before

    def test_keep_edited_without_a_bundle_is_refused(self, pdf):
        with pytest.raises(PipelineError, match="extract the PDF first"):
            pdf_convert.convert_pdf(
                pdf, keep_edited_source=True, environ={}, **fakes([])
            )


# ------------------------------------------------- sample vs. final book
def test_sample_and_book_never_share_a_bundle_or_a_file(pdf):
    pages_bundle = to_epub.bundle_path(pdf, "1-2")  # a --pages run of the old route
    assert pdf_convert.sample_bundle_path(pdf, "1-2") != pages_bundle
    assert pdf_convert.sample_bundle_path(pdf, "1-2") != pdf_convert.book_bundle_path(
        pdf
    )
    pdf_convert.sample_pdf(
        pdf,
        text_layer=text_layer,
        prepare_stage=lambda b, s, **kw: b.source.write_text(SOURCE, encoding="utf-8"),
    )
    pdf_convert.convert_pdf(pdf, environ={}, text_layer=text_layer, **fakes([]))
    book = Bundle(pdf_convert.book_bundle_path(pdf))
    sample = Bundle(pdf_convert.sample_bundle_path(pdf, "1-2"))
    assert book.root != sample.root
    assert "sample" not in book.read_manifest()
    assert sample.read_manifest()["sample"]["final"] is False


def test_cli_check_prints_a_json_report(monkeypatch, capsys):
    monkeypatch.setattr(
        job,
        "preflight_pdf_route",
        lambda parser, **kw: job.PreflightReport(
            missing=[job.Missing("Pandoc", "instale")]
        ),
    )
    assert pdf_convert.main(["--check"]) == 0
    data = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert data["missing"][0]["name"] == "Pandoc"


@pytest.mark.skipif(
    shutil.which("pandoc") is None, reason="NOT_RUN: pandoc is not installed"
)
def test_real_pandoc_converts_a_markdown_bundle(tmp_path):  # pragma: no cover
    bundle = Bundle(tmp_path / "b").create()
    bundle.source.write_text(SOURCE, encoding="utf-8")
    built = epub_export.export_converted_epub(bundle, language="en")
    assert built.is_file() and built.stat().st_size > 0
