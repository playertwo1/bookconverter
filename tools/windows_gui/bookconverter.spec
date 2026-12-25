# PyInstaller spec: one folder with BookConverter.exe (GUI) and bbm-cli.exe.
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

root = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
datas = [
    (os.path.join(root, name), ".")
    for name in (
        "make_book.py",
        "bbm_providers.example.json",
        "prompt_md.json",
        "prompt_md.prompt.md",
        "prompt_template.json",
        "prompt_template_sample.txt",
        "LICENSE",
    )
] + collect_data_files("book_maker")
hidden = collect_submodules("book_maker") + [
    "tiktoken_ext",
    "tiktoken_ext.openai_public",
    "socks",
    "urllib3.contrib.socks",
]


def analyse(script):
    return Analysis(
        [os.path.join(SPECPATH, script)],
        pathex=[root],
        datas=datas,
        hiddenimports=hidden,
        excludes=["pytest"],
    )


gui = analyse("launcher_gui.py")
cli = analyse("launcher_cli.py")
# A frozen interpreter ignores PYTHONUTF8 / PYTHONUNBUFFERED, which the GUI
# relies on when it reads the child's output.
runtime_options = [("X utf8", None, "OPTION"), ("u", None, "OPTION")]
gui_exe = EXE(
    PYZ(gui.pure), gui.scripts, runtime_options,
    exclude_binaries=True, name="BookConverter", console=False,
)
cli_exe = EXE(
    PYZ(cli.pure), cli.scripts, runtime_options,
    exclude_binaries=True, name="bbm-cli", console=True,
)
COLLECT(
    gui_exe, gui.binaries, gui.datas,
    cli_exe, cli.binaries, cli.datas,
    name="BookConverter",
)
