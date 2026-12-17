"""Write a file so a reader never sees half of it, and a failure keeps the old one.

The resume file and the finished book are the two things a long, paid run
cannot afford to lose. Both are written beside their destination under a
temporary name, flushed to disk, and only then renamed over it: a crash or a
failing disk leaves the previous good file exactly as it was.
"""

import os
from pathlib import Path


def _sibling(path):
    path = Path(path)
    return path.with_name(f".{path.name}.{os.getpid()}.part")


def atomic_write_bytes(path, data, mode=None):
    """Replace `path` with `data`, or leave `path` as it was.

    When `mode` is given on POSIX systems, the temporary file is created with
    that permission mode (and `os.fchmod` is applied before writing) so the
    destination never appears with broader permissions.
    """
    temporary = _sibling(path)
    try:
        if mode is not None and os.name == "posix":
            fd = os.open(
                temporary,
                os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                mode,
            )
            try:
                os.fchmod(fd, mode)
                handle = os.fdopen(fd, "wb")
            except BaseException:
                os.close(fd)
                raise
            with handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        else:
            with open(temporary, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def append_bytes(path, data):
    """Append `data` to `path` and fsync, rolling back on write error."""
    path = Path(path)
    existed = path.exists()
    prev_size = path.stat().st_size if existed else 0
    try:
        with open(path, "ab") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            if existed:
                with open(path, "r+b") as handle:
                    handle.truncate(prev_size)
            else:
                path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def atomic_write_with(path, write):
    """Let `write(temporary_path)` produce the file, then publish it once.

    For writers that want a path (a zip, an EPUB) rather than a buffer. When
    `write` raises, the temporary file is removed and `path` is untouched.
    """
    temporary = _sibling(path)
    try:
        write(temporary)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
