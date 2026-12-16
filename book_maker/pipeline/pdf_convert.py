"""PDF -> EPUB without translating, and the two-page local sample.

The two operations the Windows GUI offers beside the translated route
(`make_book.py --to-epub`, which stays what it was):

* `sample_pdf`: extraction only, on at most two pages, into a bundle of its
  own. No translation stage exists on this path and no provider is ever
  built, so it cannot send a request. It never writes an EPUB and its bundle
  is never one a book is published from.
* `convert_pdf`: extract (or reuse) the whole book's bundle, then package
  `source.md` itself as `<name>_converted.epub`. No key, no model, no
  translation fields filled, the `translate` stage neither run nor marked.

Both go through `pipeline.stages.prepare`, so the resume rules, the
protection of an edited `source.md` and the extraction settings are the
route's own. The book is copied beside the PDF only after Pandoc's output
has passed the navigation checks, through a sibling file and a rename: an
error or a cancel leaves an earlier book (and the PDF, and the bundle)
exactly as they were.

    python -m book_maker.pipeline.pdf_convert --book_name X.pdf --mode convert
"""

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from book_maker import pdf_epub_job as job

from .bundle import Bundle, parse_ocr_lang, parse_pages
from .epub_export import export_converted_epub
from .errors import PipelineError
from .messages import PANDOC_ON_PATH, PANDOC_REQUIRED, PDF_PARSER_DOCLING_ONLY
from .pdf_figures import FIGURE_POLICY_DEFAULT, render_figures
from .pdf_settings import check_ocr_engine
from .preflight import find_pandoc
from .stages import (
    DATALAB_PARSER,
    PDF_PARSER,
    device_for,
    docling_only_flags,
    prepare,
    source_kind,
)

BUNDLE_SUFFIX = "_book"
CONVERTED_SUFFIX = "_converted.epub"

DATALAB_NEEDS_CONSENT = (
    "Datalab sends the PDF to an external service that charges per page. "
    "Nothing was sent: pass --confirm-datalab to approve this file and "
    "scope, and it is never a fallback for the local engine."
)
DATALAB_NEEDS_KEY = (
    "Datalab needs a key in the {variable} environment variable; none is "
    "stored by this tool. Nothing was sent."
)
SAMPLE_LOCAL_ONLY = (
    "The two-page sample runs only on the local engine: Datalab cannot be "
    "shown to send just the chosen pages."
)
SAMPLE_TOO_LONG = "A sample takes at most {limit} pages; {spec!r} names {count}."
SCANNED_PAGES = (
    "Page(s) {pages} have no readable text layer, so the book would be "
    "incomplete. Turn on OCR (--pdf-ocr, with --ocr-lang) to read them."
)
EDITED_WITHOUT_BUNDLE = "no extracted source.md in {bundle}; extract the PDF first"


def sample_bundle_path(pdf_path, pages):
    return Path(job.sample_bundle_path(str(pdf_path), pages))


def book_bundle_path(pdf_path, pages=None):
    pdf = Path(pdf_path)
    stem = pdf.stem
    if pages:
        stem = f"{stem}_pages-{''.join(str(pages).split())}"
    return pdf.parent / f"{stem}{BUNDLE_SUFFIX}"


def converted_epub_path(pdf_path, pages=None):
    return Path(job.converted_epub_path(str(pdf_path), pages))


def fresh_bundle_path(pdf_path, pages=None):
    """The first `<name>_book-N` that does not exist: a new bundle, beside the old."""
    base = book_bundle_path(pdf_path, pages)
    number = 2
    while True:
        candidate = base.with_name(f"{base.name}-{number}")
        if not candidate.exists():
            return candidate
        number += 1


def check_datalab(parser, confirmed, environ=None):
    """Datalab only with a key and an explicit confirmation; never by default."""
    if parser != DATALAB_PARSER:
        return
    environ = os.environ if environ is None else environ
    if not confirmed:
        raise PipelineError(DATALAB_NEEDS_CONSENT, stage="extract")
    if not (environ.get(job.DATALAB_KEY_VARIABLE) or "").strip():
        raise PipelineError(
            DATALAB_NEEDS_KEY.format(variable=job.DATALAB_KEY_VARIABLE), stage="extract"
        )


def _pandoc(explicit):
    try:
        return find_pandoc(explicit)
    except PipelineError as err:
        if err.detail != PANDOC_REQUIRED:
            raise
        raise PipelineError(PANDOC_ON_PATH) from err


def _pages_without_text(pdf, pages, reader):
    report = reader(pdf, pages)
    return list(report[0])


def sample_pdf(
    pdf_path,
    pages=None,
    *,
    parser=PDF_PARSER,
    ocr=False,
    ocr_lang=None,
    device=None,
    pandoc=None,
    quiet=False,
    page_count=job.pdf_page_count,
    text_layer=None,
    prepare_stage=prepare,
):
    """Extract at most two pages, locally, into the sample's own bundle.

    Returns `(bundle, summary)`. Reads no key, builds no translator and
    writes no EPUB; the bundle it fills is `<stem>_amostra-<pages>_book`.
    """
    pdf = Path(pdf_path)
    if source_kind(pdf) != "pdf":
        raise PipelineError("the sample reads a PDF", stage="extract")
    if parser != PDF_PARSER:
        raise PipelineError(SAMPLE_LOCAL_ONLY, stage="extract")
    spec = pages or job.default_sample_pages(page_count(pdf))
    numbers = job.page_numbers(spec)
    if numbers is None:
        parse_pages(spec)  # raises the harness's own sentence
    if len(set(numbers)) > job.SAMPLE_MAX_PAGES:
        raise PipelineError(
            SAMPLE_TOO_LONG.format(
                limit=job.SAMPLE_MAX_PAGES, spec=spec, count=len(set(numbers))
            ),
            stage="extract",
        )
    parse_ocr_lang(ocr_lang)
    executable = _pandoc(pandoc)
    if ocr:
        check_ocr_engine("auto")
    bundle = Bundle(sample_bundle_path(pdf, spec))
    if not bundle.root.exists():
        bundle.create()
    prepare_stage(
        bundle,
        pdf,
        pandoc=executable,
        device=device_for(device),
        pages=spec,
        ocr=ocr,
        ocr_lang=ocr_lang,
        formula_images=True,
        progress=not quiet,
    )
    reader = text_layer
    if reader is None:
        from .pdf_common import text_layer_report as reader
    missing = [] if ocr else _pages_without_text(pdf, spec, reader)
    text = bundle.source.read_text(encoding="utf-8") if bundle.source.is_file() else ""
    summary = job.summarize_markdown(text)
    summary["pages"] = spec
    summary["pages_without_text"] = missing
    summary["alerts"] = (
        [job.pages_without_text_message(missing, ocr)] if missing else []
    ) + list((bundle.read_manifest().get("limitations") or [])[:10])
    bundle.update_manifest(sample={"pages": spec, "final": False})
    return bundle, summary


def convert_pdf(
    pdf_path,
    *,
    pages=None,
    parser=PDF_PARSER,
    ocr=False,
    ocr_lang=None,
    device=None,
    language=None,
    pandoc=None,
    quiet=False,
    confirm_datalab=False,
    new_bundle=False,
    keep_edited_source=False,
    output_dir=None,
    environ=None,
    text_layer=None,
    prepare_stage=prepare,
    figure_stage=render_figures,
    export_stage=export_converted_epub,
):
    """Extract (or reuse) a bundle and package `source.md` as `*_converted.epub`.

    Returns the path of the copy beside the PDF (or in `output_dir`). The
    stage functions are parameters so the routing can be tested without a
    parser or Pandoc, as `to_epub.pdf_to_epub` does.
    """
    pdf = Path(pdf_path)
    kind = source_kind(pdf)
    parser = parser or PDF_PARSER
    typed = SimpleNamespace(
        pdf_ocr=ocr, ocr_lang=ocr_lang, device=device, formula_images=True
    )
    flags = docling_only_flags(typed)
    if (flags or pages) and kind != "pdf":
        raise PipelineError("page and OCR options apply to a PDF only", stage="extract")
    if flags and parser == DATALAB_PARSER:
        raise PipelineError(PDF_PARSER_DOCLING_ONLY.format(flags=flags))
    check_datalab(parser, confirm_datalab, environ)
    executable = _pandoc(pandoc)
    parse_pages(pages)
    parse_ocr_lang(ocr_lang)
    if ocr and parser == PDF_PARSER:
        check_ocr_engine("auto")

    root = fresh_bundle_path(pdf, pages) if new_bundle else book_bundle_path(pdf, pages)
    bundle = Bundle(root)
    if keep_edited_source:
        if not (bundle.source.is_file() and bundle.manifest_path.is_file()):
            raise PipelineError(EDITED_WITHOUT_BUNDLE.format(bundle=bundle.root))
        print(f"Using the existing source.md in {bundle.root} as it is.")
    else:
        if parser == PDF_PARSER and not ocr and kind == "pdf":
            reader = text_layer
            if reader is None:
                from .pdf_common import text_layer_report as reader
            missing = _pages_without_text(pdf, pages, reader)
            if missing:
                raise PipelineError(
                    SCANNED_PAGES.format(pages=", ".join(map(str, missing))),
                    stage="extract",
                )
        if not bundle.root.exists():
            bundle.create()
        try:
            prepare_stage(
                bundle,
                pdf,
                pandoc=executable,
                device=device_for(device),
                pages=pages,
                ocr=ocr,
                ocr_lang=ocr_lang,
                formula_images=True,
                progress=not quiet,
                **({"parser": parser} if parser != PDF_PARSER else {}),
            )
        except PipelineError as err:
            if "was edited after extraction" in err.detail or (
                "no record of the source.md" in err.detail
            ):
                print(f"{job.SOURCE_EDITED_PREFIX} {bundle.root}")
            raise
        figure_stage(bundle, pdf, FIGURE_POLICY_DEFAULT)

    built = export_stage(bundle, pandoc=executable, language=language)
    destination = (
        Path(output_dir) / converted_epub_path(pdf, pages).name
        if output_dir
        else converted_epub_path(pdf, pages)
    )
    return publish_copy(built, destination)


def publish_copy(built, destination):
    """Copy the validated book to `destination` through a sibling and a rename."""
    destination = Path(destination)
    partial = None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(
            dir=destination.parent, prefix=f"{destination.name}.", suffix=".part"
        )
        os.close(handle)
        partial = Path(name)
        shutil.copyfile(built, partial)
        shutil.copymode(built, partial)
        os.replace(partial, destination)
    except OSError as err:
        if partial is not None:
            partial.unlink(missing_ok=True)
        raise PipelineError(
            f"could not save {destination}: {err}", stage="convert"
        ) from err
    return destination


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m book_maker.pipeline.pdf_convert",
        description="PDF -> EPUB without translating, and the 2-page local sample.",
    )
    parser.add_argument("--book_name", help="the PDF")
    parser.add_argument("--mode", choices=(job.MODE_SAMPLE, job.MODE_CONVERT))
    parser.add_argument(
        "--pdf-parser", dest="pdf_parser", default=PDF_PARSER, choices=job.PARSERS
    )
    parser.add_argument("--pages")
    parser.add_argument("--pdf-ocr", dest="pdf_ocr", action="store_true")
    parser.add_argument("--ocr-lang", dest="ocr_lang")
    parser.add_argument("--device")
    parser.add_argument("--language", help="the book's own language tag (optional)")
    parser.add_argument("--pandoc")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument(
        "--confirm-datalab", dest="confirm_datalab", action="store_true"
    )
    parser.add_argument("--new-bundle", dest="new_bundle", action="store_true")
    parser.add_argument(
        "--keep-edited-source", dest="keep_edited_source", action="store_true"
    )
    parser.add_argument("--output-dir", dest="output_dir")
    parser.add_argument(
        "--check",
        action="store_true",
        help="report the missing requirements as JSON and exit",
    )
    return parser.parse_args(argv)


def main(argv=None):
    options = parse_args(argv)
    if options.check:
        report = job.preflight_pdf_route(options.pdf_parser, pandoc_path=options.pandoc)
        print(json.dumps(report.to_dict(), ensure_ascii=False))
        return 0
    if not options.book_name or not options.mode:
        print("Error: --book_name and --mode are required")
        return 2
    if not os.path.isfile(options.book_name):
        print(f"Error: the book {options.book_name!r} does not exist.")
        return 2
    try:
        if options.mode == job.MODE_SAMPLE:
            bundle, summary = sample_pdf(
                options.book_name,
                options.pages,
                parser=options.pdf_parser,
                ocr=options.pdf_ocr,
                ocr_lang=options.ocr_lang,
                device=options.device,
                pandoc=options.pandoc,
                quiet=options.quiet,
            )
            print(f"{job.SAMPLE_SOURCE_PREFIX} {bundle.source}")
            print(
                f"{job.SAMPLE_SUMMARY_PREFIX} {json.dumps(summary, ensure_ascii=False)}"
            )
            return 0
        destination = convert_pdf(
            options.book_name,
            pages=options.pages,
            parser=options.pdf_parser,
            ocr=options.pdf_ocr,
            ocr_lang=options.ocr_lang,
            device=options.device,
            language=options.language,
            pandoc=options.pandoc,
            quiet=options.quiet,
            confirm_datalab=options.confirm_datalab,
            new_bundle=options.new_bundle,
            keep_edited_source=options.keep_edited_source,
            output_dir=options.output_dir,
        )
        print(f"{job.SAVED_PREFIX} {destination}")
        return 0
    except PipelineError as err:
        detail = f"{err.stage} failed: {err.detail}" if err.stage else err.detail
        print(f"Error: {detail}")
        return 1
    except KeyboardInterrupt:
        print("Interrupted. No book was written; rerun to resume from the bundle.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
