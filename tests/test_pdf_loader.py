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


def test_pdf_loader_incremental_jsonl_append_and_periodic_fsync(tmp_path, monkeypatch):
    from pathlib import Path

    from book_maker import atomic as atomic_module
    from book_maker.loader import pdf_loader as pdf_loader_module

    pdf_path = tmp_path / "many.pdf"
    _make_pdf(pdf_path, "Placeholder")

    real_write = atomic_module.atomic_write_bytes
    real_fsync = pdf_loader_module.os.fsync
    atomic_writes = []
    loop_fsyncs = []
    delta_snapshots = []

    def tracking_write(path, data):
        atomic_writes.append((Path(path).name, len(data)))
        return real_write(path, data)

    def tracking_fsync(fd):
        loop_fsyncs.append(fd)
        return real_fsync(fd)

    class ObservingModel(DummyModel):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.calls = 0

        def translate(self, text):
            self.calls += 1
            if self.calls == 5:
                delta_file = tmp_path / ".many.temp.bin.jsonl"
                delta_snapshots.append(delta_file.read_text(encoding="utf-8"))
            return f"T:{text}"

    monkeypatch.setattr(pdf_loader_module, "atomic_write_bytes", tracking_write)
    monkeypatch.setattr(pdf_loader_module.os, "fsync", tracking_fsync)

    loader = PDFBookLoader(
        str(pdf_path),
        ObservingModel,
        key="",
        resume=False,
        language="en",
    )
    total_batches = 55
    loader.origin_book = [f"Line {i}" for i in range(total_batches * 2)]
    loader.batch_size = 2
    loader.make_bilingual_book()

    # Only initial empty base + final compaction used atomic_write_bytes (not 55 rewrites).
    assert len(atomic_writes) == 2
    assert atomic_writes[0] == (".many.temp.bin", 2)
    assert atomic_writes[1][0] == ".many.temp.bin"

    # Total os.fsync calls: 2 from atomic_write_bytes (initial base + final compaction)
    # plus periodic loop fsyncs every CHECKPOINT_FLUSH_INTERVAL (20) batches -> 4 total.
    assert len(loop_fsyncs) == 2 + (total_batches // loader.CHECKPOINT_FLUSH_INTERVAL)

    # Mid-run delta file contained the 4 previously flushed JSONL records.
    assert len(delta_snapshots) == 1
    mid_lines = [
        json.loads(line) for line in delta_snapshots[0].splitlines() if line.strip()
    ]
    assert len(mid_lines) == 4
    assert mid_lines[0] == {"index": 0, "translation": "T:Line 0\nLine 1"}
    assert mid_lines[3] == {"index": 3, "translation": "T:Line 6\nLine 7"}

    # Clean completion compacted .temp.bin and removed the .jsonl delta sidecar.
    assert not (tmp_path / ".many.temp.bin.jsonl").exists()
    compacted = json.loads((tmp_path / ".many.temp.bin").read_text(encoding="utf-8"))
    assert len(compacted) == total_batches
    assert compacted[0] == "T:Line 0\nLine 1"
    assert compacted[-1] == "T:Line 108\nLine 109"


def test_pdf_loader_linear_write_volume_over_many_batches(tmp_path, monkeypatch):
    from book_maker import atomic as atomic_module
    from book_maker.loader import pdf_loader as pdf_loader_module

    pdf_path = tmp_path / "linear.pdf"
    _make_pdf(pdf_path, "Placeholder")

    loader = PDFBookLoader(
        str(pdf_path),
        DummyModel,
        key="",
        resume=False,
        language="en",
    )
    total_batches = 200
    prose = "Translated paragraph content with realistic length. " * 10
    loader.origin_book = [f"Batch {i}" for i in range(total_batches)]
    loader.batch_size = 1

    class ProseModel(DummyModel):
        def translate(self, text):
            return f"{prose}{text}"

    loader.translate_model = ProseModel("", "en")

    real_write = atomic_module.atomic_write_bytes
    atomic_bytes = [0]

    def counting_write(path, data):
        atomic_bytes[0] += len(data)
        return real_write(path, data)

    monkeypatch.setattr(pdf_loader_module, "atomic_write_bytes", counting_write)

    delta_size_before_compact = [0]
    real_save = loader._save_progress

    def spy_save(compact=False):
        if compact and (tmp_path / ".linear.temp.bin.jsonl").exists():
            delta_size_before_compact[0] = (
                (tmp_path / ".linear.temp.bin.jsonl").stat().st_size
            )
        return real_save(compact=compact)

    monkeypatch.setattr(loader, "_save_progress", spy_save)
    loader.make_bilingual_book()

    full_json_size = len(
        json.dumps(loader.p_to_save, ensure_ascii=False).encode("utf-8")
    )
    total_bytes_written = atomic_bytes[0] + delta_size_before_compact[0]
    # Quadratic per-batch rewrites would write ~0.5 * total_batches * full_json_size.
    estimated_quadratic_bytes = full_json_size * (total_batches // 2)
    assert delta_size_before_compact[0] > 0
    assert total_bytes_written < estimated_quadratic_bytes * 0.05


def test_pdf_loader_resume_from_jsonl_delta_checkpoint_after_crash(tmp_path):
    pdf_path = tmp_path / "crash.pdf"
    _make_pdf(pdf_path, "Placeholder")

    # Simulate an abrupt kill mid-run: base is empty [] and delta has 2 translated batches.
    (tmp_path / ".crash.temp.bin").write_text("[]", encoding="utf-8")
    delta_path = tmp_path / ".crash.temp.bin.jsonl"
    delta_path.write_bytes(
        PDFBookLoader._encode_jsonl_entries(["T0\nline2", "T1"], start_index=0)
    )

    calls = []

    class RecordingModel(DummyModel):
        def translate(self, text):
            calls.append(text)
            return f"NEW:{text}"

    resumed = PDFBookLoader(
        str(pdf_path),
        RecordingModel,
        key="",
        resume=True,
        language="en",
    )
    assert resumed.p_to_save == ["T0\nline2", "T1"]

    resumed.origin_book = ["A1", "A2", "B1", "B2", "C1", "C2"]
    resumed.batch_size = 2
    resumed.make_bilingual_book()

    assert calls == ["C1\nC2"]
    assert not delta_path.exists()
    saved = json.loads((tmp_path / ".crash.temp.bin").read_text(encoding="utf-8"))
    assert saved == ["T0\nline2", "T1", "NEW:C1\nC2"]

    # Also verify delta-only resume (no base .temp.bin file) preserves prior entries.
    (tmp_path / ".crash.temp.bin").unlink()
    delta_path.write_bytes(
        PDFBookLoader._encode_jsonl_entries(["ONLY0"], start_index=0)
    )
    calls.clear()

    delta_only = PDFBookLoader(
        str(pdf_path),
        RecordingModel,
        key="",
        resume=True,
        language="en",
    )
    delta_only.origin_book = ["A1", "A2", "B1", "B2"]
    delta_only.batch_size = 2
    delta_only.make_bilingual_book()

    assert calls == ["B1\nB2"]
    assert json.loads((tmp_path / ".crash.temp.bin").read_text(encoding="utf-8")) == [
        "ONLY0",
        "NEW:B1\nB2",
    ]


def test_pdf_loader_resume_from_legacy_json_array_transitions_to_jsonl_delta(
    tmp_path, monkeypatch
):
    from book_maker import atomic as atomic_module
    from book_maker.loader import pdf_loader as pdf_loader_module

    pdf_path = tmp_path / "legacy_json.pdf"
    _make_pdf(pdf_path, "Placeholder")

    bin_path = tmp_path / ".legacy_json.temp.bin"
    bin_path.write_text(
        json.dumps(["LEGACY_0\nline2", "LEGACY_1"], ensure_ascii=False),
        encoding="utf-8",
    )

    real_write = atomic_module.atomic_write_bytes
    base_rewrites = []

    def tracking_write(path, data):
        base_rewrites.append(len(json.loads(data.decode("utf-8"))))
        return real_write(path, data)

    monkeypatch.setattr(pdf_loader_module, "atomic_write_bytes", tracking_write)

    calls = []

    class RecordingModel(DummyModel):
        def translate(self, text):
            calls.append(text)
            return f"NEW:{text}"

    resumed = PDFBookLoader(
        str(pdf_path),
        RecordingModel,
        key="",
        resume=True,
        language="en",
    )
    assert resumed.p_to_save == ["LEGACY_0\nline2", "LEGACY_1"]

    resumed.origin_book = ["A", "B", "C", "D"]
    resumed.batch_size = 1
    resumed.make_bilingual_book()

    assert calls == ["C", "D"]
    # Legacy base was never rewritten mid-loop; only one final atomic compaction occurred.
    assert base_rewrites == [4]
    assert not (tmp_path / ".legacy_json.temp.bin.jsonl").exists()
    assert json.loads(bin_path.read_text(encoding="utf-8")) == [
        "LEGACY_0\nline2",
        "LEGACY_1",
        "NEW:C",
        "NEW:D",
    ]


def test_pdf_loader_resume_from_direct_jsonl_in_bin_path(tmp_path):
    pdf_path = tmp_path / "direct_jsonl.pdf"
    _make_pdf(pdf_path, "Placeholder")
    bin_path = tmp_path / ".direct_jsonl.temp.bin"

    # Direct JSONL objects with a truncated trailing line in .temp.bin itself.
    bin_path.write_bytes(
        b'{"index":0,"translation":"Line 0\\nMore"}\n'
        b'{"index":1,"translation":"Line 1"}\n'
        b'{"index":2,"translation":"partial'
    )
    loader = PDFBookLoader(
        str(pdf_path), DummyModel, key="", resume=True, language="en"
    )
    assert loader.p_to_save == ["Line 0\nMore", "Line 1"]

    # Direct bare JSON string lines in .temp.bin.
    bin_path.write_text('"Alpha\\nBeta"\n"Gamma"\n', encoding="utf-8")
    loader2 = PDFBookLoader(
        str(pdf_path), DummyModel, key="", resume=True, language="en"
    )
    assert loader2.p_to_save == ["Alpha\nBeta", "Gamma"]


def test_pdf_loader_discards_truncated_trailing_jsonl_line_and_utf8(tmp_path):
    pdf_path = tmp_path / "trunc.pdf"
    _make_pdf(pdf_path, "Placeholder")

    loader = PDFBookLoader(
        str(pdf_path), DummyModel, key="", resume=False, language="en"
    )
    loader.p_to_save = ["Batch 0", "Batch 1"]
    loader._save_progress()

    # Simulate an abrupt kill leaving a partial JSON line at EOF.
    with open(loader.delta_path, "ab") as handle:
        handle.write(b'{"index":2,"translation":"Batch 2 cut')

    resumed = PDFBookLoader(
        str(pdf_path), DummyModel, key="", resume=True, language="en"
    )
    assert resumed.p_to_save == ["Batch 0", "Batch 1"]

    # Subsequent appends after truncating the partial tail remain valid.
    resumed.p_to_save.append("Batch 2")
    resumed._save_progress()

    # Simulate a truncated multibyte UTF-8 sequence at EOF.
    with open(resumed.delta_path, "ab") as handle:
        handle.write(b'{"index":3,"translation":"\xe4\xb8')

    resumed_utf8 = PDFBookLoader(
        str(pdf_path), DummyModel, key="", resume=True, language="en"
    )
    assert resumed_utf8.p_to_save == ["Batch 0", "Batch 1", "Batch 2"]


def test_pdf_loader_resume_empty_or_missing_checkpoint_starts_from_batch_zero(tmp_path):
    pdf_path = tmp_path / "empty_resume.pdf"
    _make_pdf(pdf_path, "Placeholder")

    # Missing checkpoint file with resume=True starts cleanly from batch 0.
    loader_missing = PDFBookLoader(
        str(pdf_path), DummyModel, key="", resume=True, language="en"
    )
    assert loader_missing.p_to_save == []
    loader_missing.origin_book = ["Hello", "World"]
    loader_missing.batch_size = 1
    loader_missing.make_bilingual_book()
    assert json.loads(
        (tmp_path / ".empty_resume.temp.bin").read_text(encoding="utf-8")
    ) == ["<T>Hello", "<T>World"]

    # Empty (0-byte) checkpoint file with resume=True starts cleanly from batch 0.
    (tmp_path / ".empty_resume.temp.bin").write_text("", encoding="utf-8")
    loader_empty = PDFBookLoader(
        str(pdf_path), DummyModel, key="", resume=True, language="en"
    )
    assert loader_empty.p_to_save == []


def test_pdf_loader_append_write_error_rolls_back_partial_delta(tmp_path, monkeypatch):
    from book_maker.loader import pdf_loader as pdf_loader_module

    pdf_path = tmp_path / "rollback.pdf"
    _make_pdf(pdf_path, "Placeholder")

    loader = PDFBookLoader(
        str(pdf_path), DummyModel, key="", resume=False, language="en"
    )
    loader.p_to_save = ["Good 0", "Good 1"]
    loader._save_progress()

    loader.p_to_save.append("Bad 2")

    def disk_full(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr("book_maker.atomic.os.fsync", disk_full)
    with pytest.raises(Exception, match="can not save resume file"):
        loader._save_progress()
    monkeypatch.undo()

    # Also verify rollback during _append_progress_to_handle when fsync fails.
    loader._last_fsync_progress = 0
    monkeypatch.setattr(pdf_loader_module.os, "fsync", disk_full)
    with pytest.raises(Exception, match="can not save resume file"):
        with loader._open_delta_writer() as handle:
            loader.CHECKPOINT_FLUSH_INTERVAL = 1
            loader._append_progress_to_handle(handle)
    monkeypatch.undo()

    reloaded = PDFBookLoader(
        str(pdf_path), DummyModel, key="", resume=True, language="en"
    )
    assert reloaded.p_to_save == ["Good 0", "Good 1"]
