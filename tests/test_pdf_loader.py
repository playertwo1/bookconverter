import json
import xml.etree.ElementTree as ET
import zipfile

import pytest

fitz = pytest.importorskip("fitz")

from book_maker.loader.pdf_loader import PDFBookLoader  # noqa: E402
from book_maker.run_status import STATUS_INCOMPLETE, status_line  # noqa: E402
from book_maker.translator.base_translator import IncompleteTranslation  # noqa: E402


class DummyModel:
    def __init__(
        self,
        key,
        language,
        api_base=None,
        temperature=1.0,
        source_lang="auto",
        **kwargs,
    ):
        pass

    def translate(self, text):
        return f"<T>{text}"

    def translate_list(self, texts):
        return [f"<T>{t}" for t in texts]


def _make_pdf(path, text):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()


def test_pdf_loader_extracts_and_translates(tmp_path):
    pdf_path = tmp_path / "test.pdf"
    _make_pdf(pdf_path, "Hello world\nThis is a PDF test")

    loader = PDFBookLoader(
        str(pdf_path),
        DummyModel,
        key="",
        resume=False,
        language="en",
        is_test=True,
        test_num=5,
    )

    assert len(loader.origin_book) > 0

    loader.make_bilingual_book()

    out_file = tmp_path / "test_bilingual.txt"
    assert out_file.exists()
    assert out_file.stat().st_size > 0
    # basic content check
    content = out_file.read_text(encoding="utf-8")
    assert "<T>" in content

    # if ebooklib is installed, an EPUB should also be produced
    try:
        import ebooklib
    except Exception:
        ebooklib = None

    if ebooklib is not None:
        epub_file = tmp_path / "test_bilingual.epub"
        assert epub_file.exists()
        assert epub_file.stat().st_size > 0


def test_pdf_loader_propagates_runtime_error_and_emits_status(tmp_path, capsys):
    pdf_path = tmp_path / "err.pdf"
    _make_pdf(pdf_path, "Line 1\nLine 2\nLine 3\nLine 4")

    class FailingModel(DummyModel):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.calls = 0

        def translate(self, text):
            self.calls += 1
            if self.calls == 1:
                return f"TR:\n{text}"
            raise IncompleteTranslation("truncated batch")

    loader = PDFBookLoader(
        str(pdf_path),
        FailingModel,
        key="",
        resume=False,
        language="en",
    )
    loader.batch_size = 2

    with pytest.raises(Exception, match="Something is wrong when translate"):
        loader.make_bilingual_book()

    out = capsys.readouterr().out
    assert status_line(STATUS_INCOMPLETE) in out

    # Progress saved as valid JSON preserving multi-line translations
    bin_path = tmp_path / ".err.temp.bin"
    saved = json.loads(bin_path.read_text(encoding="utf-8"))
    assert saved == ["TR:\nLine 1\nLine 2"]

    # Temp book joins batch lines with newlines (not empty string)
    temp_path = tmp_path / "err_bilingual_temp.txt"
    temp_text = temp_path.read_text(encoding="utf-8")
    assert "Line 1\nLine 2" in temp_text
    assert "Line 3\nLine 4" in temp_text
    assert "Line 1Line 2" not in temp_text


def test_pdf_loader_keyboard_interrupt_saves_and_exits_zero(tmp_path):
    pdf_path = tmp_path / "pause.pdf"
    _make_pdf(pdf_path, "Line 1\nLine 2\nLine 3\nLine 4")

    class InterruptModel(DummyModel):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.calls = 0

        def translate(self, text):
            self.calls += 1
            if self.calls == 1:
                return f"OK:{text}"
            raise KeyboardInterrupt

    loader = PDFBookLoader(
        str(pdf_path),
        InterruptModel,
        key="",
        resume=False,
        language="en",
    )
    loader.batch_size = 2

    with pytest.raises(SystemExit) as exc_info:
        loader.make_bilingual_book()
    assert exc_info.value.code == 0

    bin_path = tmp_path / ".pause.temp.bin"
    assert json.loads(bin_path.read_text(encoding="utf-8")) == ["OK:Line 1\nLine 2"]
    assert (tmp_path / "pause_bilingual_temp.txt").exists()


def test_pdf_loader_resume_preserves_multiline_batches_and_skips_empty(tmp_path):
    pdf_path = tmp_path / "resume.pdf"
    _make_pdf(pdf_path, "Placeholder")

    calls = []

    class RecordingModel(DummyModel):
        def translate(self, text):
            calls.append(text)
            if len(calls) == 2 and not getattr(self, "_allow_second", False):
                raise RuntimeError("boom on batch 2")
            return f"TRANS_START\n{text}\nTRANS_END"

    # First run: batch 0 succeeds, batch 1 is blank (skipped), batch 2 fails
    loader1 = PDFBookLoader(
        str(pdf_path),
        RecordingModel,
        key="",
        resume=False,
        language="en",
    )
    loader1.origin_book = ["A1", "A2", "   ", "", "B1", "B2"]
    loader1.batch_size = 2

    with pytest.raises(Exception, match="Something is wrong when translate"):
        loader1.make_bilingual_book()

    assert calls == ["A1\nA2", "B1\nB2"]
    temp_text = (tmp_path / "resume_bilingual_temp.txt").read_text(encoding="utf-8")
    assert temp_text == "A1\nA2\nTRANS_START\nA1\nA2\nTRANS_END\nB1\nB2"

    # Second run with resume=True: batch 0 comes from JSON checkpoint, batch 2 is translated
    calls.clear()

    class ResumeModel(DummyModel):
        def translate(self, text):
            calls.append(text)
            return f"TRANS_START\n{text}\nTRANS_END"

    loader2 = PDFBookLoader(
        str(pdf_path),
        ResumeModel,
        key="",
        resume=True,
        language="en",
    )
    loader2.origin_book = ["A1", "A2", "   ", "", "B1", "B2"]
    loader2.batch_size = 2
    loader2.make_bilingual_book()

    assert calls == ["B1\nB2"]
    out_text = (tmp_path / "resume_bilingual.txt").read_text(encoding="utf-8")
    assert "A1\nA2\nTRANS_START\nA1\nA2\nTRANS_END" in out_text
    assert "B1\nB2\nTRANS_START\nB1\nB2\nTRANS_END" in out_text


def test_pdf_loader_resume_legacy_plain_lines_fallback(tmp_path):
    pdf_path = tmp_path / "legacy.pdf"
    _make_pdf(pdf_path, "Line 1\nLine 2")
    bin_path = tmp_path / ".legacy.temp.bin"
    bin_path.write_text("Legacy cached batch 0\n", encoding="utf-8")

    loader = PDFBookLoader(
        str(pdf_path),
        DummyModel,
        key="",
        resume=True,
        language="en",
    )
    assert loader.p_to_save == ["Legacy cached batch 0"]


def test_pdf_loader_test_num_limits_by_processed_lines(tmp_path):
    pdf_path = tmp_path / "limit.pdf"
    _make_pdf(pdf_path, "Placeholder")

    calls = []

    class CountingModel(DummyModel):
        def translate(self, text):
            calls.append(text)
            return f"T:{text}"

    loader = PDFBookLoader(
        str(pdf_path),
        CountingModel,
        key="",
        resume=False,
        language="en",
        is_test=True,
        test_num=3,
    )
    loader.origin_book = [f"L{i}" for i in range(10)]
    loader.batch_size = 2
    loader.make_bilingual_book()

    # 2 lines (<=3), then 4 lines (>3) -> stops after 2 batches (4 lines), not 4 batches
    assert len(calls) == 2


def test_pdf_loader_closes_fitz_document_on_success_and_error(tmp_path, monkeypatch):
    pdf_path = tmp_path / "handle.pdf"
    _make_pdf(pdf_path, "Hello")

    events = []

    class FakePage:
        def __init__(self, fail):
            self.fail = fail

        def get_text(self, mode):
            if self.fail:
                raise RuntimeError("page read error")
            return "Hello"

    class FakeDoc:
        def __init__(self, fail):
            self.fail = fail

        def __enter__(self):
            events.append("enter")
            return self

        def __exit__(self, exc_type, exc, tb):
            events.append("exit")
            return False

        def __len__(self):
            return 1

        def __iter__(self):
            return iter([FakePage(self.fail)])

    monkeypatch.setattr(
        "book_maker.loader.pdf_loader.fitz.open", lambda _: FakeDoc(False)
    )
    PDFBookLoader(str(pdf_path), DummyModel, key="", resume=False, language="en")
    assert events == ["enter", "exit"]

    events.clear()
    monkeypatch.setattr(
        "book_maker.loader.pdf_loader.fitz.open", lambda _: FakeDoc(True)
    )
    with pytest.raises(Exception, match="can not load file"):
        PDFBookLoader(str(pdf_path), DummyModel, key="", resume=False, language="en")
    assert events == ["enter", "exit"]


def test_pdf_loader_escapes_xhtml_in_generated_epub(tmp_path):
    pytest.importorskip("ebooklib")
    pdf_path = tmp_path / "escape.pdf"
    _make_pdf(pdf_path, "Placeholder")

    class SpecialCharsModel(DummyModel):
        def translate(self, text):
            return "Translated <tag> & > value\nSecond line"

    loader = PDFBookLoader(
        str(pdf_path),
        SpecialCharsModel,
        key="",
        resume=False,
        language="en",
    )
    loader.origin_book = ["Original <a & b>", "Next line"]
    loader.make_bilingual_book()

    epub_file = tmp_path / "escape_bilingual.epub"
    assert epub_file.exists()

    with zipfile.ZipFile(epub_file) as zf:
        xhtml_names = [n for n in zf.namelist() if n.endswith("index_split_000.xhtml")]
        assert len(xhtml_names) == 1
        xhtml = zf.read(xhtml_names[0]).decode("utf-8")

    # Must be well-formed XML/XHTML (wrap fragment if ebooklib wrote raw chapter body)
    xml_to_parse = (
        xhtml
        if xhtml.lstrip().startswith(("<?xml", "<!DOCTYPE", "<html"))
        else f"<root>{xhtml}</root>"
    )
    ET.fromstring(xml_to_parse)
    assert "Original &lt;a &amp; b&gt;<br/>Next line" in xhtml
    assert "Translated &lt;tag&gt; &amp; &gt; value<br/>Second line" in xhtml
