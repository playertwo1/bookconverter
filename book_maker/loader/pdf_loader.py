from contextlib import ExitStack, contextmanager
import html
import json
import os
import sys
import time
from pathlib import Path

from tqdm import tqdm

from book_maker.atomic import append_bytes, atomic_write_bytes
from book_maker.run_status import classify_exception, status_line
from book_maker.session_context import handoff_path
from book_maker.utils import prompt_config_to_kwargs

from .base_loader import BaseBookLoader

import fitz

from ebooklib import epub

PDF_LAYOUTS = ("top-bottom", "side-by-side")


def create_bilingual_pdf(pairs, out_path, title, layout="top-bottom"):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.pdfgen import canvas
    except Exception as e:
        print(f"pdf creation skipped: install reportlab first ({e})")
        return False

    if layout not in PDF_LAYOUTS:
        raise ValueError(f"unsupported pdf layout: {layout}")

    font = "Helvetica"
    ttf_path = Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf")
    try:
        if ttf_path.exists():
            font = "BBMArialUnicode"
            if font not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(font, str(ttf_path)))
        else:
            font = "STSong-Light"
            if font not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(UnicodeCIDFont(font))
    except Exception:
        font = "Helvetica"

    page_w, page_h = A4
    left = right = 46
    top = 52
    bottom = 46
    font_size = 9.5
    label_size = 8
    leading = 13
    max_w = page_w - left - right
    col_gap = 18
    col_w = (max_w - col_gap) / 2
    width_cache = {}

    def width(text, size=font_size):
        key = (text, size)
        if key not in width_cache:
            width_cache[key] = pdfmetrics.stringWidth(text, font, size)
        return width_cache[key]

    def wrap_line(line, line_w):
        line = line.replace("\t", "    ").rstrip()
        if not line:
            return [""]
        out, cur, cur_w = [], [], 0.0
        for ch in line:
            ch_w = width(ch)
            if cur and cur_w + ch_w > line_w:
                out.append("".join(cur).rstrip())
                cur = [] if ch == " " else [ch]
                cur_w = 0.0 if ch == " " else ch_w
            else:
                cur.append(ch)
                cur_w += ch_w
        if cur:
            out.append("".join(cur).rstrip())
        return out or [""]

    def wrap_text(text, line_w):
        lines = []
        for raw in str(text or "").splitlines() or [""]:
            lines.extend(wrap_line(raw, line_w))
        return lines

    c = canvas.Canvas(str(out_path), pagesize=A4)
    c.setTitle(title)
    page_no = 0

    def new_page():
        nonlocal page_no, y
        if page_no:
            c.showPage()
        page_no += 1
        c.setStrokeColor(colors.HexColor("#d9d9d9"))
        c.setLineWidth(0.4)
        c.line(left, page_h - 36, page_w - right, page_h - 36)
        c.line(left, 34, page_w - right, 34)
        c.setFillColor(colors.HexColor("#666666"))
        c.setFont(font, 8)
        header = title
        while width(header, 8) > max_w:
            header = header[:-4] + "..."
        c.drawString(left, page_h - 28, header)
        c.drawCentredString(page_w / 2, 22, str(page_no))
        c.setFillColor(colors.black)
        c.setFont(font, font_size)
        y = page_h - top

    def ensure(lines=1):
        if y - lines * leading < bottom:
            new_page()

    def draw_label(text, x):
        c.setFillColor(colors.HexColor("#666666"))
        c.setFont(font, label_size)
        c.drawString(x, y, text)
        c.setFillColor(colors.black)
        c.setFont(font, font_size)

    y = page_h - top
    new_page()

    for original, translated in pairs:
        if layout == "top-bottom":
            for label, text in (("Original", original), ("Translation", translated)):
                ensure(2)
                draw_label(label, left)
                y -= leading
                for line in wrap_text(text, max_w):
                    ensure()
                    if line:
                        c.drawString(left, y, line)
                    y -= leading
                y -= 4
            ensure()
            c.setStrokeColor(colors.HexColor("#eeeeee"))
            c.line(left, y + 4, page_w - right, y + 4)
            y -= 4
            continue

        original_lines = wrap_text(original, col_w)
        translated_lines = wrap_text(translated, col_w)
        row_count = max(len(original_lines), len(translated_lines))
        ensure(2)
        draw_label("Original", left)
        draw_label("Translation", left + col_w + col_gap)
        y -= leading
        for i in range(row_count):
            ensure()
            if i < len(original_lines) and original_lines[i]:
                c.drawString(left, y, original_lines[i])
            if i < len(translated_lines) and translated_lines[i]:
                c.drawString(left + col_w + col_gap, y, translated_lines[i])
            y -= leading
        ensure()
        c.setStrokeColor(colors.HexColor("#eeeeee"))
        c.line(left, y + 4, page_w - right, y + 4)
        y -= 6

    c.save()
    return True


class PDFBookLoader(BaseBookLoader):
    CHECKPOINT_FLUSH_INTERVAL = 20
    CHECKPOINT_FLUSH_SECONDS = 10.0

    def __init__(
        self,
        pdf_name,
        model,
        key,
        resume,
        language,
        model_api_base=None,
        is_test=False,
        test_num=5,
        prompt_config=None,
        single_translate=False,
        context_flag=False,
        context_paragraph_limit=0,
        context_mode="window",
        context_compact_at=None,
        no_context_compact=False,
        glossary=None,
        glossary_auto=None,
        temperature=1.0,
        source_lang="auto",
        parallel_workers=1,
        pdf_layout="none",
    ) -> None:
        if fitz is None:
            raise Exception("PyMuPDF (fitz) is required to use PDF loader")

        self.pdf_name = pdf_name
        self.translate_model = model(
            key,
            language,
            api_base=model_api_base,
            temperature=temperature,
            source_lang=source_lang,
            context_flag=context_flag,
            context_paragraph_limit=context_paragraph_limit,
            context_mode=context_mode,
            context_compact_at=context_compact_at,
            no_context_compact=no_context_compact,
            glossary=glossary,
            glossary_auto=glossary_auto,
            handoff_path=handoff_path(pdf_name),
            **prompt_config_to_kwargs(prompt_config),
        )
        self.is_test = is_test
        self.p_to_save = []
        self.bilingual_result = []
        self.bilingual_temp_result = []
        self.test_num = test_num
        self.batch_size = 10
        self.single_translate = single_translate
        self.parallel_workers = max(1, parallel_workers)
        self.pdf_layout = pdf_layout

        try:
            with fitz.open(self.pdf_name) as doc:
                lines = []
                total_pages = len(doc)
                with tqdm(total=total_pages, desc="Extracting text", unit="pg") as pbar:
                    for page in doc:
                        text = page.get_text("text")
                        if text:
                            lines.extend(text.splitlines())
                        pbar.update(1)
                self.origin_book = lines
        except Exception as e:
            raise Exception("can not load file") from e

        self.resume = resume
        self.bin_path = f"{Path(pdf_name).parent}/.{Path(pdf_name).stem}.temp.bin"
        self._last_saved_progress = 0
        self._last_fsync_progress = 0
        self._last_fsync_monotonic = time.monotonic()
        self._checkpoint_base_initialized = False
        if self.resume:
            self.load_state()

    @property
    def delta_path(self):
        return f"{self.bin_path}.jsonl"

    @contextmanager
    def _open_delta_writer(self):
        self._ensure_checkpoint_base()
        with open(self.delta_path, "ab") as handle:
            yield handle

    def _ensure_checkpoint_base(self):
        if self._checkpoint_base_initialized:
            return
        try:
            atomic_write_bytes(self.bin_path, b"[]")
            Path(self.delta_path).unlink(missing_ok=True)
            self._checkpoint_base_initialized = True
        except Exception as e:
            raise Exception("can not save resume file") from e

    def load_state(self):
        """Load PDF resume progress from legacy JSON, direct JSONL, or sidecar JSONL delta."""
        try:
            has_base = os.path.exists(self.bin_path)
            has_delta = os.path.exists(self.delta_path)
            if not has_base and not has_delta:
                self.p_to_save = []
                self._last_saved_progress = 0
                self._last_fsync_progress = 0
                self._last_fsync_monotonic = time.monotonic()
                self._checkpoint_base_initialized = False
                return

            entries = []
            if has_base:
                with open(self.bin_path, "rb") as f:
                    raw_bytes = f.read()
                entries, valid_end_offset, truncated_tail = (
                    self._parse_checkpoint_bytes(raw_bytes)
                )
                if truncated_tail and valid_end_offset is not None:
                    with open(self.bin_path, "r+b") as f:
                        f.truncate(valid_end_offset)
                        f.flush()
                        os.fsync(f.fileno())

            if has_delta:
                entries = self._load_jsonl_file(self.delta_path, base_entries=entries)

            self.p_to_save = entries
            self._last_saved_progress = len(self.p_to_save)
            self._last_fsync_progress = len(self.p_to_save)
            self._last_fsync_monotonic = time.monotonic()
            self._checkpoint_base_initialized = has_base or has_delta
        except ValueError:
            raise
        except Exception as e:
            raise Exception("can not load resume file") from e

    def _append_progress_to_handle(self, handle):
        """Append only newly translated batch entries to the open JSONL delta log."""
        count = len(self.p_to_save)
        if count <= self._last_saved_progress:
            return
        delta_bytes = self._encode_jsonl_entries(
            self.p_to_save[self._last_saved_progress : count],
            start_index=self._last_saved_progress,
        )
        prev_size = handle.tell()
        try:
            handle.write(delta_bytes)
            handle.flush()
            now = time.monotonic()
            if (
                count - self._last_fsync_progress >= self.CHECKPOINT_FLUSH_INTERVAL
                or now - self._last_fsync_monotonic >= self.CHECKPOINT_FLUSH_SECONDS
            ):
                os.fsync(handle.fileno())
                self._last_fsync_progress = count
                self._last_fsync_monotonic = now
            self._last_saved_progress = count
        except BaseException as e:
            try:
                handle.seek(prev_size)
                handle.truncate(prev_size)
                handle.flush()
            except OSError:
                pass
            if isinstance(e, Exception):
                raise Exception("can not save resume file") from e
            raise

    def _save_progress(self, compact=False):
        """Persist PDF progress incrementally as JSONL or compact atomically to JSON."""
        count = len(self.p_to_save)
        if compact:
            has_delta = os.path.exists(self.delta_path)
            if (
                count == self._last_saved_progress
                and not has_delta
                and (self._checkpoint_base_initialized or count == 0)
            ):
                return
            try:
                atomic_write_bytes(
                    self.bin_path,
                    json.dumps(self.p_to_save, ensure_ascii=False).encode("utf-8"),
                )
                Path(self.delta_path).unlink(missing_ok=True)
                self._checkpoint_base_initialized = True
                self._last_saved_progress = count
                self._last_fsync_progress = count
                self._last_fsync_monotonic = time.monotonic()
            except Exception as e:
                raise Exception("can not save resume file") from e
            return

        if count <= self._last_saved_progress:
            return
        try:
            self._ensure_checkpoint_base()
            delta_bytes = self._encode_jsonl_entries(
                self.p_to_save[self._last_saved_progress : count],
                start_index=self._last_saved_progress,
            )
            append_bytes(self.delta_path, delta_bytes)
            self._last_saved_progress = count
            self._last_fsync_progress = count
            self._last_fsync_monotonic = time.monotonic()
        except Exception as e:
            raise Exception("can not save resume file") from e

    def _make_new_book(self, book):
        pass

    def _try_create_epub(self):
        """Try to create an EPUB file from translated content.

        The EPUB is created from the `self.bilingual_result` list which alternates
        original and translated strings. If EPUB creation fails for any reason,
        this function will log the error and leave the TXT fallback intact.
        """
        if epub is None:
            # ebooklib not installed; skip EPUB generation
            return False

        if not self.bilingual_result:
            return False

        try:
            book = epub.EpubBook()
            title = Path(self.pdf_name).stem
            # Minimal metadata
            try:
                book.set_identifier(title)
                book.set_title(title)
                book.set_language(
                    self.translate_model.language
                    if hasattr(self.translate_model, "language")
                    else "en"
                )
            except Exception:
                # be tolerant about metadata API differences
                pass

            chapters = []
            # build chapters from bilingual_result (pairs)
            for i in range(0, len(self.bilingual_result), 2):
                orig = self.bilingual_result[i]
                trans = (
                    self.bilingual_result[i + 1]
                    if i + 1 < len(self.bilingual_result)
                    else ""
                )
                # basic html content: original then translated
                content = ""
                if orig:
                    content += (
                        '<div class="original">'
                        + "<p>"
                        + html.escape(orig).replace("\n", "<br/>")
                        + "</p></div>"
                    )
                if trans:
                    content += (
                        '<div class="translation">'
                        + "<p>"
                        + html.escape(trans).replace("\n", "<br/>")
                        + "</p></div>"
                    )

                chap = epub.EpubHtml(
                    title=f"part_{i//2}",
                    file_name=f"index_split_{i//2:03d}.xhtml",
                    lang=(
                        book.get_metadata("DC", "language")[0][0]
                        if book.get_metadata("DC", "language")
                        else None
                    ),
                )
                chap.content = content
                book.add_item(chap)
                chapters.append(chap)

            # table of contents and spine
            book.toc = tuple(chapters)
            book.spine = ["nav"] + chapters

            # add navigation files
            book.add_item(epub.EpubNcx())
            book.add_item(epub.EpubNav())

            out_path = f"{Path(self.pdf_name).parent}/{Path(self.pdf_name).stem}_bilingual.epub"
            epub.write_epub(out_path, book)
            return True
        except Exception as e:
            print(f"create epub failed: {e}")
            return False

    def _try_create_pdfs(self):
        if self.pdf_layout == "none":
            return

        layouts = PDF_LAYOUTS if self.pdf_layout == "all" else (self.pdf_layout,)
        if self.single_translate:
            pairs = [("", translated) for translated in self.bilingual_result]
        else:
            pairs = []
            for i in range(0, len(self.bilingual_result), 2):
                translated = (
                    self.bilingual_result[i + 1]
                    if i + 1 < len(self.bilingual_result)
                    else ""
                )
                pairs.append((self.bilingual_result[i], translated))

        for layout in layouts:
            out_path = (
                Path(self.pdf_name).parent
                / f"{Path(self.pdf_name).stem}_bilingual_{layout}.pdf"
            )
            if create_bilingual_pdf(pairs, out_path, Path(self.pdf_name).stem, layout):
                print(f"created pdf: {out_path.name}")

    def make_bilingual_book(self):
        batch_index = 0
        processed_lines = 0
        p_to_save_len = len(self.p_to_save)

        try:
            sliced_list = [
                self.origin_book[i : i + self.batch_size]
                for i in range(0, len(self.origin_book), self.batch_size)
            ]
            with (
                ExitStack() as checkpoint_stack,
                tqdm(total=len(sliced_list), desc="Translating", unit="b") as pbar,
            ):
                delta_handle = None
                for batch in sliced_list:
                    # fix the format thanks https://github.com/tudoujunha
                    batch_text = "\n".join(batch)
                    if not batch_text.strip():
                        pbar.update(1)
                        continue
                    if not self.resume or batch_index >= p_to_save_len:
                        try:
                            temp = self.translate_model.translate(batch_text)
                        except Exception as e:
                            print(e)
                            raise Exception("Something is wrong when translate") from e
                        self.p_to_save.append(temp)
                        if not self.single_translate:
                            self.bilingual_result.append(batch_text)
                        self.bilingual_result.append(temp)
                        if delta_handle is None:
                            delta_handle = checkpoint_stack.enter_context(
                                self._open_delta_writer()
                            )
                        self._append_progress_to_handle(delta_handle)
                    else:
                        if not self.single_translate:
                            self.bilingual_result.append(batch_text)
                        self.bilingual_result.append(self.p_to_save[batch_index])
                    batch_index += 1
                    processed_lines += len(batch)
                    pbar.update(1)
                    if self.is_test and processed_lines > self.test_num:
                        break

            self._save_progress(compact=True)

            txt_out = (
                f"{Path(self.pdf_name).parent}/{Path(self.pdf_name).stem}_bilingual.txt"
            )
            self.save_file(txt_out, self.bilingual_result)

            # try to create an EPUB alongside the TXT fallback; if EPUB fails we still keep the TXT file
            epub_ok = self._try_create_epub()
            if epub_ok:
                print(f"created epub: {Path(self.pdf_name).stem}_bilingual.epub")
            else:
                print(
                    "epub creation skipped or failed; bilingual text saved to txt fallback"
                )
            self._try_create_pdfs()
            # A pdf run leaves a txt always and an epub when it can. The book
            # is the epub where there is one; the txt is what the operator has
            # otherwise, and naming the fallback beats naming nothing.
            self.announce_saved_book(
                f"{Path(self.pdf_name).parent}/"
                f"{Path(self.pdf_name).stem}_bilingual.epub"
                if epub_ok
                else txt_out
            )

        except KeyboardInterrupt:
            print("Interrupted. Saving progress so you can resume later.")
            self._save_progress(compact=True)
            self._save_temp_book()
            sys.exit(0)
        except Exception as e:
            print(f"Error: {e}")
            stop = classify_exception(e)
            if stop:
                print(status_line(stop), flush=True)
            print("Saving progress so you can resume later.")
            self._save_progress(compact=True)
            self._save_temp_book()
            raise

    def _save_temp_book(self):
        index = 0
        self.bilingual_temp_result = []
        sliced_list = [
            self.origin_book[i : i + self.batch_size]
            for i in range(0, len(self.origin_book), self.batch_size)
        ]

        for batch in sliced_list:
            batch_text = "\n".join(batch)
            if not batch_text.strip():
                continue
            self.bilingual_temp_result.append(batch_text)
            if index < len(self.p_to_save):
                self.bilingual_temp_result.append(self.p_to_save[index])
            index += 1

        self.save_file(
            f"{Path(self.pdf_name).parent}/{Path(self.pdf_name).stem}_bilingual_temp.txt",
            self.bilingual_temp_result,
        )
