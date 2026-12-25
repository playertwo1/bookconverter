"""PDF -> EPUB jobs for the Windows GUI: typed settings, commands, checks.

Everything here is plain Python with no Tk, no docling and no network, so the
GUI's queue, its command lines and its pre-checks can be tested without any
of them. The heavy work runs in a child process started from an argv list
(`book_maker.pipeline.pdf_convert`, or `make_book.py --to-epub` for the
translated edition); this module only decides what to ask and reads back
what the child said.

Nothing secret is stored or printed: a Datalab key is read by the child from
its own environment and never appears in a setting, an argv or a log line.
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

MODE_SAMPLE = "sample"
MODE_CONVERT = "convert"
MODE_TRANSLATE = "translate"
MODES = (MODE_SAMPLE, MODE_CONVERT, MODE_TRANSLATE)
MODE_LABELS = {
    MODE_SAMPLE: "Testar ate 2 paginas (so extracao local)",
    MODE_CONVERT: "Converter sem traduzir",
    MODE_TRANSLATE: "Converter e traduzir (EPUB bilingue)",
}

PARSER_DOCLING = "docling"
PARSER_DATALAB = "datalab"
PARSERS = (PARSER_DOCLING, PARSER_DATALAB)

SAMPLE_MAX_PAGES = 2
PANDOC_MIN_VERSION = (3, 1, 12)
DATALAB_KEY_VARIABLE = "DATALAB_API_KEY"

# What the child prints for the GUI to read back (one per line).
SAVED_PREFIX = "Converted book saved:"
BILINGUAL_EPUB_SAVED_PREFIX = "Bilingual EPUB saved beside the source file:"
SAMPLE_SOURCE_PREFIX = "BBM_SAMPLE_SOURCE:"
SAMPLE_SUMMARY_PREFIX = "BBM_SAMPLE_SUMMARY:"
SOURCE_EDITED_PREFIX = "BBM_SOURCE_EDITED:"

PAGES_SPEC = re.compile(r"^\s*\d+\s*(?:-\s*\d+\s*)?(?:,\s*\d+\s*(?:-\s*\d+\s*)?)*$")
LANG_SPEC = re.compile(r"^[A-Za-z0-9_\-]{2,20}$")


@dataclass(frozen=True)
class PdfEpubSettings:
    """What one PDF in the queue was asked to do. Typed, per item, persisted."""

    mode: str = MODE_CONVERT
    parser: str = PARSER_DOCLING
    pages: str = ""
    ocr: bool = False
    ocr_lang: str = ""
    source_language: str = ""

    def to_dict(self):
        return {
            "mode": self.mode,
            "parser": self.parser,
            "pages": self.pages,
            "ocr": bool(self.ocr),
            "ocr_lang": self.ocr_lang,
            "source_language": self.source_language,
        }

    @classmethod
    def from_dict(cls, data):
        """The settings a queue entry carries; None for a job from before them.

        A bad value is dropped to its default rather than trusted: the queue
        file is read from disk and a hand edit must not reach a command line.
        """
        if not isinstance(data, dict):
            return None
        mode = data.get("mode")
        parser = data.get("parser")
        pages = data.get("pages")
        lang = data.get("ocr_lang")
        source_language = data.get("source_language")
        return cls(
            mode=mode if mode in MODES else MODE_CONVERT,
            parser=parser if parser in PARSERS else PARSER_DOCLING,
            pages=(
                pages.strip()
                if isinstance(pages, str) and PAGES_SPEC.match(pages)
                else ""
            ),
            ocr=bool(data.get("ocr", False)),
            ocr_lang=lang.strip() if isinstance(lang, str) and _langs_ok(lang) else "",
            source_language=(
                source_language.strip()
                if isinstance(source_language, str)
                and LANG_SPEC.match(source_language.strip())
                else ""
            ),
        )


def _langs_ok(value):
    parts = [part.strip() for part in value.split(",") if part.strip()]
    return bool(parts) and all(LANG_SPEC.match(part) for part in parts)


def is_pdf(path):
    return str(path).lower().endswith(".pdf")


def default_sample_pages(page_count=None):
    """`1-2`, or `1` when the file has a single page (or none could be counted)."""
    if page_count is not None and page_count <= 1:
        return "1"
    return f"1-{SAMPLE_MAX_PAGES}"


_PAGE_OBJECT_RE = re.compile(rb"/Type\s*/Page(?![A-Za-z])")
_PAGE_SCAN_CHUNK_SIZE = 65536
_PAGE_SCAN_OVERLAP = 128


def pdf_page_count(path):
    """The number of pages, or None when it cannot be told.

    pypdfium2 when the PDF extra is installed; otherwise a count of the page
    objects named in the file, which is exact for ordinary files and only
    advisory for the rest (it is used for the sample default, never to refuse).
    """
    try:
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(str(path))
        try:
            return len(document)
        finally:
            document.close()
    except Exception:
        pass
    found = 0
    carry = b""
    try:
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(_PAGE_SCAN_CHUNK_SIZE)
                if not chunk:
                    if carry:
                        found += len(_PAGE_OBJECT_RE.findall(carry))
                    break
                buf = carry + chunk
                safe_limit = max(0, len(buf) - _PAGE_SCAN_OVERLAP)
                next_carry_start = safe_limit
                for match in _PAGE_OBJECT_RE.finditer(buf):
                    if match.start() >= safe_limit:
                        break
                    if match.end() == len(buf):
                        next_carry_start = match.start()
                        break
                    found += 1
                carry = buf[next_carry_start:]
    except OSError:
        return None
    return found or None


def page_numbers(spec):
    """Every page a selection names, from 1, or None when it does not parse."""
    if not spec or not PAGES_SPEC.match(spec):
        return None
    numbers = []
    for part in spec.split(","):
        first, _, last = part.partition("-")
        start = int(first)
        end = int(last) if last.strip() else start
        if start < 1 or end < start:
            return None
        numbers.extend(range(start, end + 1))
    return numbers


def validate_settings(
    settings, *, page_count=None, environ=None, datalab_confirmed=False
):
    """The reasons these settings cannot run, in Portuguese; empty when they can."""
    problems = []
    environ = os.environ if environ is None else environ
    if settings.pages and page_numbers(settings.pages) is None:
        problems.append(
            f"Paginas '{settings.pages}' invalidas: use numeros a partir de 1, "
            f"como 1-2 ou 1,3,5-7."
        )
    if settings.mode == MODE_SAMPLE:
        numbers = page_numbers(settings.pages) if settings.pages else None
        if numbers is not None and len(set(numbers)) > SAMPLE_MAX_PAGES:
            problems.append(f"A amostra aceita no maximo {SAMPLE_MAX_PAGES} paginas.")
        if page_count is not None and numbers and max(numbers) > page_count:
            problems.append(
                f"O PDF tem {page_count} pagina(s); a pagina {max(numbers)} nao existe."
            )
        if settings.parser == PARSER_DATALAB:
            problems.append(
                "A amostra roda so localmente (Docling): o Datalab nao garante enviar "
                "apenas as paginas escolhidas, entao nao e usado no teste."
            )
    if settings.ocr and settings.parser == PARSER_DATALAB:
        problems.append(
            "As opcoes de OCR sao do Docling local; nao se aplicam ao Datalab."
        )
    if settings.parser == PARSER_DATALAB and settings.mode != MODE_SAMPLE:
        if not (environ.get(DATALAB_KEY_VARIABLE) or "").strip():
            problems.append(
                f"O Datalab exige a chave na variavel de ambiente {DATALAB_KEY_VARIABLE}; "
                f"nenhuma chave e guardada pelo programa. Nada foi enviado."
            )
        if not datalab_confirmed:
            problems.append(
                "O Datalab envia o PDF a um servico externo, com cobranca por pagina. "
                "Confirme o envio deste arquivo; sem confirmacao nada e enviado."
            )
    return problems


def datalab_confirmation_text(pdf_path, settings, page_count=None):
    """What the confirmation dialog must say: destination, scope and cost."""
    scope = (
        f"paginas {settings.pages}"
        if settings.pages
        else (f"todas as {page_count} paginas" if page_count else "todas as paginas")
    )
    return (
        f"O arquivo '{os.path.basename(pdf_path)}' ({scope}) sera ENVIADO ao servico "
        f"Datalab (Convert API, datalab.to), que cobra por pagina. Nada e enviado "
        f"sem esta confirmacao e o Datalab nunca e usado como reserva automatica. "
        f"Enviar?"
    )


def translate_confirmation_text(language, provider, model, remote=True):
    """What the translate confirmation must say: language, provider, model, cost."""
    where = (
        "Trechos do livro serao ENVIADOS ao provedor escolhido e podem gerar custo "
        "(nao ha estimativa de preco confiavel)."
        if remote
        else "A traducao roda neste computador."
    )
    return (
        f"Converter e traduzir.\nIdioma de destino: {language or '?'}\n"
        f"Provedor: {provider or '?'}\nModelo: {model or '(padrao)'}\n\n{where}\n"
        f"A extracao do PDF e local; isso nao torna a traducao local.\n\nContinuar?"
    )


# ----------------------------------------------------------------------------
# Commands (argv lists, never a shell string)
# ----------------------------------------------------------------------------
def build_pdf_epub_command(
    python_exe,
    pdf_path,
    settings,
    *,
    new_bundle=False,
    keep_edited_source=False,
    datalab_confirmed=False,
    output_dir=None,
):
    """argv for the sample and the plain conversion (`pdf_convert`).

    `pdf_path` and every other value is one argv element: spaces and accents
    in a Windows path need no quoting because no shell reads them.
    """
    if settings.mode not in (MODE_SAMPLE, MODE_CONVERT):
        raise ValueError("a traducao usa o comando de traducao, nao este")
    cmd = [
        python_exe,
        "-m",
        "book_maker.pipeline.pdf_convert",
        "--book_name",
        str(pdf_path),
        "--mode",
        settings.mode,
        "--pdf-parser",
        settings.parser,
    ]
    if settings.pages:
        cmd += ["--pages", settings.pages]
    if settings.ocr:
        cmd.append("--pdf-ocr")
        if settings.ocr_lang:
            cmd += ["--ocr-lang", settings.ocr_lang]
    if settings.source_language:
        cmd += ["--language", settings.source_language]
    if new_bundle:
        cmd.append("--new-bundle")
    if keep_edited_source:
        cmd.append("--keep-edited-source")
    if datalab_confirmed and settings.parser == PARSER_DATALAB:
        cmd.append("--confirm-datalab")
    if output_dir:
        cmd += ["--output-dir", str(output_dir)]
    return cmd


def pdf_route_args(settings):
    """The `--to-epub` route's own flags for a translated edition."""
    args = ["--to-epub", "--pdf-parser", settings.parser]
    if settings.pages:
        args += ["--pages", settings.pages]
    if settings.ocr:
        args.append("--pdf-ocr")
        if settings.ocr_lang:
            args += ["--ocr-lang", settings.ocr_lang]
    source_language = (settings.source_language or "").strip()
    if source_language:
        args += ["--source_lang", source_language]
    return args


def redact_proxy_url(url):
    """Mask embedded userinfo credentials (user:pass@) in a proxy URL for logs."""
    raw = str(url or "")
    if "@" not in raw:
        return raw
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return "***"
    if "@" not in parsed.netloc:
        return "***" if not parsed.scheme else raw
    userinfo, hostport = parsed.netloc.rsplit("@", 1)
    if not hostport:
        return "***"
    masked_userinfo = "***:***" if ":" in userinfo else "***"
    return urlunsplit(
        (
            parsed.scheme,
            f"{masked_userinfo}@{hostport}",
            parsed.path,
            parsed.query,
            parsed.fragment,
        )
    )


def redact_command(cmd):
    """The command as it may be logged: key values and proxy credentials are masked."""
    masked = []
    hide = False
    mask_proxy = False
    for token in cmd:
        if hide:
            masked.append("***")
            hide = False
            continue
        if mask_proxy:
            masked.append(redact_proxy_url(token))
            mask_proxy = False
            continue
        if token in ("--key", "--img-key", "--openai_key", "--api_key"):
            masked.append(token)
            hide = True
            continue
        if token in ("--proxy", "-p"):
            masked.append(token)
            mask_proxy = True
            continue
        if "=" in token:
            flag, val = token.split("=", 1)
            if flag in ("--key", "--img-key", "--openai_key", "--api_key"):
                masked.append(flag + "=***")
                continue
            if flag in ("--proxy", "-p"):
                masked.append(flag + "=" + redact_proxy_url(val))
                continue
        masked.append(token)
    return masked


def child_environment(base_env, settings, *, datalab_key_source=None):
    """The child's environment: UTF-8, and no secret it was not meant to see.

    The Datalab key stays in the variable it already lives in; it is never
    copied from a setting. For a docling run the variable is removed, so a
    local extraction cannot reach the hosted engine by accident.
    """
    env = dict(base_env)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    if settings.parser != PARSER_DATALAB:
        env.pop(DATALAB_KEY_VARIABLE, None)
    return env


# ----------------------------------------------------------------------------
# Reading back what the child said
# ----------------------------------------------------------------------------
def parse_saved_line(line):
    text = (line or "").strip()
    for prefix in (SAVED_PREFIX, BILINGUAL_EPUB_SAVED_PREFIX):
        if text.startswith(prefix):
            return text[len(prefix) :].strip() or None
    return None


def parse_sample_line(line):
    """`('source', path)`, `('summary', dict)` or None."""
    text = (line or "").strip()
    if text.startswith(SAMPLE_SOURCE_PREFIX):
        return "source", text[len(SAMPLE_SOURCE_PREFIX) :].strip()
    if text.startswith(SAMPLE_SUMMARY_PREFIX):
        try:
            return "summary", json.loads(text[len(SAMPLE_SUMMARY_PREFIX) :])
        except ValueError:
            return None
    return None


def is_source_edited_line(line):
    return (line or "").strip().startswith(SOURCE_EDITED_PREFIX)


def _selection_stem(pdf_path, pages=None):
    stem, _ = os.path.splitext(os.path.basename(pdf_path))
    if pages:
        compact = "".join(str(pages).split())
        if compact:
            stem = f"{stem}_pages-{compact}"
    return stem


def converted_epub_path(pdf_path, pages=None):
    """`<stem>_converted.epub` beside the PDF (a page selection gets its own)."""
    return os.path.join(
        os.path.dirname(os.path.abspath(pdf_path)),
        f"{_selection_stem(pdf_path, pages)}_converted.epub",
    )


def bilingual_epub_path(pdf_path, pages=None):
    """`<stem>_bilingual.epub` beside the PDF (a page selection gets its own)."""
    return os.path.join(
        os.path.dirname(os.path.abspath(pdf_path)),
        f"{_selection_stem(pdf_path, pages)}_bilingual.epub",
    )


def sample_bundle_path(pdf_path, pages):
    """The sample's own directory: never the book's bundle, never a final book."""
    stem, _ = os.path.splitext(os.path.basename(pdf_path))
    suffix = "".join(str(pages).split()) if pages else "1-2"
    return os.path.join(
        os.path.dirname(os.path.abspath(pdf_path)), f"{stem}_amostra-{suffix}_book"
    )


def summarize_markdown(text):
    """What a sample's `source.md` holds: headings, figures, tables, formulas."""
    headings = []
    images = tables = formulas = 0
    in_code = False
    previous_pipe = False
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if re.match(r"^#{1,6}\s+\S", stripped):
            headings.append(stripped)
        images += len(re.findall(r"!\[[^\]]*\]\([^)]+\)", stripped))
        if stripped.startswith("<table"):
            tables += 1
        is_pipe = stripped.startswith("|") and stripped.endswith("|")
        if is_pipe and not previous_pipe:
            tables += 1
        previous_pipe = is_pipe
        if stripped.startswith("$$") or re.search(r"\$[^$\n]+\$", stripped):
            formulas += 1
    return {
        "headings": len(headings),
        "heading_titles": headings[:10],
        "images": images,
        "tables": tables,
        "formulas": formulas,
        "characters": len((text or "").strip()),
    }


# ----------------------------------------------------------------------------
# Pre-checks: what is missing, said plainly, installing nothing
# ----------------------------------------------------------------------------
@dataclass
class Missing:
    name: str
    how: str
    size: str = ""

    def line(self):
        extra = f" (tamanho aproximado: {self.size})" if self.size else ""
        return f"- {self.name}: {self.how}{extra}"


@dataclass
class PreflightReport:
    missing: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.missing

    def to_dict(self):
        return {
            "missing": [vars(item) for item in self.missing],
            "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            missing=[Missing(**item) for item in (data or {}).get("missing", [])],
            notes=list((data or {}).get("notes", [])),
        )

    def text(self):
        if self.ok:
            return "Requisitos do PDF conferidos: tudo pronto."
        lines = ["Falta o seguinte (nada foi instalado nem baixado):"]
        lines += [item.line() for item in self.missing]
        return "\n".join(lines)


def docling_model_dirs(environ=None, home=None):
    """Where docling's models may live: its override first, then the HF cache."""
    environ = os.environ if environ is None else environ
    home = home or os.path.expanduser("~")
    dirs = []
    explicit = environ.get("DOCLING_ARTIFACTS_PATH")
    if explicit:
        dirs.append(explicit)
    hub = environ.get("HF_HUB_CACHE") or os.path.join(
        environ.get("HF_HOME") or os.path.join(home, ".cache", "huggingface"), "hub"
    )
    dirs.append(hub)
    return dirs


def docling_models_present(environ=None, home=None):
    for directory in docling_model_dirs(environ, home):
        if not os.path.isdir(directory):
            continue
        try:
            names = os.listdir(directory)
        except OSError:
            continue
        if directory.endswith("hub") or os.sep + "hub" in directory:
            if any(
                n.startswith(("models--docling-project", "models--ds4sd"))
                for n in names
            ):
                return True
        elif names:
            return True
    return False


def pandoc_version_of(executable, runner=subprocess.run):
    try:
        result = runner(
            [executable, "--version"], capture_output=True, text=True, timeout=30
        )
    except Exception:
        return None
    first = (result.stdout or "").splitlines()[:1]
    match = re.search(
        r"(\d+)\.(\d+)(?:\.(\d+))?(?:\.(\d+))?", first[0] if first else ""
    )
    if not match:
        return None
    return tuple(int(part or 0) for part in match.groups())


def preflight_pdf_route(
    parser=PARSER_DOCLING,
    *,
    find_spec=importlib.util.find_spec,
    which=shutil.which,
    environ=None,
    home=None,
    pandoc_runner=subprocess.run,
    pandoc_path=None,
):
    """Check the PDF extra, docling's models and Pandoc >= 3.1.12.

    Installs nothing, downloads nothing and asks for no privilege: it only
    says what is absent. Runs in the interpreter the conversion will use
    (`pdf_convert --check`), because the GUI's own Python need not be it.
    """
    report = PreflightReport()
    environ = os.environ if environ is None else environ
    if parser == PARSER_DOCLING:
        for module, label in (("docling", "docling"), ("pypdfium2", "pypdfium2")):
            if find_spec(module) is None:
                report.missing.append(
                    Missing(
                        f"Extra PDF ({label})",
                        "instale pelo guia docs/en/installation-pdf.md "
                        "(requirements-pdf-cpu.txt)",
                    )
                )
                break
        else:
            if not docling_models_present(environ, home):
                report.missing.append(
                    Missing(
                        "Modelos do Docling",
                        "ainda nao baixados; a primeira extracao os busca na internet "
                        "(rode o guia de instalacao do PDF antes, de forma deliberada)",
                    )
                )
    executable = pandoc_path or which("pandoc")
    if not executable:
        report.missing.append(
            Missing(
                "Pandoc", "instale a versao 3.1.12 ou mais nova (pandoc.org/installing)"
            )
        )
    else:
        found = pandoc_version_of(executable, pandoc_runner)
        if found is None or found < PANDOC_MIN_VERSION:
            shown = ".".join(map(str, found)) if found else "desconhecida"
            report.missing.append(
                Missing(
                    "Pandoc",
                    f"versao {shown} e antiga demais; use 3.1.12 ou mais nova",
                )
            )
    report.notes.append(
        "A extracao local nao e traducao local: se o provedor de traducao for remoto, "
        "os trechos sao enviados a ele."
    )
    return report


def pages_without_text_message(pages, ocr_enabled):
    """Which pages have no readable text, and what to do about it."""
    if not pages:
        return ""
    shown = ", ".join(str(p) for p in pages)
    if ocr_enabled:
        return f"Paginas sem camada de texto lidas por OCR: {shown}."
    return (
        f"Paginas sem texto legivel (escaneadas): {shown}. O livro ficaria incompleto: "
        f"marque 'Ativar OCR' (e o idioma) para le-las."
    )


def safe_copy_target(source, folder):
    """`(destination, conflict)` for delivering a book to a chosen folder."""
    destination = os.path.join(os.path.abspath(folder), os.path.basename(source))
    return destination, os.path.exists(destination)


def deliver_copy(source, folder, *, overwrite=False):
    """Copy a finished book into `folder`, safely. Returns the new path.

    Written beside the destination under a temporary name and renamed over
    it only when complete, so a copy that dies halfway leaves nothing under
    the name a reader opens. An existing file is never replaced unless the
    caller, having asked the user, says `overwrite`; the source is untouched.
    """
    import tempfile

    if not os.path.isfile(source) or os.path.getsize(source) == 0:
        raise FileNotFoundError(source)
    os.makedirs(folder, exist_ok=True)
    destination, conflict = safe_copy_target(source, folder)
    if os.path.abspath(source) == destination:
        return destination
    if conflict and not overwrite:
        raise FileExistsError(destination)
    handle, partial = tempfile.mkstemp(
        dir=os.path.dirname(destination),
        prefix=os.path.basename(destination) + ".",
        suffix=".part",
    )
    os.close(handle)
    try:
        shutil.copyfile(source, partial)
        os.replace(partial, destination)
    except OSError:
        try:
            os.unlink(partial)
        except OSError:
            pass
        raise
    return destination
