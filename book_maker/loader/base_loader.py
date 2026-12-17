import json
import os
from abc import ABC, abstractmethod

from book_maker.atomic import atomic_write_bytes


class BaseBookLoader(ABC):
    # Raised to True on the instance by `announce_saved_book`. A class
    # attribute so no loader needs an __init__ of its own to own the flag.
    _announced_saved_book = False

    # What `save_file` joins its content lines with. The text writers all
    # join with a newline; srt separates its blocks with a blank line.
    SAVE_FILE_SEPARATOR = "\n"

    @staticmethod
    def _is_special_text(text):
        return text.isdigit() or text.isspace()

    def save_file(self, book_path, content):
        try:
            with open(book_path, "w", encoding="utf-8") as f:
                f.write(self.SAVE_FILE_SEPARATOR.join(content))
        except Exception as e:
            raise Exception("can not save file") from e

    def announce_saved_book(self, path):
        """The last line of a finished run: the file it produced, in full.

        Every writer below names its output relative to the source book, so
        a caller that started somewhere else — a script, an agent, a shell in
        another directory — had to reconstruct where the file landed, and a
        run that wrote nothing looked exactly like one that did. Called at
        the point the file exists, on the success path only, and at most once
        per run: several writers may write the same book (a batched epub run
        writes it twice), and one run produces one announcement.

        Builtin `print`, deliberately, not `rich.print`: rich wraps at the 80
        columns it assumes for a pipe, and a path broken across two lines is
        the one thing this line exists to hand a caller intact.
        """
        if self._announced_saved_book:
            return
        self._announced_saved_book = True
        print(f"Bilingual book saved: {os.path.abspath(path)}")

    @abstractmethod
    def _make_new_book(self, book):
        pass

    @abstractmethod
    def make_bilingual_book(self):
        pass

    def load_state(self):
        """The resume file as a list of already-translated pieces.

        JSON, with a plain-lines fallback for the files earlier versions
        wrote. Overridden where a loader keeps another shape on disk.
        """
        try:
            with open(self.bin_path, encoding="utf-8") as f:
                content = f.read()
                try:
                    state = json.loads(content)
                except json.JSONDecodeError:
                    state = content.splitlines()
                if not isinstance(state, list):
                    raise ValueError("resume file must contain a list")
                self.p_to_save = state
        except Exception as e:
            raise Exception("can not load resume file") from e

    @abstractmethod
    def _save_temp_book(self):
        pass

    def _save_progress(self):
        """Write the resume file `load_state` reads back."""
        try:
            atomic_write_bytes(
                self.bin_path,
                json.dumps(self.p_to_save, ensure_ascii=False).encode("utf-8"),
            )
        except Exception as e:
            raise Exception("can not save resume file") from e

    @staticmethod
    def _encode_jsonl_entries(entries, start_index=0):
        """Encode sequential translated entries as UTF-8 JSONL records."""
        lines = [
            json.dumps(
                {"index": start_index + offset, "translation": entry},
                ensure_ascii=False,
                separators=(",", ":"),
            )
            + "\n"
            for offset, entry in enumerate(entries)
        ]
        return "".join(lines).encode("utf-8")

    @staticmethod
    def _parse_jsonl_bytes(raw_bytes, base_entries=None):
        """Parse UTF-8 JSONL checkpoint bytes, discarding a truncated trailing line.

        Returns `(entries, valid_end_offset, truncated_tail)`.
        Accepts both `{"index": int, "translation": str}` objects and bare JSON
        string lines. A corrupted or incomplete final non-empty line (e.g. from
        an abrupt process kill) is ignored while preserving all earlier records.
        """
        entries = list(base_entries) if base_entries is not None else []
        raw_lines = raw_bytes.splitlines(keepends=True)
        non_empty_indices = [idx for idx, line in enumerate(raw_lines) if line.strip()]
        last_non_empty_idx = non_empty_indices[-1] if non_empty_indices else -1
        valid_end_offset = 0
        truncated_tail = False

        for idx, raw_line in enumerate(raw_lines):
            if not raw_line.strip():
                valid_end_offset += len(raw_line)
                continue
            is_last = idx == last_non_empty_idx
            try:
                record = json.loads(raw_line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as err:
                if is_last:
                    truncated_tail = True
                    break
                raise ValueError("Invalid JSONL resume checkpoint") from err

            if isinstance(record, str):
                entries.append(record)
                valid_end_offset += len(raw_line)
                continue

            if isinstance(record, dict) and "translation" in record:
                translation = record["translation"]
                rec_index = record.get("index")
                valid_translation = translation is None or isinstance(translation, str)
                valid_index = rec_index is None or (
                    isinstance(rec_index, int)
                    and not isinstance(rec_index, bool)
                    and 0 <= rec_index <= len(entries)
                )
                if valid_translation and valid_index:
                    if rec_index is None or rec_index == len(entries):
                        entries.append(translation)
                    else:
                        entries[rec_index] = translation
                    valid_end_offset += len(raw_line)
                    continue

            if is_last:
                truncated_tail = True
                break
            raise ValueError("Invalid JSONL resume checkpoint")

        return entries, valid_end_offset, truncated_tail

    @classmethod
    def _load_jsonl_file(cls, path, base_entries=None):
        """Load a UTF-8 JSONL checkpoint file and truncate any partial tail."""
        with open(path, "rb") as f:
            raw_bytes = f.read()
        entries, valid_end_offset, truncated_tail = cls._parse_jsonl_bytes(
            raw_bytes, base_entries=base_entries
        )
        if truncated_tail:
            with open(path, "r+b") as f:
                f.truncate(valid_end_offset)
                f.flush()
                os.fsync(f.fileno())
        return entries

    @classmethod
    def _parse_checkpoint_bytes(cls, raw_bytes):
        """Parse a checkpoint file supporting legacy JSON arrays, JSONL, and plain lines.

        Returns `(entries, valid_end_offset, truncated_tail)`.
        `valid_end_offset` is only non-None when `truncated_tail` is True.
        """
        if not raw_bytes.strip():
            return [], None, False

        content = None
        try:
            content = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            content = None

        if content is not None:
            try:
                state = json.loads(content)
            except json.JSONDecodeError:
                state = None
            if isinstance(state, list):
                return state, None, False

        try:
            entries, valid_end_offset, truncated_tail = cls._parse_jsonl_bytes(
                raw_bytes
            )
            if entries or (
                truncated_tail and raw_bytes.lstrip().startswith((b"{", b'"'))
            ):
                return (
                    entries,
                    valid_end_offset if truncated_tail else None,
                    truncated_tail,
                )
        except ValueError:
            pass

        if content is None:
            raise ValueError("Invalid resume checkpoint encoding")
        return content.splitlines(), None, False
