"""Tests for export-stage language normalization, TOC lang spans, heading classes, and table CSS."""

import importlib.util
import sys
import xml.etree.ElementTree as ElementTree
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from pipeline_helpers import (  # noqa: E402
    FakeTranslator,
    pandoc_or_skip,
    register_fake_format,
    write_fixture,
)

from book_maker.pipeline.bundle import Bundle  # noqa: E402
from book_maker.pipeline.epub_export import CSS_SOURCE, export_epub  # noqa: E402
from book_maker.pipeline.importer import import_markdown  # noqa: E402
from book_maker.pipeline.translate import (  # noqa: E402
    FORMATTER_VERSION,
    normalize_language_tag,
    translate_bundle,
)

XHTML_NS = "http://www.w3.org/1999/xhtml"
OPS_NS = "http://www.idpf.org/2007/ops"
OPF_NS = "http://www.idpf.org/2007/opf"
DC_NS = "http://purl.org/dc/elements/1.1/"
XML_NS = "http://www.w3.org/XML/1998/namespace"
MATHML_NS = "http://www.w3.org/1998/Math/MathML"

HARNESS = Path(__file__).resolve().parent.parent / "tools" / "pdf_to_book.py"


def _load_harness():
    spec = importlib.util.spec_from_file_location("pdf_to_book", HARNESS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def pandoc():
    return pandoc_or_skip()


@pytest.fixture
def fake_format(monkeypatch):
    return register_fake_format(monkeypatch)


def _opf_languages(epub_path):
    with zipfile.ZipFile(epub_path) as archive:
        opf_name = next(n for n in archive.namelist() if n.endswith(".opf"))
        root = ElementTree.fromstring(archive.read(opf_name))
    return [(el.text or "").strip() for el in root.iter(f"{{{DC_NS}}}language")]


def _xhtml_docs(epub_path):
    docs = {}
    with zipfile.ZipFile(epub_path) as archive:
        for name in archive.namelist():
            if name.endswith(".xhtml"):
                docs[name] = ElementTree.fromstring(archive.read(name))
    return docs


def _prepare_bundle(tmp_path, pandoc, text):
    book = write_fixture(tmp_path / "src", text)
    bundle = Bundle(tmp_path / "bundle").create()
    import_markdown(bundle, book, pandoc=pandoc)
    return bundle


def test_normalize_language_tag_rejects_auto_and_invalid_values():
    assert normalize_language_tag("en") == "en"
    assert normalize_language_tag("english") == "en"
    assert normalize_language_tag("zh-hans") == "zh-hans"
    assert normalize_language_tag("simplified chinese") == "zh-hans"
    assert normalize_language_tag("pt-BR") == "pt-BR"
    assert normalize_language_tag("zh-hant:Traditional Chinese") == "zh-hant"
    assert normalize_language_tag("auto") is None
    assert normalize_language_tag("AUTO") is None
    assert normalize_language_tag("") is None
    assert normalize_language_tag("   ") is None
    assert normalize_language_tag(None) is None
    assert normalize_language_tag("Klingon, but formal") is None
    assert normalize_language_tag("not valid:Foo") is None


def test_explicit_source_lang_stamps_roots_divs_credit_and_opf(
    tmp_path, pandoc, fake_format
):
    bundle = _prepare_bundle(
        tmp_path,
        pandoc,
        "# Chapter One\n\nFirst paragraph of prose.\n\n## Section\n\nSecond paragraph.\n",
    )
    translate_bundle(
        bundle,
        ["--api_format", "faketest", "--source_lang", "en", "--language", "zh-hans"],
        pandoc=pandoc,
    )
    manifest = bundle.read_manifest()
    assert FORMATTER_VERSION == 2
    assert manifest["translation"]["formatter"] == 2
    assert manifest["translation"]["source_lang"] == "en"

    export_epub(bundle, pandoc=pandoc)

    assert _opf_languages(bundle.epub) == ["zh-hans", "en"]

    docs = _xhtml_docs(bundle.epub)
    assert docs
    translation_divs = []
    credit_divs = []
    for root in docs.values():
        assert root.get("lang") == "en"
        assert root.get(f"{{{XML_NS}}}lang") == "en"
        for div in root.iter(f"{{{XHTML_NS}}}div"):
            classes = (div.get("class") or "").split()
            if "bbm-translation" in classes:
                translation_divs.append(div)
            if "bbm-translation-credit" in classes:
                credit_divs.append(div)

    assert len(translation_divs) == 4
    for div in translation_divs:
        assert div.get("lang") == "zh-hans"
        assert div.get(f"{{{XML_NS}}}lang") == "zh-hans"

    assert len(credit_divs) == 1
    assert credit_divs[0].get("lang") == "en"
    assert credit_divs[0].get(f"{{{XML_NS}}}lang") == "en"


def test_auto_source_lang_falls_back_to_und_and_omits_duplicate_or_und_in_opf(
    tmp_path, pandoc, fake_format
):
    bundle = _prepare_bundle(
        tmp_path,
        pandoc,
        "# Chapter One\n\nSome prose.\n",
    )
    translate_bundle(
        bundle,
        ["--api_format", "faketest", "--source_lang", "auto", "--language", "zh-hans"],
        pandoc=pandoc,
    )
    manifest = bundle.read_manifest()
    assert manifest["translation"].get("source_lang") is None

    export_epub(bundle, pandoc=pandoc)

    assert _opf_languages(bundle.epub) == ["zh-hans"]
    for root in _xhtml_docs(bundle.epub).values():
        assert root.get("lang") == "und"
        assert root.get(f"{{{XML_NS}}}lang") == "und"


def test_same_source_and_target_language_avoids_duplicate_dc_language(
    tmp_path, pandoc, fake_format
):
    bundle = _prepare_bundle(tmp_path, pandoc, "# Chapter One\n\nSome prose.\n")
    translate_bundle(
        bundle,
        ["--api_format", "faketest", "--source_lang", "en", "--language", "en"],
        pandoc=pandoc,
    )
    export_epub(bundle, pandoc=pandoc)
    assert _opf_languages(bundle.epub) == ["en"]


def test_invalid_source_language_override_never_stamps_invalid_bcp47(
    tmp_path, pandoc, fake_format
):
    bundle = _prepare_bundle(tmp_path, pandoc, "# Chapter One\n\nSome prose.\n")
    translate_bundle(
        bundle,
        ["--api_format", "faketest", "--language", "zh-hans"],
        pandoc=pandoc,
    )
    export_epub(bundle, pandoc=pandoc, source_language="Klingon, but formal")

    assert _opf_languages(bundle.epub) == ["zh-hans"]
    for root in _xhtml_docs(bundle.epub).values():
        assert root.get("lang") == "und"
        assert root.get(f"{{{XML_NS}}}lang") == "und"


def test_reexport_existing_v2_bundle_with_source_language_override_without_retranslation(
    tmp_path, pandoc, fake_format, monkeypatch
):
    """Existing FORMATTER_VERSION=2 bundles re-export cleanly without LLM calls."""
    bundle = _prepare_bundle(tmp_path, pandoc, "# Chapter One\n\nSome prose.\n")
    translate_bundle(
        bundle,
        ["--api_format", "faketest", "--language", "zh-hans"],
        pandoc=pandoc,
    )
    # Simulate a pre-upgrade v2 manifest with no `source_lang` key.
    manifest = bundle.read_manifest()
    manifest["translation"].pop("source_lang", None)
    assert manifest["translation"]["formatter"] == 2
    bundle.manifest_path.write_text(
        __import__("json").dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    def refuse(*args, **kwargs):
        raise AssertionError("re-export must not trigger translation")

    monkeypatch.setattr(FakeTranslator, "__init__", refuse)
    monkeypatch.setattr("book_maker.cli.main", refuse)

    # Re-export via the harness CLI with --source-lang override.
    harness = _load_harness()
    rc = harness.main(
        ["--pandoc", pandoc, "export", str(bundle.root), "--source-lang", "english"]
    )
    assert rc == 0
    assert _opf_languages(bundle.epub) == ["zh-hans", "en"]
    for root in _xhtml_docs(bundle.epub).values():
        assert root.get("lang") == "en"
        assert root.get(f"{{{XML_NS}}}lang") == "en"


def test_nav_xhtml_wraps_translated_labels_in_lang_span_preserving_mathml_and_em(
    tmp_path, pandoc
):
    bilingual = """# The Field {#field}

::: {.bbm-translation lang="zh-hans"}
*电场* 与 $\\mathbf{E}$
:::

Body prose.

## Untranslated Heading {#plain}

Body prose.
"""
    bundle = Bundle(tmp_path / "bundle").create()
    bundle.bilingual_markdown.write_text(bilingual, encoding="utf-8")
    export_epub(
        bundle,
        pandoc=pandoc,
        title="Physics",
        language="zh-hans",
        source_language="en",
    )

    docs = _xhtml_docs(bundle.epub)
    nav_root = docs["EPUB/nav.xhtml"]
    assert nav_root.get("lang") == "en"
    assert nav_root.get(f"{{{XML_NS}}}lang") == "en"

    toc = next(
        nav
        for nav in nav_root.iter(f"{{{XHTML_NS}}}nav")
        if "toc" in (nav.get(f"{{{OPS_NS}}}type") or "").split()
    )
    anchors = list(toc.iter(f"{{{XHTML_NS}}}a"))
    assert len(anchors) == 2

    field_anchor = anchors[0]
    spans = field_anchor.findall(f"{{{XHTML_NS}}}span")
    assert len(spans) == 1
    span = spans[0]
    assert span.get("lang") == "zh-hans"
    assert span.get(f"{{{XML_NS}}}lang") == "zh-hans"
    assert span.find(f"{{{XHTML_NS}}}em") is not None
    assert span.find(f".//{{{MATHML_NS}}}math") is not None

    # Untranslated heading gets no translation span.
    plain_anchor = anchors[1]
    assert plain_anchor.findall(f"{{{XHTML_NS}}}span") == []


def test_heading_translation_divs_receive_heading_and_level_classes_for_h1_to_h6(
    tmp_path, pandoc
):
    bilingual = """<!-- page 1 -->

# Heading One {#h1}

::: {.bbm-translation lang="zh-hans"}
标题一
:::

Body paragraph under H1.

::: {.bbm-translation lang="zh-hans"}
正文一段。
:::

## Heading Two {#h2}

::: {.bbm-translation lang="zh-hans"}
标题二
:::

### Heading Three {#h3}

::: {.bbm-translation lang="zh-hans"}
标题三
:::

#### Heading Four {#h4}

::: {.bbm-translation lang="zh-hans"}
标题四
:::

##### Heading Five {#h5}

::: {.bbm-translation lang="zh-hans"}
标题五
:::

###### Heading Six {#h6}

::: {.bbm-translation lang="zh-hans"}
标题六
:::

Body paragraph under H6.

::: {.bbm-translation lang="zh-hans"}
正文六段。
:::
"""
    bundle = Bundle(tmp_path / "bundle").create()
    bundle.bilingual_markdown.write_text(bilingual, encoding="utf-8")
    export_epub(
        bundle,
        pandoc=pandoc,
        title="Levels",
        language="zh-hans",
        source_language="en",
    )

    docs = _xhtml_docs(bundle.epub)
    found_levels = {}
    body_translation_classes = []
    for name, root in docs.items():
        if name.endswith("nav.xhtml"):
            continue
        for div in root.iter(f"{{{XHTML_NS}}}div"):
            classes = (div.get("class") or "").split()
            if "bbm-translation" not in classes:
                continue
            text = "".join(div.itertext()).strip()
            if text.startswith("标题"):
                assert "bbm-heading-translation" in classes
                level_classes = [c for c in classes if c.startswith("bbm-heading-h")]
                assert len(level_classes) == 1
                found_levels[level_classes[0]] = text
            else:
                assert "bbm-heading-translation" not in classes
                body_translation_classes.append(classes)

    assert found_levels == {
        "bbm-heading-h1": "标题一",
        "bbm-heading-h2": "标题二",
        "bbm-heading-h3": "标题三",
        "bbm-heading-h4": "标题四",
        "bbm-heading-h5": "标题五",
        "bbm-heading-h6": "标题六",
    }
    assert len(body_translation_classes) == 2


def test_wide_raw_html_table_and_css_rules_export_cleanly(tmp_path, pandoc):
    bilingual = """# Table Chapter {#tables}

::: {.bbm-translation lang="zh-hans"}
表格章节
:::

<table>
<thead>
<tr><th>Parameter</th><th>ConfigurationKeyIdentifierVeryLongTokenName</th><th>Value</th><th>Notes</th></tr>
</thead>
<tbody>
<tr><td>alpha</td><td>supercalifragilisticexpialidocious_parameter_identifier</td><td>0.001</td><td>Measured on narrow viewport</td></tr>
</tbody>
</table>

::: {.bbm-translation-credit}
Translated by fake-test-model, 2026.
:::
"""
    bundle = Bundle(tmp_path / "bundle").create()
    bundle.bilingual_markdown.write_text(bilingual, encoding="utf-8")
    export_epub(
        bundle,
        pandoc=pandoc,
        title="Tables",
        language="zh-hans",
        source_language="en",
    )

    css_text = CSS_SOURCE.read_text(encoding="utf-8")
    for required in (
        "div.bbm-heading-translation",
        "break-before: avoid",
        "page-break-before: avoid",
        "break-after: avoid",
        "page-break-after: avoid",
        "div.bbm-heading-h1",
        "div.bbm-heading-h6",
        "overflow-wrap: break-word",
        "word-wrap: break-word",
        "table-layout: auto",
        "overflow-x: auto",
        "@media (max-width: 600px)",
    ):
        assert required in css_text

    with zipfile.ZipFile(bundle.epub) as archive:
        css_entries = [n for n in archive.namelist() if n.endswith(".css")]
        assert css_entries
        packaged_css = archive.read(css_entries[0]).decode("utf-8")
        assert "div.bbm-heading-translation" in packaged_css
        assert "overflow-wrap: break-word" in packaged_css

        ch_docs = [
            archive.read(n).decode("utf-8")
            for n in archive.namelist()
            if n.endswith(".xhtml") and "ch" in n
        ]
        joined = "".join(ch_docs)
        assert "<table>" in joined
        assert "supercalifragilisticexpialidocious_parameter_identifier" in joined
