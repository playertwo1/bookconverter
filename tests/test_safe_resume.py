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

    monkeypatch.setattr("book_maker.atomic.os.replace", disk_full)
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
    writes_seen = []

    def tracking_write(path, data):
        writes_seen.append(len(pickle.loads(data)["translations"]))
        return real_write(path, data)

    monkeypatch.setattr(epub_loader_module, "atomic_write_bytes", tracking_write)

    loader, _ = _make_loader(tmp_path, monkeypatch, chapters)
    assert loader.block_size == 1
    loader.make_bilingual_book()

    # Batched at 20 and 40, then flushed at completion for the remaining 5.
    assert writes_seen == [20, 40, 45]

    # Time-based flush triggers after >=10s when dirty, but never when clean.
    writes_seen.clear()
    now = [100.0]
    monkeypatch.setattr(epub_loader_module.time, "monotonic", lambda: now[0])

    slow_loader, _ = _make_loader(
        tmp_path, monkeypatch, [("ch1.xhtml", ["a", "b", "c"])]
    )
    slow_loader._planned_job_ids = ["j0", "j1", "j2"]
    slow_loader._last_save_monotonic = 100.0
    now[0] = 111.0
    slow_loader._maybe_save_progress()  # clean -> 0 writes
    assert writes_seen == []

    slow_loader.p_to_save.append("<T>a</T>")
    slow_loader._maybe_save_progress()  # dirty + 11s elapsed -> writes
    assert writes_seen == [1]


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

    real_write = atomic_module.atomic_write_bytes
    lock_free_during_write = []

    def check_lock_free(path, data):
        acquired = loader._progress_lock.acquire(blocking=False)
        if acquired:
            loader._progress_lock.release()
        lock_free_during_write.append(acquired)
        return real_write(path, data)

    monkeypatch.setattr(epub_loader_module, "atomic_write_bytes", check_lock_free)

    for i in range(20):
        loader._record_translation_result(i, f"<T>para-{i}</T>")

    assert lock_free_during_write == [True]


def test_epub_out_of_order_disk_writers_never_overwrite_newer_checkpoint(
    tmp_path, monkeypatch
):
    import pickle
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

    real_write = atomic_module.atomic_write_bytes
    written_counts = []

    def tracking_write(path, data):
        written_counts.append(len(pickle.loads(data)["translations"]))
        return real_write(path, data)

    monkeypatch.setattr(epub_loader_module, "atomic_write_bytes", tracking_write)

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
