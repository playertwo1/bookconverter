"""Entry point of bbm-cli.exe: the subset of `python` that the GUI relies on."""

import builtins
import os
import runpy
import sys


def main():
    # A frozen app skips `site`, which defines the exit() that book_maker calls.
    builtins.exit = builtins.quit = sys.exit
    argv = sys.argv[1:]
    if argv[:1] == ["-c"]:
        sys.argv = ["-c", *argv[2:]]
        exec(argv[1], {"__name__": "__main__"})
    elif argv[:1] == ["-m"]:
        sys.argv = [argv[1], *argv[2:]]
        runpy.run_module(argv[1], run_name="__main__", alter_sys=True)
    else:
        if argv and os.path.basename(argv[0]).lower() == "make_book.py":
            argv = argv[1:]
        sys.argv = ["make_book.py", *argv]
        from book_maker.cli import main as book_maker_main

        book_maker_main()


if __name__ == "__main__":
    main()
