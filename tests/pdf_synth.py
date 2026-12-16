"""Synthetic PDFs and fake adapters for the PDF -> EPUB tests.

The files are small, valid-enough PDFs written byte by byte: a `digital` page
carries a text operator, a `scan` page only a picture. Nothing here needs
pypdfium2, docling or Pandoc; `text_layer` is the stand-in for
`pdf_common.text_layer_report` and reads the same marks back out of the file.
"""

import re

DIGITAL = "digital"
SCAN = "scan"


def make_pdf(path, kinds=(DIGITAL,)):
    """Write a PDF whose pages are of the given kinds; returns the path."""
    objects = []
    count = len(kinds)
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(count))
    objects.append("<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {count} >>")
    for index, kind in enumerate(kinds):
        content_id = 4 + 2 * index
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {content_id} 0 R >>"
        )
        if kind == DIGITAL:
            stream = f"BT /F1 12 Tf 72 700 Td (Chapter text on page {index + 1}) Tj ET"
        else:
            stream = "q 612 0 0 792 0 0 cm /Im1 Do Q % scan-only page"
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out = ["%PDF-1.7"]
    for number, body in enumerate(objects, start=1):
        out.append(f"{number} 0 obj\n{body}\nendobj")
    out.append("trailer\n<< /Root 1 0 R >>\n%%EOF")
    data = "\n".join(out).encode("latin-1")
    path.write_bytes(data)
    return path


def text_layer(pdf_path, pages=None):
    """`(pages without text, pages examined)` read back from a synthetic PDF."""
    with open(pdf_path, "rb") as f:
        data = f.read().decode("latin-1")
    streams = re.findall(r"stream\n(.*?)\nendstream", data, re.S)
    wanted = None
    if pages:
        wanted = set()
        for part in str(pages).split(","):
            first, _, last = part.partition("-")
            wanted.update(range(int(first), int(last or first) + 1))
    missing, examined = [], 0
    for number, stream in enumerate(streams, start=1):
        if wanted is not None and number not in wanted:
            continue
        examined += 1
        if " Tj" not in stream:
            missing.append(number)
    return (missing, examined)


class LlmCounter:
    """A provider that must never be asked: every call is counted and refused."""

    def __init__(self):
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise AssertionError("an LLM request was made")
