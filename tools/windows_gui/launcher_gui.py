"""Entry point of BookConverter.exe (the Tk GUI)."""

import os
import subprocess
import sys

# The GUI starts make_book.py with sys.executable; in the frozen build that is
# the console companion, which understands the same command line.
sys.executable = os.path.join(os.path.dirname(sys.executable), "bbm-cli.exe")

import tradutor_gui  # noqa: E402

if sys.argv[1:] == ["--selftest"]:
    # Used by the build: the GUI must reach the translator through bbm-cli.exe.
    script = os.path.join(tradutor_gui.BASE_DIR, "make_book.py")
    ok = os.path.basename(tradutor_gui.VENV_PYTHON) == "bbm-cli.exe" and os.path.isfile(
        script
    )
    ok = ok and (
        subprocess.run(
            [tradutor_gui.VENV_PYTHON, script, "--help"],
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )
    sys.exit(0 if ok else 1)

tradutor_gui.main()
