"""Testes da GUI v2: fila de livros, porcentagem de progresso e pausa.

Importa tradutor_gui.py diretamente (funcoes puras, sem instanciar Tk) para
validar a logica de montagem de comando e de parsing de progresso, e faz
uma inspecao estatica do arquivo para confirmar que os recursos de fila,
pausa/retomada e barra de progresso estao presentes.
"""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUI_PATH = ROOT / "tradutor_gui.py"


def _load_gui_module():
    spec = importlib.util.spec_from_file_location("tradutor_gui", GUI_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("tradutor_gui", module)
    spec.loader.exec_module(module)
    return module


gui = _load_gui_module()


def test_parse_progress_percent_reads_tqdm_style_bars():
    assert gui.parse_progress_percent("45%|####      | 90/200 [00:10<00:12]") == 45
    assert gui.parse_progress_percent("Extracting text:  12%|#  | 5/40") == 12
    assert gui.parse_progress_percent("100%|##########| 200/200") == 100
    assert gui.parse_progress_percent("0%|          | 0/40") == 0


def test_parse_progress_percent_ignores_lines_without_a_bar():
    assert gui.parse_progress_percent("linha qualquer sem progresso") is None
    assert gui.parse_progress_percent("") is None
    assert gui.parse_progress_percent("50% concluido, sem barra") is None


def test_build_translate_command_sets_engine_flags():
    cmd = gui.build_translate_command(
        "py.exe", "livro.epub", "Codex CLI (ChatGPT Plus)", "pt-br", test_mode=True
    )
    assert "--api_format" in cmd and "codex" in cmd
    assert "--test" in cmd
    assert "--resume" not in cmd

    cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-x",
        has_checkpoint=True,
        resume_wanted=True,
    )
    assert "--resume" in cmd
    assert "--test" not in cmd
    assert "sk-x" in cmd

    cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "Claude (Anthropic API Key)",
        "en",
        api_key="claude-key",
    )
    assert "anthropic" in cmd and "claude-key" in cmd


def test_build_translate_command_resume_overrides_test_flag():
    # Quando ha checkpoint e resume esta ligado, --test nunca deve ir junto
    # (recomecar do zero com --test destruiria o progresso salvo).
    cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="k",
        test_mode=True,
        has_checkpoint=True,
        resume_wanted=True,
    )
    assert "--resume" in cmd
    assert "--test" not in cmd


def test_build_translate_command_single_translate_flag():
    cmd = gui.build_translate_command(
        "py.exe", "livro.epub", "Google Tradutor (Grátis / Sem API Key)", "en", single_mode=True
    )
    assert "--single_translate" in cmd
    assert "google" in cmd


def test_checkpoint_path_for_matches_make_book_naming():
    import os

    path = gui.checkpoint_path_for(os.path.join("pasta", "meulivro.epub"))
    assert os.path.basename(path) == ".meulivro.temp.bin"


def test_gui_source_has_queue_pause_and_progress_features():
    source = GUI_PATH.read_text(encoding="utf-8")

    # Fila de multiplos livros
    assert "askopenfilenames" in source
    assert "book_queue" in source
    assert "def add_files" in source
    assert "def move_up" in source and "def move_down" in source

    # Pausar / continuar
    assert "def pause_queue" in source
    assert "STATUS_PAUSADO" in source
    assert "CTRL_BREAK_EVENT" in source

    # Barra de progresso / porcentagem
    assert "def parse_progress_percent" in source
    assert "percent" in source


def test_gui_still_uses_supported_antigravity_command():
    source = GUI_PATH.read_text(encoding="utf-8")
    assert '"--prompt-interactive"' in source
    assert '"chat"' not in source
