"""Safe resume of long translations (spec: docs/spec-retomada-segura-epub-pdf.md).

Everything here runs on fake providers: no key, no network, no charge. The
EPUB cases drive the real loader; the PDF/bundle cases drive the real
`translate_bundle` decisions with a fake translation run in place of the CLI
(the Pandoc-backed end-to-end flow lives in test_bundle_pipeline.py and is
skipped where Pandoc is not installed).
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_epub_loader_correctness import (  # noqa: E402
    RecordingModel,
    _document_texts,
    _make_loader,
)

from book_maker.loader.epub_loader import EPUBBookLoader  # noqa: E402
from book_maker.pipeline import translate as translate_module  # noqa: E402
from book_maker.pipeline.bundle import (  # noqa: E402
    TRANSLATE_RESULT,
    TRANSLATE_STATE,
    Bundle,
    sha256_text,
)
from book_maker.pipeline.errors import PipelineError  # noqa: E402
from book_maker.pipeline.messages import SETTINGS_CHANGED  # noqa: E402
from book_maker.run_status import (  # noqa: E402
    STATUS_INCOMPLETE,
    STATUS_PAUSED,
    classify_exception,
    parse_status_line,
    status_line,
)
from book_maker.translator.base_translator import IncompleteTranslation  # noqa: E402

FIVE = [("one.xhtml", ["one", "two", "three", "four", "five"])]


class StopsAfterTwo(RecordingModel):
    def translate(self, text):
        if len(self.calls) >= 2:
            raise KeyboardInterrupt
        return super().translate(text)


# --------------------------------------------------------------------------
# EPUB: atomic checkpoint and compatible resume
# --------------------------------------------------------------------------


def test_epub_interrupted_after_two_of_five_resumes_with_only_the_missing_three(
    tmp_path, monkeypatch
):
    loader, _ = _make_loader(tmp_path, monkeypatch, FIVE, model=StopsAfterTwo)
    with pytest.raises(SystemExit):
        loader.make_bilingual_book()
    assert loader.p_to_save == ["<T>one</T>", "<T>two</T>"]

    resumed, output = _make_loader(
        tmp_path, monkeypatch, FIVE, model=RecordingModel, resume=True
    )
    resumed.make_bilingual_book()

    assert resumed.translate_model.calls == ["three", "four", "five"]
    content = _document_texts(output)["one.xhtml"]
    for text in ("one", "two", "three", "four", "five"):
        assert content.count(f"&lt;T&gt;{text}&lt;/T&gt;") == 1


def _saved_loader(tmp_path, monkeypatch, translations):
    from ebooklib import ITEM_DOCUMENT

    loader, _ = _make_loader(tmp_path, monkeypatch, FIVE)
    plans = loader._build_translation_plan(
        list(loader.origin_book.get_items_of_type(ITEM_DOCUMENT)), ["p"]
    )
    loader._planned_job_ids = [job.job_id for plan in plans for job in plan.jobs]
    loader.p_to_save = list(translations)
    return loader


def test_a_failed_checkpoint_write_keeps_the_last_valid_checkpoint(
    tmp_path, monkeypatch
):
    loader = _saved_loader(tmp_path, monkeypatch, ["<T>one</T>", "<T>two</T>"])
    loader._save_progress()

    loader.p_to_save.append("<T>three</T>")

    def disk_full(*_args, **_kwargs):
        raise OSError("disk full")

    # Failure during compacted atomic replace keeps previous checkpoint intact.
    monkeypatch.setattr("book_maker.atomic.os.replace", disk_full)
    with pytest.raises(Exception, match="can not save resume file"):
        loader._save_progress(compact=True)
    monkeypatch.undo()

    # Failure during incremental delta append rolls back and keeps previous checkpoint intact.
    monkeypatch.setattr("book_maker.atomic.os.fsync", disk_full)
    with pytest.raises(Exception, match="can not save resume file"):
        loader._save_progress()
    monkeypatch.undo()

    # the previous checkpoint is intact and loadable; no half file is left
    again, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert again.p_to_save == ["<T>one</T>", "<T>two</T>"]
    assert not list(tmp_path.glob("*.part"))


def test_a_failed_book_write_keeps_the_previous_book_and_publishes_nothing_partial(
    tmp_path, monkeypatch
):
    loader, _ = _make_loader(tmp_path, monkeypatch, FIVE)
    target = tmp_path / "book_bilingual.epub"
    target.write_bytes(b"previous good book")

    def dies_half_way(path, book, options=None):
        Path(path).write_bytes(b"half a zip")
        raise OSError("disk full")

    monkeypatch.setattr("book_maker.loader.epub_loader.epub.write_epub", dies_half_way)
    with pytest.raises(OSError):
        loader._write_book(str(target), loader.origin_book)

    assert target.read_bytes() == b"previous good book"
    assert not list(tmp_path.glob("*.part"))


def test_incompatible_resume_is_refused_before_the_provider_is_called(
    tmp_path, monkeypatch
):
    loader, _ = _make_loader(tmp_path, monkeypatch, FIVE, model=StopsAfterTwo)
    with pytest.raises(SystemExit):
        loader.make_bilingual_book()
    checkpoint = Path(loader.bin_path)
    before = checkpoint.read_bytes()

    RecordingModel.instances = []
    resumed = EPUBBookLoader(
        str(tmp_path / "book.epub"),
        RecordingModel,
        key="",
        resume=True,
        language="spanish",
    )
    with pytest.raises(SystemExit) as refused:
        resumed.make_bilingual_book()

    assert refused.value.code == 1
    assert resumed.translate_model.calls == []
    assert resumed.translate_model.list_calls == []
    # nothing was erased or restarted: the checkpoint is exactly as it was
    assert checkpoint.read_bytes() == before


def test_a_provider_stop_saves_progress_and_says_so(tmp_path, monkeypatch, capsys):
    from openai import AuthenticationError

    class Unauthorized(RecordingModel):
        def translate(self, text):
            if len(self.calls) >= 2:
                raise _auth_error()
            return super().translate(text)

    loader, _ = _make_loader(tmp_path, monkeypatch, FIVE, model=Unauthorized)
    with pytest.raises(SystemExit) as stopped:
        loader.make_bilingual_book()

    assert stopped.value.code == 1
    out = capsys.readouterr().out
    assert status_line(STATUS_PAUSED) in out
    assert loader.p_to_save == ["<T>one</T>", "<T>two</T>"]
    assert Path(loader.bin_path).is_file()
    assert issubclass(AuthenticationError, Exception)


def test_an_incomplete_block_stops_the_run_without_writing_it(
    tmp_path, monkeypatch, capsys
):
    class CutOff(RecordingModel):
        def translate(self, text):
            if text == "three":
                raise IncompleteTranslation("the reply hit the output token limit")
            return super().translate(text)

    loader, output = _make_loader(tmp_path, monkeypatch, FIVE, model=CutOff)
    with pytest.raises(SystemExit) as stopped:
        loader.make_bilingual_book()

    assert stopped.value.code == 1
    assert status_line(STATUS_INCOMPLETE) in capsys.readouterr().out
    assert loader.p_to_save == ["<T>one</T>", "<T>two</T>"]  # block three: pending
    assert not output.exists()  # no "finished" book with a hole in it


def _auth_error():
    import httpx
    from openai import AuthenticationError

    request = httpx.Request("POST", "https://api.example/v1/chat/completions")
    return AuthenticationError(
        "bad key", response=httpx.Response(401, request=request), body=None
    )


def test_epub_resume_skips_checkpoint_writes_until_new_translation(
    tmp_path, monkeypatch
):
    import pickle
    from ebooklib import ITEM_DOCUMENT

    from book_maker import atomic as atomic_module
    from book_maker.loader import epub_loader as epub_loader_module

    paragraphs = [f"para-{i}" for i in range(30)]
    chapters = [("ch1.xhtml", paragraphs)]

    seed, _ = _make_loader(tmp_path, monkeypatch, chapters)
    plans = seed._build_translation_plan(
        list(seed.origin_book.get_items_of_type(ITEM_DOCUMENT)), ["p"]
    )
    seed._planned_job_ids = [job.job_id for plan in plans for job in plan.jobs]
    seed.p_to_save = [f"<T>{p}</T>" for p in paragraphs[:25]]
    seed._save_progress()

    real_write = atomic_module.atomic_write_bytes
    writes_seen = []

    def tracking_write(path, data):
        writes_seen.append(len(pickle.loads(data)["translations"]))
        return real_write(path, data)

    monkeypatch.setattr(epub_loader_module, "atomic_write_bytes", tracking_write)

    writes_before_first_new = []

    class ObservingModel(RecordingModel):
        def translate(self, text):
            if not writes_before_first_new:
                writes_before_first_new.append(list(writes_seen))
            return super().translate(text)

    resumed, _ = _make_loader(
        tmp_path, monkeypatch, chapters, model=ObservingModel, resume=True
    )
    resumed.make_bilingual_book()

    # Zero checkpoint writes occurred while replaying all 25 cached paragraphs.
    assert writes_before_first_new == [[]]
    assert resumed.translate_model.calls == paragraphs[25:]
    # Only the terminal flush for the 5 newly translated paragraphs wrote to disk.
    assert writes_seen == [30]


def test_epub_sequential_batches_checkpoint_writes_and_respects_time_threshold(
    tmp_path, monkeypatch
):
    import pickle

    from book_maker import atomic as atomic_module
    from book_maker.loader import epub_loader as epub_loader_module

    paragraphs = [f"para-{i}" for i in range(45)]
    chapters = [("ch1.xhtml", paragraphs)]

    real_write = atomic_module.atomic_write_bytes
    real_append = atomic_module.append_bytes
    compacted_writes = []
    delta_appends = []

    def tracking_write(path, data):
        compacted_writes.append(len(pickle.loads(data)["translations"]))
        return real_write(path, data)

    def tracking_append(path, data):
        delta_appends.append(len([line for line in data.splitlines() if line.strip()]))
        return real_append(path, data)

    monkeypatch.setattr(epub_loader_module, "atomic_write_bytes", tracking_write)
    monkeypatch.setattr(epub_loader_module, "append_bytes", tracking_append)

    loader, _ = _make_loader(tmp_path, monkeypatch, chapters)
    assert loader.block_size == 1
    loader.make_bilingual_book()

    # Incremental deltas batched at 20 and 40 (20 blocks each), then compacted at completion (45).
    assert delta_appends == [20, 20]
    assert compacted_writes == [0, 45]
    assert not Path(loader.delta_path).exists()

    # Time-based flush triggers after >=10s when dirty, but never when clean.
    delta_appends.clear()
    compacted_writes.clear()
    now = [100.0]
    monkeypatch.setattr(epub_loader_module.time, "monotonic", lambda: now[0])

    slow_loader, _ = _make_loader(
        tmp_path, monkeypatch, [("ch1.xhtml", ["a", "b", "c"])]
    )
    slow_loader._planned_job_ids = ["j0", "j1", "j2"]
    slow_loader._last_save_monotonic = 100.0
    now[0] = 111.0
    slow_loader._maybe_save_progress()  # clean -> 0 writes
    assert delta_appends == []
    assert compacted_writes == []

    slow_loader.p_to_save.append("<T>a</T>")
    slow_loader._maybe_save_progress()  # dirty + 11s elapsed -> writes 1 delta
    assert delta_appends == [1]
    assert compacted_writes == [0]


@pytest.mark.parametrize("failure_kind", ["interrupt", "auth", "incomplete", "fatal"])
def test_epub_sequential_flushes_unsaved_tail_on_stop_paths(
    tmp_path, monkeypatch, failure_kind
):
    paragraphs = [f"para-{i}" for i in range(30)]
    chapters = [("ch1.xhtml", paragraphs)]

    class StoppingModel(RecordingModel):
        def translate(self, text):
            if len(self.calls) == 25:
                if failure_kind == "interrupt":
                    raise KeyboardInterrupt
                if failure_kind == "auth":
                    raise _auth_error()
                if failure_kind == "incomplete":
                    raise IncompleteTranslation("cut off")
                if failure_kind == "fatal":
                    self._fatal_error_detected = True
            return super().translate(text)

    loader, _ = _make_loader(tmp_path, monkeypatch, chapters, model=StoppingModel)
    if failure_kind == "fatal":
        loader.make_bilingual_book()
    else:
        with pytest.raises(SystemExit):
            loader.make_bilingual_book()

    assert len(loader.p_to_save) == 25
    reloaded, _ = _make_loader(tmp_path, monkeypatch, chapters, resume=True)
    assert len(reloaded.p_to_save) == 25


def test_epub_parallel_record_releases_progress_lock_during_disk_io(
    tmp_path, monkeypatch
):
    from ebooklib import ITEM_DOCUMENT

    from book_maker import atomic as atomic_module
    from book_maker.loader import epub_loader as epub_loader_module

    paragraphs = [f"para-{i}" for i in range(25)]
    chapters = [("ch1.xhtml", paragraphs)]
    loader, _ = _make_loader(tmp_path, monkeypatch, chapters, parallel_workers=2)
    plans = loader._build_translation_plan(
        list(loader.origin_book.get_items_of_type(ITEM_DOCUMENT)), ["p"]
    )
    loader._planned_job_ids = [job.job_id for plan in plans for job in plan.jobs]

    real_append = atomic_module.append_bytes
    lock_free_during_write = []

    def check_lock_free(path, data):
        acquired = loader._progress_lock.acquire(blocking=False)
        if acquired:
            loader._progress_lock.release()
        lock_free_during_write.append(acquired)
        return real_append(path, data)

    monkeypatch.setattr(epub_loader_module, "append_bytes", check_lock_free)

    for i in range(20):
        loader._record_translation_result(i, f"<T>para-{i}</T>")

    assert lock_free_during_write == [True]


def test_epub_out_of_order_disk_writers_never_overwrite_newer_checkpoint(
    tmp_path, monkeypatch
):
    import threading
    from ebooklib import ITEM_DOCUMENT

    from book_maker import atomic as atomic_module
    from book_maker.loader import epub_loader as epub_loader_module

    paragraphs = [f"para-{i}" for i in range(40)]
    chapters = [("ch1.xhtml", paragraphs)]
    loader, _ = _make_loader(tmp_path, monkeypatch, chapters, parallel_workers=2)
    plans = loader._build_translation_plan(
        list(loader.origin_book.get_items_of_type(ITEM_DOCUMENT)), ["p"]
    )
    loader._planned_job_ids = [job.job_id for plan in plans for job in plan.jobs]

    real_io_lock = loader._checkpoint_io_lock
    older_paused = threading.Event()
    allow_older = threading.Event()
    older_thread_id = [None]

    class StallingLock:
        def __enter__(self):
            if threading.get_ident() == older_thread_id[0]:
                older_paused.set()
                allow_older.wait(timeout=5)
            real_io_lock.acquire()
            return self

        def __exit__(self, exc_type, exc, tb):
            real_io_lock.release()

    loader._checkpoint_io_lock = StallingLock()

    real_append = atomic_module.append_bytes
    written_counts = []

    def tracking_append(path, data):
        written_counts.append(len([line for line in data.splitlines() if line.strip()]))
        return real_append(path, data)

    monkeypatch.setattr(epub_loader_module, "append_bytes", tracking_append)

    loader.p_to_save = [f"<T>para-{i}</T>" for i in range(20)]

    def older_writer():
        older_thread_id[0] = threading.get_ident()
        loader._save_progress()

    t_older = threading.Thread(target=older_writer)
    t_older.start()
    assert older_paused.wait(timeout=5)

    # While older_writer is paused after snapshotting 20 items, newer writer
    # advances progress to 40 items and persists it.
    loader.p_to_save.extend(f"<T>para-{i}</T>" for i in range(20, 40))
    loader._save_progress()
    assert written_counts == [40]

    # Resume older_writer; it must see 20 < 40 and skip writing.
    allow_older.set()
    t_older.join(timeout=5)
    assert not t_older.is_alive()

    assert written_counts == [40]
    reloaded, _ = _make_loader(tmp_path, monkeypatch, chapters, resume=True)
    assert len(reloaded.p_to_save) == 40


def test_epub_delta_checkpoint_writes_linear_bytes_for_4000_blocks(
    tmp_path, monkeypatch
):
    import pickle

    from book_maker import atomic as atomic_module
    from book_maker.loader import epub_loader as epub_loader_module

    loader, _ = _make_loader(tmp_path, monkeypatch, FIVE)
    total_blocks = 4000
    loader._planned_job_ids = [f"job-{i:04d}" for i in range(total_blocks)]

    real_write = atomic_module.atomic_write_bytes
    real_append = atomic_module.append_bytes
    bytes_written = [0]
    full_pickle_writes = [0]

    def counting_write(path, data):
        bytes_written[0] += len(data)
        full_pickle_writes[0] += 1
        return real_write(path, data)

    def counting_append(path, data):
        bytes_written[0] += len(data)
        return real_append(path, data)

    monkeypatch.setattr(epub_loader_module, "atomic_write_bytes", counting_write)
    monkeypatch.setattr(epub_loader_module, "append_bytes", counting_append)

    sample_text = "Translated paragraph text with typical prose length. " * 6
    for i in range(1, total_blocks + 1):
        loader.p_to_save.append(f"{sample_text}#{i}")
        if i % loader.CHECKPOINT_SAVE_INTERVAL == 0:
            loader._save_progress()

    # Only the initial empty base metadata file used atomic_write_bytes.
    assert full_pickle_writes[0] == 1

    # Compare against what 200 full pickle rewrites would have written.
    full_payload_size = len(
        pickle.dumps(
            loader._checkpoint_payload(loader._planned_job_ids, loader.p_to_save)
        )
    )
    # Average size across 200 linear increments is ~0.5 * full_payload_size * 200.
    estimated_quadratic_bytes = full_payload_size * 100
    assert bytes_written[0] < estimated_quadratic_bytes * 0.10

    reloaded, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert len(reloaded.p_to_save) == total_blocks
    assert reloaded.p_to_save[0] == f"{sample_text}#1"
    assert reloaded.p_to_save[-1] == f"{sample_text}#{total_blocks}"


def test_epub_delta_checkpoint_discards_truncated_trailing_jsonl_line(
    tmp_path, monkeypatch
):
    loader = _saved_loader(
        tmp_path, monkeypatch, ["<T>one</T>", "<T>two</T>", "<T>three</T>"]
    )
    loader._save_progress()

    # Simulate an abrupt crash leaving a partial JSON line at EOF.
    with open(loader.delta_path, "ab") as handle:
        handle.write(b'{"job_id":"job-3","translation":"<T>fou')

    reloaded, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert reloaded.p_to_save == ["<T>one</T>", "<T>two</T>", "<T>three</T>"]

    # Appending new deltas after recovering from a truncated tail must stay valid.
    reloaded._planned_job_ids = list(loader._planned_job_ids)
    reloaded.p_to_save.append("<T>four</T>")
    reloaded._save_progress()

    # Also verify a truncated multibyte UTF-8 sequence at EOF is discarded safely.
    with open(reloaded.delta_path, "ab") as handle:
        handle.write(b'{"job_id":"job-4","translation":"\xe4\xb8')

    reloaded_utf8, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert reloaded_utf8.p_to_save == [
        "<T>one</T>",
        "<T>two</T>",
        "<T>three</T>",
        "<T>four</T>",
    ]


def test_epub_delta_checkpoint_duplicate_job_id_last_write_wins(tmp_path, monkeypatch):
    loader = _saved_loader(tmp_path, monkeypatch, ["<T>one</T>", "<T>two</T>"])
    loader._save_progress()

    # Append duplicate job_ids: updating both an existing entry and a new entry.
    dup_lines = loader._encode_delta_lines(
        [
            loader._planned_job_ids[1],
            loader._planned_job_ids[2],
            loader._planned_job_ids[2],
        ],
        ["<T>two-v2</T>", "<T>three-v1</T>", "<T>three-v2</T>"],
    )
    with open(loader.delta_path, "ab") as handle:
        handle.write(dup_lines)

    reloaded, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert reloaded._checkpoint_job_ids == loader._planned_job_ids[:3]
    assert reloaded.p_to_save == ["<T>one</T>", "<T>two-v2</T>", "<T>three-v2</T>"]


def test_epub_legacy_pickle_checkpoint_loads_and_transitions_to_delta_log(
    tmp_path, monkeypatch
):
    import pickle

    from book_maker import atomic as atomic_module
    from book_maker.loader import epub_loader as epub_loader_module

    # Seed a legacy v3 full pickle checkpoint with no sidecar delta file.
    seed = _saved_loader(tmp_path, monkeypatch, ["<T>one</T>", "<T>two</T>"])
    legacy_payload = seed._checkpoint_payload(seed._planned_job_ids[:2], seed.p_to_save)
    atomic_module.atomic_write_bytes(seed.bin_path, pickle.dumps(legacy_payload))
    assert not Path(seed.delta_path).exists()

    # Resume from the legacy pickle checkpoint.
    resumed, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert resumed.p_to_save == ["<T>one</T>", "<T>two</T>"]
    assert resumed._checkpoint_job_ids == seed._planned_job_ids[:2]

    # Translating more blocks should append to the delta log without rewriting bin_path.
    resumed._planned_job_ids = list(seed._planned_job_ids)
    base_rewrites = []
    real_write = atomic_module.atomic_write_bytes
    monkeypatch.setattr(
        epub_loader_module,
        "atomic_write_bytes",
        lambda path, data: (base_rewrites.append(path), real_write(path, data))[1],
    )

    resumed.p_to_save.append("<T>three</T>")
    resumed._save_progress()
    assert base_rewrites == []
    assert Path(resumed.delta_path).is_file()

    # Resuming again replays legacy base pickle + new JSONL delta.
    resumed_again, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert resumed_again.p_to_save == ["<T>one</T>", "<T>two</T>", "<T>three</T>"]

    # Explicit compaction rewrites bin_path and removes the delta log.
    resumed._save_progress(compact=True)
    assert len(base_rewrites) == 1
    assert not Path(resumed.delta_path).exists()

    final_reload, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert final_reload.p_to_save == ["<T>one</T>", "<T>two</T>", "<T>three</T>"]


def test_epub_delta_only_resume_preserves_entries_and_metadata_on_incremental_save(
    tmp_path, monkeypatch
):
    import pickle

    from book_maker import atomic as atomic_module
    from book_maker.loader import epub_loader as epub_loader_module

    seed = _saved_loader(
        tmp_path, monkeypatch, ["<T>one</T>", "<T>two</T>", "<T>three</T>"]
    )
    meta_record = (
        json.dumps(
            {
                "type": "meta",
                "version": seed.CHECKPOINT_VERSION,
                "order": seed.CHECKPOINT_ORDER,
                "run_fingerprint": "run-fp-from-delta",
                "plan_fingerprint": "plan-fp-from-delta",
            },
            separators=(",", ":"),
        ).encode("utf-8")
        + b"\n"
    )
    delta_bytes = meta_record + seed._encode_delta_lines(
        seed._planned_job_ids[:3], seed.p_to_save
    )
    Path(seed.delta_path).write_bytes(delta_bytes)
    assert not Path(seed.bin_path).exists()
    assert Path(seed.delta_path).is_file()

    resumed, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert resumed._checkpoint_base_initialized is False
    assert resumed.p_to_save == ["<T>one</T>", "<T>two</T>", "<T>three</T>"]
    assert resumed._checkpoint_job_ids == seed._planned_job_ids[:3]
    assert resumed._resume_run_fingerprint == "run-fp-from-delta"
    assert resumed._resume_plan_fingerprint == "plan-fp-from-delta"

    resumed._planned_job_ids = list(seed._planned_job_ids)
    resumed.p_to_save.append("<T>four</T>")
    resumed._save_progress(compact=False)

    assert resumed._checkpoint_base_initialized is True
    assert Path(resumed.bin_path).is_file()
    assert not Path(resumed.delta_path).exists()

    with open(resumed.bin_path, "rb") as handle:
        materialized = pickle.load(handle)
    assert materialized["job_ids"] == seed._planned_job_ids[:4]
    assert materialized["translations"] == [
        "<T>one</T>",
        "<T>two</T>",
        "<T>three</T>",
        "<T>four</T>",
    ]
    assert materialized["run_fingerprint"] == "run-fp-from-delta"
    assert materialized["plan_fingerprint"] == "plan-fp-from-delta"

    reloaded, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert reloaded.p_to_save == [
        "<T>one</T>",
        "<T>two</T>",
        "<T>three</T>",
        "<T>four</T>",
    ]
    assert reloaded._checkpoint_job_ids == seed._planned_job_ids[:4]
    assert reloaded._resume_run_fingerprint == "run-fp-from-delta"
    assert reloaded._resume_plan_fingerprint == "plan-fp-from-delta"

    # Subsequent incremental saves stay on the O(1) delta append path.
    base_rewrites = []
    real_write = atomic_module.atomic_write_bytes
    monkeypatch.setattr(
        epub_loader_module,
        "atomic_write_bytes",
        lambda path, data: (base_rewrites.append(path), real_write(path, data))[1],
    )
    resumed.p_to_save.append("<T>five</T>")
    resumed._save_progress(compact=False)
    assert base_rewrites == []
    assert Path(resumed.delta_path).is_file()

    final_reload, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert final_reload.p_to_save == [
        "<T>one</T>",
        "<T>two</T>",
        "<T>three</T>",
        "<T>four</T>",
        "<T>five</T>",
    ]


def test_epub_delta_only_resume_keeps_delta_log_if_base_write_fails(
    tmp_path, monkeypatch
):
    seed = _saved_loader(tmp_path, monkeypatch, ["<T>one</T>", "<T>two</T>"])
    Path(seed.delta_path).write_bytes(
        seed._encode_delta_lines(seed._planned_job_ids[:2], seed.p_to_save)
    )
    assert not Path(seed.bin_path).exists()

    resumed, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    resumed._planned_job_ids = list(seed._planned_job_ids)
    resumed.p_to_save.append("<T>three</T>")

    def disk_full(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr("book_maker.atomic.os.replace", disk_full)
    with pytest.raises(Exception, match="can not save resume file"):
        resumed._save_progress(compact=False)
    monkeypatch.undo()

    # The delta log was not unlinked and all previously saved entries remain intact.
    assert resumed._checkpoint_base_initialized is False
    assert not Path(resumed.bin_path).exists()
    assert Path(resumed.delta_path).is_file()

    reloaded, _ = _make_loader(tmp_path, monkeypatch, FIVE, resume=True)
    assert reloaded.p_to_save == ["<T>one</T>", "<T>two</T>"]


# --------------------------------------------------------------------------
# run_status
# --------------------------------------------------------------------------


def test_status_lines_round_trip_and_classify():
    for kind in (STATUS_PAUSED, STATUS_INCOMPLETE):
        assert parse_status_line(status_line(kind)) == kind
    assert parse_status_line("Bilingual book saved: x") is None
    assert classify_exception(IncompleteTranslation("cut")) == STATUS_INCOMPLETE
    assert classify_exception(_auth_error()) == STATUS_PAUSED
    assert classify_exception(ValueError("x")) is None
    # the Markdown loader wraps the translator's error
    try:
        try:
            raise _auth_error()
        except Exception as inner:
            raise Exception("Something is wrong when translating") from inner
    except Exception as wrapped:
        assert classify_exception(wrapped) == STATUS_PAUSED


# --------------------------------------------------------------------------
# PDF -> EPUB bundle: provider A, then provider B
# --------------------------------------------------------------------------

BLOCKS = ["alpha", "beta", "gamma", "delta", "epsilon"]
KEY_A = "sk-AAAA-secret-of-provider-a"
KEY_B = "sk-BBBB-secret-of-provider-b"
OPTIONS_A = ["--api_format", "faketest", "--language", "zh-hans", "--model", "model-a"]
OPTIONS_B = ["--api_format", "faketest", "--language", "zh-hans", "--model", "model-b"]


class Provider:
    """One fake endpoint: records what it was asked and which key it saw."""

    def __init__(self, name, key, fail_after=None):
        self.name = name
        self.key = key
        self.fail_after = fail_after
        self.calls = []
        self.keys_seen = []


def make_runner(bundle, provider):
    """The CLI's translation run, as far as the bundle can tell.

    Translates the blocks the saved state does not hold, saving after each
    one, and writes the bilingual file and the completion record only when
    it reaches the end -- as the Markdown loader does.
    """

    def runner(argv, markdown_loader_class=None):
        provider.keys_seen.append(
            argv[argv.index("--key") + 1] if "--key" in argv else None
        )
        state = bundle.work_file(TRANSLATE_STATE)
        saved = (
            json.loads(state.read_text(encoding="utf-8"))
            if "--resume" in argv and state.is_file()
            else []
        )
        for index in range(len(saved), len(BLOCKS)):
            if (
                provider.fail_after is not None
                and len(provider.calls) >= provider.fail_after
            ):
                raise SystemExit(1)
            provider.calls.append(index)
            saved.append(f"{provider.name}:{BLOCKS[index]}")
            state.write_text(json.dumps(saved), encoding="utf-8")
        body = "\n\n".join(f"{b}\n\n{t}" for b, t in zip(BLOCKS, saved)) + "\n"
        bundle.bilingual_markdown.write_bytes(body.encode("utf-8"))
        bundle.work_file(TRANSLATE_RESULT).write_text(
            json.dumps(
                {
                    "completed": True,
                    "output_sha256": sha256_text(body),
                    "pairs": len(BLOCKS),
                    "batches": len(BLOCKS),
                    "untranslated_batches": 0,
                    "translator": provider.name,
                }
            ),
            encoding="utf-8",
        )

    return runner


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    from pipeline_helpers import register_fake_format

    register_fake_format(monkeypatch)
    monkeypatch.setattr(
        translate_module,
        "inspect",
        lambda *a, **k: SimpleNamespace(
            raise_if_problems=lambda stage: None,
            preserved_lines=lambda: [],
            top_level_heading_ids=[],
        ),
    )
    monkeypatch.setattr(
        translate_module, "reading_edition_loader_class", lambda *a, **k: None
    )
    book = Bundle(tmp_path / "book_book").create()
    book.source.write_text("\n\n".join(BLOCKS) + "\n", encoding="utf-8")
    book.set_stage("extract", "completed")
    book.update_manifest(source={"kind": "pdf"})
    return book


def run(bundle, options, provider, key):
    return translate_module.translate_bundle(
        bundle,
        options + (["--key", key] if key else []),
        pandoc="pandoc",
        main=make_runner(bundle, provider),
    )


def test_pdf_bundle_started_with_a_is_finished_by_b_without_repaying_or_leaking(
    bundle,
):
    a = Provider("A", KEY_A, fail_after=2)
    with pytest.raises(PipelineError, match="stopped before finishing"):
        run(bundle, OPTIONS_A, a, KEY_A)
    assert a.calls == [0, 1]

    b = Provider("B", KEY_B)
    run(bundle, OPTIONS_B, b, KEY_B)

    # A was not called again, B did only what A had not confirmed
    assert a.calls == [0, 1]
    assert b.calls == [2, 3, 4]
    body = bundle.bilingual_markdown.read_text(encoding="utf-8")
    assert [line for line in body.splitlines() if ":" in line] == [
        "A:alpha",
        "A:beta",
        "B:gamma",
        "B:delta",
        "B:epsilon",
    ]
    assert bundle.stage_status("translate") == "completed"

    # A's key never reached B, and no key is on disk anywhere in the bundle
    assert b.keys_seen == [KEY_B]
    for path in bundle.root.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            assert KEY_A.encode() not in data and KEY_B.encode() not in data

    # who confirmed what is recorded, as names only
    segments = bundle.read_manifest()["translation"]["segments"]
    assert [(s["model"], s["from_batch"], s["to_batch"]) for s in segments] == [
        ("model-a", 0, 2),
        ("model-b", 2, 5),
    ]
    assert source_untouched(bundle)


def source_untouched(bundle):
    return bundle.source.read_text(encoding="utf-8") == "\n\n".join(BLOCKS) + "\n"


def test_finished_bundle_exports_again_with_zero_calls_and_no_credentials(
    bundle, monkeypatch, tmp_path
):
    a = Provider("A", KEY_A)
    run(bundle, OPTIONS_A, a, KEY_A)
    assert len(a.calls) == 5

    # no key, another model, and a runner that must never be reached
    def forbidden(*_a, **_k):
        raise AssertionError("a finished bundle must not call the translator")

    result = translate_module.translate_bundle(
        bundle, OPTIONS_B, pandoc="pandoc", main=forbidden
    )
    assert result == bundle.bilingual_markdown

    # and the route's own entry point, down to the exported book
    from book_maker.pipeline import to_epub

    pdf = tmp_path / "book.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    monkeypatch.setattr(to_epub, "find_pandoc", lambda *_: "pandoc")
    exported = []

    def fake_export(b, pandoc=None):
        exported.append(b.root)
        out = b.epub
        out.write_bytes(b"epub")
        return out

    destination = to_epub.pdf_to_epub(
        pdf,
        OPTIONS_B,
        prepare_stage=lambda *a, **k: None,
        figure_stage=lambda *a, **k: None,
        translate_stage=lambda b, o, pandoc: translate_module.translate_bundle(
            b, o, pandoc=pandoc, main=forbidden
        ),
        export_stage=fake_export,
    )
    assert destination.read_bytes() == b"epub"
    assert exported


def test_edited_source_refuses_the_saved_blocks(bundle):
    a = Provider("A", KEY_A, fail_after=2)
    with pytest.raises(PipelineError):
        run(bundle, OPTIONS_A, a, KEY_A)

    bundle.source.write_text("changed\n\nbeta\n", encoding="utf-8")
    b = Provider("B", KEY_B)
    with pytest.raises(PipelineError) as refused:
        run(bundle, OPTIONS_B, b, KEY_B)

    assert refused.value.detail == SETTINGS_CHANGED
    assert b.calls == []  # not a single call on a changed source


def test_changed_language_refuses_the_saved_blocks_even_with_a_new_provider(bundle):
    a = Provider("A", KEY_A, fail_after=2)
    with pytest.raises(PipelineError):
        run(bundle, OPTIONS_A, a, KEY_A)

    other_language = [
        "--api_format",
        "faketest",
        "--language",
        "ja",
        "--model",
        "model-b",
    ]
    b = Provider("B", KEY_B)
    with pytest.raises(PipelineError) as refused:
        run(bundle, other_language, b, KEY_B)

    assert refused.value.detail == SETTINGS_CHANGED
    assert b.calls == []


def test_a_bundle_recorded_before_content_fingerprints_still_resumes(bundle):
    a = Provider("A", KEY_A, fail_after=2)
    with pytest.raises(PipelineError):
        run(bundle, OPTIONS_A, a, KEY_A)

    # what an older build wrote: the full identity, no content fingerprint
    manifest = bundle.read_manifest()
    del manifest["translation"]["content_fingerprint"]
    bundle.write_manifest(manifest)

    b = Provider("B", KEY_B)
    run(bundle, OPTIONS_B, b, KEY_B)
    assert b.calls == [2, 3, 4]
