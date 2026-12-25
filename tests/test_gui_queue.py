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
        "py.exe",
        "livro.epub",
        "Google Tradutor (Grátis / Sem API Key)",
        "en",
        single_mode=True,
    )
    assert "--single_translate" in cmd
    assert "google" in cmd


def test_build_translate_command_with_model_and_effort():
    cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "Codex CLI (ChatGPT Plus)",
        "pt-br",
        model="gpt-5-mini",
        effort="medium",
    )
    assert "--model" in cmd
    assert "gpt-5-mini" in cmd
    assert "--effort" in cmd
    assert "medium" in cmd


def test_upload_to_gdrive_returns_false_for_missing_file():
    assert gui.upload_to_gdrive("caminho_inexistente_123.epub") is False


def test_upload_to_gdrive_invokes_gdrive_cli(monkeypatch, tmp_path):
    test_file = tmp_path / "livro_traduzido.epub"
    test_file.write_text("conteudo fake", encoding="utf-8")

    called = []
    seen_kwargs = []

    def fake_run(args, **kwargs):
        called.append(args)
        seen_kwargs.append(kwargs)

        class Res:
            returncode = 0
            stdout = "Uploaded: livro_traduzido.epub (ID: test_id_123)"
            stderr = ""

        return Res()

    monkeypatch.setenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", "folder-env-123")
    monkeypatch.setattr(gui.subprocess, "run", fake_run)
    monkeypatch.setattr(gui, "find_gdrive_cmd", lambda: "/usr/bin/gdrive")

    ok = gui.upload_to_gdrive(str(test_file))
    assert ok is True
    assert len(called) == 1
    assert called[0] == [
        "/usr/bin/gdrive",
        "mutate",
        "upload",
        str(test_file),
        "--parent",
        "folder-env-123",
    ]
    assert seen_kwargs[0]["shell"] is False

    ok_override = gui.upload_to_gdrive(str(test_file), folder_id="folder_abc_123")
    assert ok_override is True
    assert len(called) == 2
    assert called[1] == [
        "/usr/bin/gdrive",
        "mutate",
        "upload",
        str(test_file),
        "--parent",
        "folder_abc_123",
    ]
    assert seen_kwargs[1]["shell"] is False


def test_upload_to_gdrive_rejects_empty_folder_id(monkeypatch, tmp_path):
    test_file = tmp_path / "livro_traduzido.epub"
    test_file.write_text("conteudo fake", encoding="utf-8")

    called = []
    logs = []

    def fake_run(args, **kwargs):
        called.append(args)
        raise AssertionError("subprocess.run should not be called without folder_id")

    monkeypatch.delenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", raising=False)
    monkeypatch.setattr(gui.subprocess, "run", fake_run)
    monkeypatch.setattr(gui, "GDRIVE_FOLDER_ID", "")

    assert (
        gui.upload_to_gdrive(str(test_file), folder_id="", log_callback=logs.append)
        is False
    )
    assert (
        gui.upload_to_gdrive(str(test_file), folder_id="   ", log_callback=logs.append)
        is False
    )
    assert gui.upload_to_gdrive(str(test_file), log_callback=logs.append) is False
    assert not called
    assert len(logs) == 3
    assert all("Pasta Google Drive (ID):" in msg for msg in logs)


def test_upload_to_gdrive_passes_special_paths_without_shell(monkeypatch, tmp_path):
    special_file = tmp_path / "livro & (vol 1) $(id); echo hi.epub"
    special_file.write_text("conteudo fake", encoding="utf-8")

    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs

        class Res:
            returncode = 0
            stdout = "ok"
            stderr = ""

        return Res()

    monkeypatch.setenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", "folder-special-1")
    monkeypatch.setattr(gui.subprocess, "run", fake_run)
    monkeypatch.setattr(gui, "find_gdrive_cmd", lambda: "/usr/bin/gdrive")

    assert gui.upload_to_gdrive(str(special_file)) is True
    assert captured["kwargs"]["shell"] is False
    assert captured["args"] == [
        "/usr/bin/gdrive",
        "mutate",
        "upload",
        str(special_file),
        "--parent",
        "folder-special-1",
    ]


def test_upload_to_gdrive_rejects_missing_folder_id_without_spawning(
    monkeypatch, tmp_path
):
    test_file = tmp_path / "livro_traduzido.epub"
    test_file.write_text("conteudo fake", encoding="utf-8")

    logs = []
    spawned = []

    def fail_run(*args, **kwargs):
        spawned.append((args, kwargs))
        raise AssertionError("subprocess.run should not be called")

    monkeypatch.delenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", raising=False)
    monkeypatch.setattr(gui, "GDRIVE_FOLDER_ID", "")
    monkeypatch.setattr(gui.subprocess, "run", fail_run)

    ok = gui.upload_to_gdrive(str(test_file), log_callback=logs.append)
    assert ok is False
    assert spawned == []
    assert any("BOOKCONVERTER_GDRIVE_FOLDER_ID" in line for line in logs)


def test_find_gdrive_cmd_uses_env_var_and_falls_back_to_which(monkeypatch, tmp_path):
    custom_bin = tmp_path / "custom-gdrive"
    custom_bin.write_text("#!/bin/sh\n", encoding="utf-8")

    monkeypatch.setenv("BOOKCONVERTER_GDRIVE_BIN", str(custom_bin))
    assert gui.find_gdrive_cmd() == str(custom_bin)

    monkeypatch.setenv("BOOKCONVERTER_GDRIVE_BIN", str(tmp_path / "does-not-exist"))
    monkeypatch.setattr(gui.shutil, "which", lambda _name: None)
    assert gui.find_gdrive_cmd() is None

    monkeypatch.delenv("BOOKCONVERTER_GDRIVE_BIN", raising=False)
    monkeypatch.setattr(
        gui.shutil,
        "which",
        lambda name: "/usr/local/bin/gdrive" if name == "gdrive" else None,
    )
    assert gui.find_gdrive_cmd() == "/usr/local/bin/gdrive"


def test_upload_to_gdrive_rejects_missing_binary_without_spawning(
    monkeypatch, tmp_path
):
    test_file = tmp_path / "livro_traduzido.epub"
    test_file.write_text("conteudo fake", encoding="utf-8")

    logs = []
    spawned = []

    def fail_run(*args, **kwargs):
        spawned.append((args, kwargs))
        raise AssertionError("subprocess.run should not be called")

    monkeypatch.setenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", "folder-env-123")
    monkeypatch.delenv("BOOKCONVERTER_GDRIVE_BIN", raising=False)
    monkeypatch.setattr(gui.shutil, "which", lambda _name: None)
    monkeypatch.setattr(gui.subprocess, "run", fail_run)

    ok = gui.upload_to_gdrive(str(test_file), log_callback=logs.append)
    assert ok is False
    assert spawned == []
    assert any("BOOKCONVERTER_GDRIVE_BIN" in line for line in logs)


def test_gui_has_no_hardcoded_gdrive_settings_or_shell_true():
    source = GUI_PATH.read_text(encoding="utf-8")
    assert "1OVIEEYK-Gl8xNkkU-4sOo-Rwd09UGLm2" not in source
    assert "gdrive-999922155.exe" not in source
    assert "shell=True" not in source
    assert "self.cleanup_var = tk.BooleanVar(value=False)" in source
    assert "self.gdrive_var = tk.BooleanVar(value=False)" in source


def test_batch_scripts_default_gdrive_prompt_to_no():
    for name in ("traduzir.bat", "traduzir_com_codex.bat"):
        content = (ROOT / name).read_text(encoding="utf-8")
        assert "Padrao: N" in content
        assert 'if "!GDRIVE_CHOICE!"=="" set "GDRIVE_CHOICE=N"' in content
        assert 'if "!GDRIVE_CHOICE!"=="" set "GDRIVE_CHOICE=S"' not in content


def test_run_queue_resolves_translated_book_once_per_completed_item(
    tmp_path, monkeypatch
):
    from queue import Queue
    from types import SimpleNamespace

    orig = tmp_path / "livro.epub"
    orig.write_text("original", encoding="utf-8")
    trans = tmp_path / "livro_bilingual.epub"
    trans.write_text("traduzido", encoding="utf-8")

    lookup_calls = []
    cleanup_calls = []
    upload_calls = []

    def fake_find(book_path, captured_path=None):
        lookup_calls.append((book_path, captured_path))
        return str(trans)

    def fake_cleanup(book_path, translated_path, log_callback=None):
        cleanup_calls.append((book_path, translated_path))
        return [], []

    def fake_upload(translated_path, folder_id=None, log_callback=None):
        upload_calls.append(translated_path)
        return True

    monkeypatch.setattr(gui, "find_translated_book", fake_find)
    monkeypatch.setattr(gui, "cleanup_translation_artifacts", fake_cleanup)
    monkeypatch.setattr(gui, "upload_to_gdrive", fake_upload)

    app = SimpleNamespace(
        book_queue=[
            {"path": str(orig), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        stop_requested=False,
        pause_requested=False,
        engine_var=SimpleNamespace(get=lambda: "Codex CLI"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: ""),
        cleanup_var=SimpleNamespace(get=lambda: True),
        gdrive_var=SimpleNamespace(get=lambda: True),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: "folder_once_test"),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )
    app._run_cli_book = lambda *args: (True, str(trans))

    gui.TranslatorApp._run_queue(app)

    assert lookup_calls == [(str(orig), str(trans))]
    assert cleanup_calls == [(str(orig), str(trans))]
    assert upload_calls == [str(trans)]
    events = list(app.log_queue.queue)
    assert ("book_completed", str(orig), str(trans)) in events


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


def test_find_translated_book_finds_standard_bilingual(tmp_path):
    orig = tmp_path / "meulivro.epub"
    orig.write_text("orig", encoding="utf-8")
    trans = tmp_path / "meulivro_bilingual.epub"
    trans.write_text("trans", encoding="utf-8")

    found = gui.find_translated_book(str(orig))
    assert found == str(trans.resolve())


def test_find_translated_book_prefers_captured_path(tmp_path):
    orig = tmp_path / "outro.pdf"
    orig.write_text("pdf", encoding="utf-8")
    custom = tmp_path / "outro_custom.epub"
    custom.write_text("custom", encoding="utf-8")

    found = gui.find_translated_book(str(orig), captured_path=str(custom))
    assert found == str(custom.resolve())


def test_find_translated_book_returns_none_when_missing_or_empty(tmp_path):
    orig = tmp_path / "livro.txt"
    orig.write_text("texto", encoding="utf-8")
    assert gui.find_translated_book(str(orig)) is None

    empty_trans = tmp_path / "livro_bilingual.txt"
    empty_trans.write_text("", encoding="utf-8")
    assert gui.find_translated_book(str(orig)) is None


def test_get_artifacts_to_cleanup_includes_temp_and_original(tmp_path):
    orig = tmp_path / "conto.epub"
    orig.write_text("orig", encoding="utf-8")
    trans = tmp_path / "conto_bilingual.epub"
    trans.write_text("traduzido", encoding="utf-8")
    chk = tmp_path / ".conto.temp.bin"
    chk.write_text("chk", encoding="utf-8")
    chk_bak = tmp_path / ".conto.temp.bin.bak"
    chk_bak.write_text("chk_bak", encoding="utf-8")
    temp_epub = tmp_path / "conto_bilingual_temp.epub"
    temp_epub.write_text("temp", encoding="utf-8")
    plan = tmp_path / "conto_plan.json"
    plan.write_text("{}", encoding="utf-8")
    other = tmp_path / "outro_livro.epub"
    other.write_text("outro", encoding="utf-8")

    artifacts = gui.get_artifacts_to_cleanup(str(orig), str(trans))

    # O livro traduzido e livros de terceiros NUNCA sao incluidos
    assert str(trans.resolve()) not in artifacts
    assert str(other.resolve()) not in artifacts

    # O livro antigo e os temporarios DEVEM estar na lista
    assert str(orig.resolve()) in artifacts
    assert str(chk.resolve()) in artifacts
    assert str(chk_bak.resolve()) in artifacts
    assert str(temp_epub.resolve()) in artifacts
    assert str(plan.resolve()) in artifacts


def test_cleanup_translation_artifacts_deletes_old_and_temp_safely(tmp_path):
    orig = tmp_path / "obra.epub"
    orig.write_text("conteudo original", encoding="utf-8")
    trans = tmp_path / "obra_bilingual.epub"
    trans.write_text("conteudo traduzido", encoding="utf-8")
    chk = tmp_path / ".obra.temp.bin"
    chk.write_text("bin", encoding="utf-8")

    logs = []
    deleted, failed = gui.cleanup_translation_artifacts(
        str(orig), str(trans), log_callback=logs.append
    )

    assert not failed
    # O arquivo traduzido DEVE permanecer intacto
    assert trans.exists()
    assert trans.read_text(encoding="utf-8") == "conteudo traduzido"

    # O livro original e o checkpoint DEVEM ter sido apagados
    assert not orig.exists()
    assert not chk.exists()


def test_cleanup_refuses_when_translated_is_missing_or_identical(tmp_path):
    orig = tmp_path / "seguro.epub"
    orig.write_text("conteudo", encoding="utf-8")
    chk = tmp_path / ".seguro.temp.bin"
    chk.write_text("bin", encoding="utf-8")

    # Arquivo traduzido inexistente: nao pode apagar nada
    deleted, failed = gui.cleanup_translation_artifacts(
        str(orig), str(tmp_path / "inexistente.epub")
    )
    assert not deleted
    assert orig.exists()
    assert chk.exists()

    # Original igual ao traduzido: nao pode apagar nada
    deleted, failed = gui.cleanup_translation_artifacts(str(orig), str(orig))
    assert not deleted
    assert orig.exists()


def test_gui_source_has_cleanup_feature():
    source = GUI_PATH.read_text(encoding="utf-8")
    assert "cleanup_var" in source
    assert "find_translated_book" in source
    assert "cleanup_translation_artifacts" in source


def test_load_and_save_last_dir(tmp_path, monkeypatch):
    cfg_file = tmp_path / ".gui_last_dir.txt"
    monkeypatch.setattr(gui, "DIR_CONFIG_FILE", str(cfg_file))

    # Sem arquivo, cai no fallback existente
    fallback = gui.load_saved_dir()
    assert Path(fallback).is_dir()

    # Salva uma pasta especifica
    minha_pasta = tmp_path / "meus_livros"
    minha_pasta.mkdir()
    gui.save_last_dir(str(minha_pasta))

    assert cfg_file.read_text(encoding="utf-8") == str(minha_pasta)
    assert gui.load_saved_dir() == str(minha_pasta)


def test_gui_source_removes_test_mode_and_remembers_last_dir():
    source = GUI_PATH.read_text(encoding="utf-8")
    # Modo Teste removido da interface
    assert "self.test_var" not in source
    assert "Modo Teste" not in source

    # Lembra a pasta selecionada
    assert "self.last_dir" in source
    assert "initialdir=self.last_dir" in source
    assert "save_last_dir(self.last_dir)" in source

    # Opcao apenas traducao marcada por padrao
    assert "self.single_var = tk.BooleanVar(value=True)" in source


def test_save_and_load_saved_queue(tmp_path):
    q_file = tmp_path / ".gui_queue.json"
    book1 = tmp_path / "livro1.epub"
    book1.write_text("conteudo 1", encoding="utf-8")
    book2 = tmp_path / "livro2.epub"
    book2.write_text("conteudo 2", encoding="utf-8")
    book3_missing = tmp_path / "livro3_deletado.epub"

    items = [
        {"path": str(book1), "status": gui.STATUS_PENDENTE, "percent": None},
        {"path": str(book2), "status": gui.STATUS_TRADUZINDO, "percent": 45},
        {"path": str(book3_missing), "status": gui.STATUS_PENDENTE, "percent": None},
    ]

    gui.save_queue_state(items, filepath=str(q_file))
    assert q_file.exists()

    loaded = gui.load_saved_queue(filepath=str(q_file))
    # O arquivo inexistente deve ter sido descartado
    assert len(loaded) == 2
    assert loaded[0]["path"] == str(book1)
    assert loaded[0]["status"] == gui.STATUS_PENDENTE
    assert loaded[0]["percent"] is None

    # O livro que estava traduzindo deve ser recarregado como pausado
    assert loaded[1]["path"] == str(book2)
    assert loaded[1]["status"] == gui.STATUS_PAUSADO
    assert loaded[1]["percent"] == 45


def test_save_and_load_saved_completed(tmp_path):
    c_file = tmp_path / ".gui_completed.json"
    trans1 = tmp_path / "livro1_bilingual.epub"
    trans1.write_text("traduzido 1", encoding="utf-8")

    items = [
        {
            "name": trans1.name,
            "path": str(trans1),
            "original_name": "livro1.epub",
            "completed_at": "03/10/2026 10:00",
        }
    ]

    gui.save_completed_state(items, filepath=str(c_file))
    assert c_file.exists()

    loaded = gui.load_saved_completed(filepath=str(c_file))
    assert len(loaded) == 1
    assert loaded[0]["name"] == trans1.name
    assert loaded[0]["path"] == str(trans1)
    assert loaded[0]["original_name"] == "livro1.epub"
    assert loaded[0]["completed_at"] == "03/10/2026 10:00"


def test_gui_source_has_tabs_and_persistence_integration():
    source = GUI_PATH.read_text(encoding="utf-8")
    # Constantes de persistencia
    assert "QUEUE_FILE" in source
    assert "COMPLETED_FILE" in source
    assert "load_saved_queue" in source
    assert "save_queue_state" in source
    assert "load_saved_completed" in source
    assert "save_completed_state" in source

    # Estrutura com ttk.Notebook e abas separadas
    assert "ttk.Notebook" in source
    assert "tab_queue" in source
    assert "tab_completed" in source
    assert "completed_listbox" in source

    # Acoes na aba de concluidos
    assert "open_completed_folder" in source or "Abrir Pasta" in source
    assert "open_completed_file" in source or "Abrir Arquivo" in source

    # Fechamento seguro da janela
    assert "WM_DELETE_WINDOW" in source
    assert "on_close" in source


def test_load_saved_queue_handles_corrupted_or_non_list_file(tmp_path):
    q_file = tmp_path / ".gui_queue.json"
    # Corrompido
    q_file.write_text("{nao_e_json_valido", encoding="utf-8")
    assert gui.load_saved_queue(filepath=str(q_file)) == []

    # Valido mas nao e lista
    q_file.write_text('{"item": "objeto"}', encoding="utf-8")
    assert gui.load_saved_queue(filepath=str(q_file)) == []


def test_load_saved_completed_handles_corrupted_or_non_list_file(tmp_path):
    c_file = tmp_path / ".gui_completed.json"
    # Corrompido
    c_file.write_text("{invalido", encoding="utf-8")
    assert gui.load_saved_completed(filepath=str(c_file)) == []

    # Valido mas nao e lista
    c_file.write_text('"string"', encoding="utf-8")
    assert gui.load_saved_completed(filepath=str(c_file)) == []


def test_save_queue_converts_traduzindo_to_pausado_on_disk(tmp_path):
    q_file = tmp_path / ".gui_queue.json"
    book = tmp_path / "livro.epub"
    book.write_text("x", encoding="utf-8")

    items = [{"path": str(book), "status": gui.STATUS_TRADUZINDO, "percent": 75}]
    gui.save_queue_state(items, filepath=str(q_file))

    # Leitura direta do json gravado no disco
    import json

    data = json.loads(q_file.read_text(encoding="utf-8"))
    assert data[0]["status"] == gui.STATUS_PAUSADO
    assert data[0]["percent"] == 75


def test_cleanup_batch_artifacts_requires_exact_book_ownership(tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "BASE_DIR", str(tmp_path))
    batch_dir = tmp_path / "batch_files"
    batch_dir.mkdir()
    own = batch_dir / "a_info.json"
    own.write_text("{}", encoding="utf-8")
    other = batch_dir / "another_book_info.json"
    other.write_text("{}", encoding="utf-8")
    spaced = batch_dir / "book_with_spaces_info.json"
    spaced.write_text("{}", encoding="utf-8")
    orig = tmp_path / "a.epub"
    orig.write_text("orig", encoding="utf-8")
    trans = tmp_path / "a_bilingual.epub"
    trans.write_text("translated", encoding="utf-8")
    spaced_orig = tmp_path / "book with spaces.epub"
    spaced_orig.write_text("orig", encoding="utf-8")
    spaced_trans = tmp_path / "book with spaces_bilingual.epub"
    spaced_trans.write_text("translated", encoding="utf-8")

    artifacts = gui.get_artifacts_to_cleanup(str(orig), str(trans))

    assert str(own.resolve()) in artifacts
    assert str(other.resolve()) not in artifacts
    assert str(spaced.resolve()) in gui.get_artifacts_to_cleanup(
        str(spaced_orig), str(spaced_trans)
    )


def test_old_bilingual_output_does_not_authorize_cleanup_during_current_run(
    tmp_path, monkeypatch
):
    from queue import Queue
    from types import SimpleNamespace

    monkeypatch.setattr(gui, "BASE_DIR", str(tmp_path))

    orig = tmp_path / "old.epub"
    orig.write_text("original", encoding="utf-8")
    stale = tmp_path / "old_bilingual.epub"
    stale.write_text("previous run", encoding="utf-8")

    app = SimpleNamespace(
        book_queue=[
            {"path": str(orig), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        stop_requested=False,
        pause_requested=False,
        engine_var=SimpleNamespace(get=lambda: "Codex CLI"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: ""),
        cleanup_var=SimpleNamespace(get=lambda: True),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )
    app._run_cli_book = lambda *args: (True, None)

    gui.TranslatorApp._run_queue(app)

    assert orig.exists()
    assert stale.read_text(encoding="utf-8") == "previous run"


def test_failed_queue_item_is_not_retried_before_ui_consumes_status(monkeypatch):
    from queue import Queue
    from types import SimpleNamespace

    monkeypatch.setattr(gui, "save_queue_state", lambda *a, **k: None)
    app = SimpleNamespace(
        book_queue=[
            {
                "path": "missing-is-not-read.epub",
                "status": gui.STATUS_PENDENTE,
                "percent": None,
            }
        ],
        completed_books=[],
        stop_requested=False,
        pause_requested=False,
        paused=False,
        queue_running=True,
        engine_var=SimpleNamespace(get=lambda: "Codex CLI"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: ""),
        cleanup_var=SimpleNamespace(get=lambda: False),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        btn_run=SimpleNamespace(configure=lambda **kw: None),
        btn_pause=SimpleNamespace(configure=lambda **kw: None),
        btn_stop=SimpleNamespace(configure=lambda **kw: None),
        progress_lbl=SimpleNamespace(configure=lambda **kw: None),
        _refresh_queue_view=lambda: None,
        _refresh_completed_view=lambda: None,
        _update_run_button_label=lambda: None,
        _append_log_text=lambda _text: None,
        winfo_exists=lambda: False,
        log_queue=Queue(),
    )
    calls = []
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )

    def fail_once(*args):
        calls.append(args[0])
        return (len(calls) > 1), None

    app._run_cli_book = fail_once

    gui.TranslatorApp._run_queue(app)

    assert calls == ["missing-is-not-read.epub"]
    assert app.book_queue[0]["status"] == gui.STATUS_PENDENTE
    gui.TranslatorApp._drain_log_queue(app)
    assert app.book_queue[0]["status"] == gui.STATUS_ERRO


def test_build_translate_command_batching_parallelism_and_no_thinking():
    codex_cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "Codex CLI (ChatGPT Plus)",
        "pt-br",
        effort="medium",
    )
    assert "--max-batch-units" in codex_cmd and "32" in codex_cmd
    assert "--accumulated_num" in codex_cmd and "2400" in codex_cmd
    assert "--parallel-workers" not in codex_cmd

    openai_cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-x",
        has_checkpoint=True,
        resume_wanted=True,
        effort="none (--no-thinking)",
    )
    assert "--max-batch-units" in openai_cmd and "32" in openai_cmd
    assert "--parallel-workers" in openai_cmd and "4" in openai_cmd
    assert "--accumulated_num" not in openai_cmd
    assert "--resume" in openai_cmd
    assert "--no-thinking" in openai_cmd
    assert "--effort" not in openai_cmd

    codex_none_cmd = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "Codex CLI (ChatGPT Plus)",
        "pt-br",
        effort="none (--no-thinking)",
    )
    assert "--no-thinking" not in codex_none_cmd
    assert "--effort" in codex_none_cmd and "low" in codex_none_cmd


def test_upload_selected_completed_to_gdrive_uses_completed_listbox_and_path(
    monkeypatch, tmp_path
):
    from types import SimpleNamespace

    translated = tmp_path / "livro_bilingual.epub"
    translated.write_text("ok", encoding="utf-8")

    uploaded = []
    infos = []
    monkeypatch.setattr(
        gui,
        "upload_to_gdrive",
        lambda path, folder_id=None, log_callback=None: uploaded.append(
            (path, folder_id)
        )
        or True,
    )
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda *args: infos.append(args))

    app = SimpleNamespace(
        completed_listbox=SimpleNamespace(curselection=lambda: (0,)),
        completed_books=[{"name": translated.name, "path": str(translated)}],
        gdrive_folder_id_var=SimpleNamespace(get=lambda: "folder_xyz"),
        log=lambda *args: None,
    )

    gui.TranslatorApp.upload_selected_completed_to_gdrive(app)

    assert uploaded == [(str(translated), "folder_xyz")]
    assert len(infos) == 1


def test_run_config_is_frozen_and_worker_never_reads_live_tk_vars(
    monkeypatch, tmp_path
):
    from dataclasses import FrozenInstanceError
    from queue import Queue
    from types import SimpleNamespace

    import pytest

    cfg = gui.RunConfig(
        engine="OpenAI (API Key)",
        lang="pt-br",
        api_key="sk-snap",
        model="gpt-6-luna",
        effort="medium",
        deliver_dir=str(tmp_path),
        single_mode=True,
        resume_wanted=True,
        continue_on_error=True,
        cleanup=False,
        gdrive_upload=True,
        gdrive_folder_id="folder_snap_123",
    )
    with pytest.raises(FrozenInstanceError):
        cfg.lang = "en"
    with pytest.raises(FrozenInstanceError):
        cfg.gdrive_folder_id = "other"

    def forbidden():
        raise AssertionError("Worker thread must not read live Tk variables")

    book = tmp_path / "livro.epub"
    book.write_text("orig", encoding="utf-8")
    translated = tmp_path / "livro_bilingual.epub"
    translated.write_text("trans", encoding="utf-8")

    uploaded = []
    monkeypatch.setattr(
        gui,
        "upload_to_gdrive",
        lambda path, folder_id=None, log_callback=None: uploaded.append(
            (path, folder_id)
        )
        or True,
    )

    seen = []
    app = SimpleNamespace(
        book_queue=[
            {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        stop_requested=False,
        pause_requested=False,
        engine_var=SimpleNamespace(get=forbidden),
        lang_var=SimpleNamespace(get=forbidden),
        key_var=SimpleNamespace(get=forbidden),
        model_var=SimpleNamespace(get=forbidden),
        effort_var=SimpleNamespace(get=forbidden),
        deliver_dir=SimpleNamespace(get=forbidden),
        single_var=SimpleNamespace(get=forbidden),
        resume_var=SimpleNamespace(get=forbidden),
        continue_on_error_var=SimpleNamespace(get=forbidden),
        cleanup_var=SimpleNamespace(get=forbidden),
        gdrive_var=SimpleNamespace(get=forbidden),
        gdrive_folder_id_var=SimpleNamespace(get=forbidden),
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )
    app._run_process = lambda cmd, idx: (seen.append(cmd) or True, str(translated))
    app._run_cli_book = lambda *args: gui.TranslatorApp._run_cli_book(app, *args)

    gui.TranslatorApp._run_queue(app, run_config=cfg)

    assert len(seen) == 1
    cmd = seen[0]
    assert "sk-snap" in cmd
    assert "gpt-6-luna" in cmd
    assert "--single_translate" in cmd
    assert uploaded == [(str(translated), "folder_snap_123")]
    events = list(app.log_queue.queue)
    assert ("queue_done", False, {"completed": 1, "failed": 0, "canceled": 0}) in events


def test_stop_translation_debounces_duplicate_and_idle_clicks(monkeypatch):
    from queue import Queue
    from types import SimpleNamespace

    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *args, **kwargs: True)

    terminated = []
    btn_stop_states = []
    btn_pause_states = []
    lbl_texts = []
    bar_calls = []

    class FakeBar:
        def configure(self, **kw):
            bar_calls.append(("configure", kw))

        def start(self, interval=None):
            bar_calls.append(("start", interval))

        def stop(self):
            bar_calls.append(("stop", None))

    app = SimpleNamespace(
        queue_running=False,
        stop_requested=False,
        pause_requested=False,
        running_proc=SimpleNamespace(
            poll=lambda: None, terminate=lambda: terminated.append(True)
        ),
        btn_stop=SimpleNamespace(configure=lambda **kw: btn_stop_states.append(kw)),
        btn_pause=SimpleNamespace(configure=lambda **kw: btn_pause_states.append(kw)),
        progress_lbl=SimpleNamespace(configure=lambda **kw: lbl_texts.append(kw)),
        progress_bar=FakeBar(),
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))

    # Idle click is ignored
    gui.TranslatorApp.stop_translation(app)
    assert app.stop_requested is False
    assert terminated == []
    assert list(app.log_queue.queue) == []

    # Active click cancels once; duplicate click is ignored
    app.queue_running = True
    gui.TranslatorApp.stop_translation(app)
    gui.TranslatorApp.stop_translation(app)

    assert app.stop_requested is True
    assert len(terminated) == 1
    assert btn_stop_states == [{"state": gui.tk.DISABLED}]
    assert btn_pause_states == [{"state": gui.tk.DISABLED}]
    assert lbl_texts == [{"text": "Cancelando fila..."}]
    assert ("configure", {"mode": "indeterminate"}) in bar_calls
    logs = [ev[1] for ev in list(app.log_queue.queue) if ev[0] == "log"]
    assert len(logs) == 1 and "[CANCELADO]" in logs[0]


def test_upload_selected_completed_sets_busy_summary_and_restores_on_done(
    monkeypatch, tmp_path
):
    import threading
    from queue import Queue
    from types import SimpleNamespace

    translated = tmp_path / "obra_traduzida.epub"
    translated.write_text("ok", encoding="utf-8")

    started = threading.Event()
    release = threading.Event()

    def fake_upload(path, folder_id=None, log_callback=None):
        started.set()
        release.wait(timeout=3)
        return True

    monkeypatch.setattr(gui, "upload_to_gdrive", fake_upload)
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda *args: None)

    summary_texts = []
    refreshed = []
    btn_states = []

    app = SimpleNamespace(
        completed_listbox=SimpleNamespace(curselection=lambda: (0,)),
        completed_books=[{"name": translated.name, "path": str(translated)}],
        gdrive_folder_id_var=SimpleNamespace(get=lambda: "folder_xyz"),
        btn_gdrive_upload=SimpleNamespace(
            configure=lambda **kw: btn_states.append(kw["state"])
        ),
        completed_summary_lbl=SimpleNamespace(
            configure=lambda **kw: summary_texts.append(kw["text"])
        ),
        _refresh_completed_view=lambda: refreshed.append(True),
        gdrive_uploading=False,
        log_queue=Queue(),
        _append_log_text=lambda text: None,
        winfo_exists=lambda: True,
        after=lambda *args: None,
        _drain_log_queue=lambda: None,
    )
    app.log = lambda text: app.log_queue.put(("log", text))

    gui.TranslatorApp.upload_selected_completed_to_gdrive(app)
    assert started.wait(timeout=3)
    assert summary_texts == [f"Enviando '{translated.name}' para o Google Drive..."]
    assert btn_states == [gui.tk.DISABLED]

    release.set()
    import time

    deadline = time.monotonic() + 3
    while app.log_queue.empty() and time.monotonic() < deadline:
        time.sleep(0.01)
    gui.TranslatorApp._drain_log_queue(app)

    assert app.gdrive_uploading is False
    assert btn_states[-1] == gui.tk.NORMAL
    assert refreshed == [True]


def test_upload_selected_completed_to_gdrive_blocks_when_folder_id_empty(
    monkeypatch, tmp_path
):
    from types import SimpleNamespace

    translated = tmp_path / "livro_bilingual.epub"
    translated.write_text("ok", encoding="utf-8")

    uploaded = []
    warnings = []
    logs = []
    monkeypatch.delenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", raising=False)
    monkeypatch.setattr(gui, "GDRIVE_FOLDER_ID", "")
    monkeypatch.setattr(
        gui,
        "upload_to_gdrive",
        lambda *args, **kwargs: uploaded.append((args, kwargs)) or True,
    )
    monkeypatch.setattr(
        gui.messagebox, "showwarning", lambda *args: warnings.append(args)
    )

    app = SimpleNamespace(
        completed_listbox=SimpleNamespace(curselection=lambda: (0,)),
        completed_books=[{"name": translated.name, "path": str(translated)}],
        gdrive_folder_id_var=SimpleNamespace(get=lambda: "   "),
        log=logs.append,
    )

    gui.TranslatorApp.upload_selected_completed_to_gdrive(app)

    assert not uploaded
    assert len(warnings) == 1
    assert any(
        "Pasta Google Drive (ID):" in line and "BOOKCONVERTER_GDRIVE_FOLDER_ID" in line
        for line in logs
    )


def test_get_gdrive_folder_id_precedence_gui_then_env(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", "folder_from_env")
    monkeypatch.setattr(gui, "GDRIVE_FOLDER_ID", "")

    app_override = SimpleNamespace(
        gdrive_folder_id_var=SimpleNamespace(get=lambda: "  folder_from_gui  ")
    )
    assert gui.TranslatorApp._get_gdrive_folder_id(app_override) == "folder_from_gui"

    app_empty = SimpleNamespace(gdrive_folder_id_var=SimpleNamespace(get=lambda: "   "))
    assert gui.TranslatorApp._get_gdrive_folder_id(app_empty) == "folder_from_env"

    monkeypatch.delenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", raising=False)
    assert gui.TranslatorApp._get_gdrive_folder_id(app_empty) == ""


def test_load_saved_prefs_defaults_and_corrupted_fallback(tmp_path):
    missing = tmp_path / ".gui_prefs.json"
    prefs = gui.load_saved_prefs(filepath=str(missing))
    assert prefs == {
        "engine": "Codex CLI (ChatGPT Plus)",
        "model": "gpt-6.2-sol",
        "effort": "medium",
        "lang": "pt-br",
        "deliver_dir": "",
        "single_var": True,
        "resume_var": True,
        "continue_on_error_var": True,
        "cleanup_var": False,
        "gdrive_var": False,
        "gdrive_folder_id": "",
        "glossary_path": "",
        "glossary_auto": False,
        "prompt_arg": "",
        "test_num": 10,
        "batch_api": False,
        "api_base": "",
        "proxy": "",
        "provider": "",
        "translation_color": "",
        "translation_style": "",
        "context_mode": "",
        "source_lang": "auto",
        "parallel_workers": 4,
        "temperature": "",
        "translate_tags": "",
        "exclude_translate_tags": "",
    }
    assert gui.GDRIVE_FOLDER_ID == ""

    # Corrupted JSON
    missing.write_text("{json_quebrado", encoding="utf-8")
    assert gui.load_saved_prefs(filepath=str(missing)) == gui.DEFAULT_GUI_PREFS

    # Valid JSON but wrong root type
    missing.write_text('["not", "a", "dict"]', encoding="utf-8")
    assert gui.load_saved_prefs(filepath=str(missing)) == gui.DEFAULT_GUI_PREFS

    # Wrong field types or unknown enum values fall back to defaults per field
    missing.write_text(
        '{"engine": "Unknown Engine", "model": 123, "effort": "turbo", '
        '"lang": "   ", "deliver_dir": 99, '
        '"cleanup_var": "yes", "gdrive_var": 1, "gdrive_folder_id": 42, "single_var": false}',
        encoding="utf-8",
    )
    loaded = gui.load_saved_prefs(filepath=str(missing))
    assert loaded["engine"] == gui.DEFAULT_GUI_PREFS["engine"]
    assert loaded["model"] == gui.DEFAULT_GUI_PREFS["model"]
    assert loaded["effort"] == gui.DEFAULT_GUI_PREFS["effort"]
    assert loaded["lang"] == gui.DEFAULT_GUI_PREFS["lang"]
    assert loaded["deliver_dir"] == ""
    assert loaded["single_var"] is False
    assert loaded["cleanup_var"] is False
    assert loaded["gdrive_var"] is False
    assert loaded["gdrive_folder_id"] == ""


def test_save_and_load_prefs_roundtrip(tmp_path):
    prefs_file = tmp_path / ".gui_prefs.json"
    saved = {
        "engine": "OpenAI (API Key)",
        "model": "  gpt-4o  ",
        "effort": "high",
        "lang": "  en  ",
        "deliver_dir": "  /tmp/entregas  ",
        "single_var": False,
        "resume_var": False,
        "continue_on_error_var": False,
        "cleanup_var": True,
        "gdrive_var": True,
        "gdrive_folder_id": "  my_drive_folder_42  ",
    }

    gui.save_prefs(saved, filepath=str(prefs_file))
    assert prefs_file.exists()
    assert not (tmp_path / ".gui_prefs.json.tmp").exists()

    loaded = gui.load_saved_prefs(filepath=str(prefs_file))
    assert loaded == {
        "engine": "OpenAI (API Key)",
        "model": "gpt-4o",
        "effort": "high",
        "lang": "en",
        "deliver_dir": "/tmp/entregas",
        "single_var": False,
        "resume_var": False,
        "continue_on_error_var": False,
        "cleanup_var": True,
        "gdrive_var": True,
        "gdrive_folder_id": "my_drive_folder_42",
        "glossary_path": "",
        "glossary_auto": False,
        "prompt_arg": "",
        "test_num": 10,
        "batch_api": False,
        "api_base": "",
        "proxy": "",
        "provider": "",
        "translation_color": "",
        "translation_style": "",
        "context_mode": "",
        "source_lang": "auto",
        "parallel_workers": 4,
        "temperature": "",
        "translate_tags": "",
        "exclude_translate_tags": "",
    }


def test_run_queue_with_default_settings_preserves_original_and_skips_gdrive(
    tmp_path, monkeypatch
):
    from queue import Queue
    from types import SimpleNamespace

    orig = tmp_path / "livro.epub"
    orig.write_text("original", encoding="utf-8")
    trans = tmp_path / "livro_bilingual.epub"
    trans.write_text("traduzido", encoding="utf-8")

    uploads = []
    monkeypatch.setattr(
        gui, "upload_to_gdrive", lambda *args, **kwargs: uploads.append((args, kwargs))
    )

    app = SimpleNamespace(
        book_queue=[
            {"path": str(orig), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        stop_requested=False,
        pause_requested=False,
        engine_var=SimpleNamespace(get=lambda: "Codex CLI"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: ""),
        cleanup_var=SimpleNamespace(get=lambda: False),
        gdrive_var=SimpleNamespace(get=lambda: False),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: ""),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )
    app._run_cli_book = lambda *args: (True, str(trans))

    gui.TranslatorApp._run_queue(app)

    assert orig.exists()
    assert trans.exists()
    assert not uploads


def test_run_queue_blocks_auto_gdrive_upload_when_folder_id_empty(
    tmp_path, monkeypatch
):
    from queue import Queue
    from types import SimpleNamespace

    orig = tmp_path / "livro.epub"
    orig.write_text("original", encoding="utf-8")
    trans = tmp_path / "livro_bilingual.epub"
    trans.write_text("traduzido", encoding="utf-8")

    uploads = []
    monkeypatch.delenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", raising=False)
    monkeypatch.setattr(gui, "GDRIVE_FOLDER_ID", "")
    monkeypatch.setattr(
        gui, "upload_to_gdrive", lambda *args, **kwargs: uploads.append((args, kwargs))
    )

    app = SimpleNamespace(
        book_queue=[
            {"path": str(orig), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        stop_requested=False,
        pause_requested=False,
        engine_var=SimpleNamespace(get=lambda: "Codex CLI"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: ""),
        cleanup_var=SimpleNamespace(get=lambda: False),
        gdrive_var=SimpleNamespace(get=lambda: True),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: ""),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )
    app._run_cli_book = lambda *args: (True, str(trans))

    gui.TranslatorApp._run_queue(app)

    assert not uploads
    logged = []
    while not app.log_queue.empty():
        item = app.log_queue.get_nowait()
        if item[0] == "log":
            logged.append(item[1])
    assert any(
        "Pasta Google Drive (ID):" in msg and "BOOKCONVERTER_GDRIVE_FOLDER_ID" in msg
        for msg in logged
    )


def test_clear_queue_confirms_before_wiping_and_keeps_queue_on_no(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    q_file = tmp_path / ".gui_queue.json"
    book1 = tmp_path / "livro1.epub"
    book1.write_text("1", encoding="utf-8")
    book2 = tmp_path / "livro2.epub"
    book2.write_text("2", encoding="utf-8")

    initial_items = [
        {"path": str(book1), "status": gui.STATUS_PENDENTE, "percent": None},
        {"path": str(book2), "status": gui.STATUS_PAUSADO, "percent": 42},
    ]
    monkeypatch.setattr(gui, "QUEUE_FILE", str(q_file))
    gui.save_queue_state(initial_items)
    initial_disk = q_file.read_text(encoding="utf-8")

    prompts = []
    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda title, msg, **kwargs: (prompts.append((title, msg, kwargs)), False)[1],
    )

    refreshed = []
    updated_btn = []
    app = SimpleNamespace(
        queue_running=False,
        paused=True,
        book_queue=list(initial_items),
        _refresh_queue_view=lambda: refreshed.append(True),
        _update_run_button_label=lambda: updated_btn.append(True),
    )

    # Clicking No leaves book_queue and .gui_queue.json untouched
    gui.TranslatorApp.clear_queue(app)
    assert len(prompts) == 1
    assert prompts[0][0] == "Confirmar"
    assert "2 livros" in prompts[0][1]
    assert prompts[0][2].get("default") == gui.messagebox.NO
    assert len(app.book_queue) == 2
    assert app.paused is True
    assert q_file.read_text(encoding="utf-8") == initial_disk
    assert not refreshed
    assert not updated_btn

    # Clicking Yes clears book_queue and updates .gui_queue.json
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **kw: True)
    gui.TranslatorApp.clear_queue(app)
    assert app.book_queue == []
    assert app.paused is False
    assert q_file.read_text(encoding="utf-8").strip() == "[]"
    assert len(refreshed) == 1
    assert len(updated_btn) == 1

    # Empty queue does not prompt again
    empty_prompts = []
    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda *a, **kw: empty_prompts.append(a) or True,
    )
    gui.TranslatorApp.clear_queue(app)
    assert not empty_prompts


def test_cleanup_toggle_shows_one_time_warning(tmp_path, monkeypatch):
    from types import SimpleNamespace

    prefs_file = tmp_path / ".gui_prefs.json"
    monkeypatch.setattr(gui, "PREFS_FILE", str(prefs_file))

    warnings = []
    monkeypatch.setattr(
        gui.messagebox, "showwarning", lambda *args: warnings.append(args)
    )

    cleanup_state = {"val": True}
    app = SimpleNamespace(
        _loading_prefs=False,
        _cleanup_warning_shown=False,
        single_var=SimpleNamespace(get=lambda: True),
        resume_var=SimpleNamespace(get=lambda: True),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        cleanup_var=SimpleNamespace(get=lambda: cleanup_state["val"]),
        gdrive_var=SimpleNamespace(get=lambda: False),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: ""),
    )

    # First toggle False -> True shows warning mentioning os.remove
    gui.TranslatorApp._on_cleanup_toggle(app)
    assert len(warnings) == 1
    assert "os.remove" in warnings[0][1]
    assert app._cleanup_warning_shown is True
    assert gui.load_saved_prefs(filepath=str(prefs_file))["cleanup_var"] is True

    # Toggling off and back on does not show warning again
    cleanup_state["val"] = False
    gui.TranslatorApp._on_cleanup_toggle(app)
    cleanup_state["val"] = True
    gui.TranslatorApp._on_cleanup_toggle(app)
    assert len(warnings) == 1


def test_error_and_canceled_notes_persist_and_appear_in_queue_item_label(tmp_path):
    q_file = tmp_path / ".gui_queue.json"
    err_book = tmp_path / "falhou.epub"
    err_book.write_text("err", encoding="utf-8")
    cancel_book = tmp_path / "cancelado.epub"
    cancel_book.write_text("cancel", encoding="utf-8")

    items = [
        {
            "path": str(err_book),
            "status": gui.STATUS_ERRO,
            "percent": 0,
            "note": "Processo falhou (código 2)",
        },
        {
            "path": str(cancel_book),
            "status": gui.STATUS_CANCELADO,
            "percent": 15,
            "note": "Cancelado pelo usuário",
        },
    ]

    gui.save_queue_state(items, filepath=str(q_file))
    loaded = gui.load_saved_queue(filepath=str(q_file))

    assert loaded[0]["note"] == "Processo falhou (código 2)"
    assert loaded[1]["note"] == "Cancelado pelo usuário"
    assert gui.queue_item_label(loaded[0]) == "Processo falhou (código 2)"
    assert gui.queue_item_label(loaded[1]) == "Cancelado pelo usuário"


def test_run_process_captures_nonzero_exit_and_launch_error_notes(monkeypatch):
    from queue import Queue
    from types import SimpleNamespace

    class FakeProc:
        def __init__(self, returncode):
            self.stdout = iter(["linha de log\n"])
            self.returncode = returncode

        def wait(self):
            return self.returncode

    app = SimpleNamespace(
        pause_requested=False,
        stop_requested=False,
        last_stop_status=None,
        running_proc=None,
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_percent = lambda *args: None

    monkeypatch.setattr(gui.subprocess, "Popen", lambda *a, **k: FakeProc(2))
    ok, _ = gui.TranslatorApp._run_process(app, ["py", "make_book.py"], "livro.epub")
    assert ok is False
    assert app.last_error_note == "Processo falhou (código 2)"

    def boom(*a, **k):
        raise FileNotFoundError("python nao encontrado")

    monkeypatch.setattr(gui.subprocess, "Popen", boom)
    ok, _ = gui.TranslatorApp._run_process(app, ["py", "make_book.py"], "livro.epub")
    assert ok is False
    assert "Erro ao executar" in app.last_error_note
    assert "python nao encontrado" in app.last_error_note


def test_run_queue_reports_counts_and_on_queue_finished_keeps_summary(
    tmp_path, monkeypatch
):
    from queue import Queue
    from types import SimpleNamespace

    ok_book = tmp_path / "ok.epub"
    ok_book.write_text("ok", encoding="utf-8")
    err_book = tmp_path / "err.epub"
    err_book.write_text("err", encoding="utf-8")
    cancel_book = tmp_path / "cancel.epub"
    cancel_book.write_text("cancel", encoding="utf-8")

    progress = {}
    app = SimpleNamespace(
        book_queue=[
            {"path": str(ok_book), "status": gui.STATUS_PENDENTE, "percent": None},
            {"path": str(err_book), "status": gui.STATUS_PENDENTE, "percent": None},
            {"path": str(cancel_book), "status": gui.STATUS_PENDENTE, "percent": None},
        ],
        stop_requested=False,
        pause_requested=False,
        paused=False,
        queue_running=True,
        engine_var=SimpleNamespace(get=lambda: "Codex CLI"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: ""),
        cleanup_var=SimpleNamespace(get=lambda: False),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        btn_run=SimpleNamespace(configure=lambda **kw: None),
        btn_pause=SimpleNamespace(configure=lambda **kw: None),
        btn_stop=SimpleNamespace(configure=lambda **kw: None),
        progress_lbl=SimpleNamespace(configure=lambda **kw: progress.update(kw)),
        completed_books=[],
        _refresh_queue_view=lambda: None,
        _refresh_completed_view=lambda: None,
        _append_log_text=lambda _text: None,
        winfo_exists=lambda: False,
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )
    app._update_run_button_label = lambda: None

    def run_cli(book_path, *_args):
        if book_path == str(ok_book):
            return True, None
        if book_path == str(err_book):
            app.last_error_note = "Processo falhou (código 1)"
            return False, None
        app.stop_requested = True
        return False, None

    app._run_cli_book = run_cli
    monkeypatch.setattr(gui, "save_queue_state", lambda *a, **k: None)
    monkeypatch.setattr(gui, "save_completed_state", lambda *a, **k: None)

    gui.TranslatorApp._run_queue(app)

    done_events = [e for e in list(app.log_queue.queue) if e[0] == "queue_done"]
    assert done_events == [
        ("queue_done", False, {"completed": 1, "failed": 1, "canceled": 1})
    ]

    gui.TranslatorApp._drain_log_queue(app)

    by_path = {item["path"]: item for item in app.book_queue}
    assert str(ok_book) not in by_path
    assert by_path[str(err_book)]["status"] == gui.STATUS_ERRO
    assert by_path[str(err_book)]["note"] == "Processo falhou (código 1)"
    assert by_path[str(cancel_book)]["status"] == gui.STATUS_CANCELADO
    assert by_path[str(cancel_book)]["note"] == "Cancelado pelo usuário"
    assert progress["text"] == "Concluído: 1 sucesso(s), 1 erro(s), 1 cancelado(s)"


def test_run_queue_uses_gdrive_folder_id_snapshot_without_reading_live_tk_var(
    tmp_path, monkeypatch
):
    from queue import Queue
    from types import SimpleNamespace

    orig = tmp_path / "livro.epub"
    orig.write_text("original", encoding="utf-8")
    trans = tmp_path / "livro_bilingual.epub"
    trans.write_text("traduzido", encoding="utf-8")

    uploads = []
    monkeypatch.setattr(
        gui,
        "upload_to_gdrive",
        lambda path, folder_id=None, log_callback=None: uploads.append(
            (path, folder_id)
        ),
    )

    builder_app = SimpleNamespace(
        engine_var=SimpleNamespace(get=lambda: "Codex CLI"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: ""),
        model_var=SimpleNamespace(get=lambda: ""),
        effort_var=SimpleNamespace(get=lambda: ""),
        deliver_dir=SimpleNamespace(get=lambda: ""),
        single_var=SimpleNamespace(get=lambda: True),
        resume_var=SimpleNamespace(get=lambda: True),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        cleanup_var=SimpleNamespace(get=lambda: False),
        gdrive_var=SimpleNamespace(get=lambda: True),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: "  folder_snap_99  "),
    )
    cfg = gui.TranslatorApp._build_run_config(builder_app)
    assert cfg.gdrive_folder_id == "folder_snap_99"

    def forbidden():
        raise AssertionError("Worker must not read gdrive_folder_id_var")

    app = SimpleNamespace(
        book_queue=[
            {"path": str(orig), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        stop_requested=False,
        pause_requested=False,
        gdrive_folder_id_var=SimpleNamespace(get=forbidden),
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )
    app._run_cli_book = lambda *args: (True, str(trans))

    gui.TranslatorApp._run_queue(app, run_config=cfg)

    assert uploads == [(str(trans), "folder_snap_99")]


def test_run_queue_uses_isolated_snapshot_and_mutates_book_queue_only_on_drain(
    tmp_path, monkeypatch
):
    from queue import Queue
    from types import SimpleNamespace

    monkeypatch.setattr(gui, "save_queue_state", lambda *a, **k: None)
    monkeypatch.setattr(gui, "save_completed_state", lambda *a, **k: None)

    b1 = tmp_path / "one.epub"
    b2 = tmp_path / "two.epub"
    b1.write_text("1", encoding="utf-8")
    b2.write_text("2", encoding="utf-8")

    live_items = [
        {
            "path": str(b1),
            "status": gui.STATUS_PAUSADO,
            "percent": 30,
            "note": "stale note",
            "_keep_edited": True,
            "_new_bundle": True,
        },
        {"path": str(b2), "status": gui.STATUS_PENDENTE, "percent": None},
    ]
    snapshot = [dict(item) for item in live_items]
    progress_texts = []
    app = SimpleNamespace(
        book_queue=live_items,
        completed_books=[],
        stop_requested=False,
        pause_requested=False,
        paused=False,
        queue_running=True,
        engine_var=SimpleNamespace(get=lambda: "Codex CLI"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: ""),
        cleanup_var=SimpleNamespace(get=lambda: False),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        btn_run=SimpleNamespace(configure=lambda **kw: None),
        btn_pause=SimpleNamespace(configure=lambda **kw: None),
        btn_stop=SimpleNamespace(configure=lambda **kw: None),
        progress_lbl=SimpleNamespace(
            configure=lambda **kw: progress_texts.append(kw.get("text"))
        ),
        _refresh_queue_view=lambda: None,
        _refresh_completed_view=lambda: None,
        _update_run_button_label=lambda: None,
        _append_log_text=lambda _text: None,
        winfo_exists=lambda: False,
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )

    def run_cli(book_path, *_args):
        if book_path == str(b1):
            app.last_error_note = "Falha simulada"
            return False, None
        return True, None

    app._run_cli_book = run_cli

    gui.TranslatorApp._run_queue(app, work_items=snapshot)

    # Worker never mutated live_items directly
    assert live_items[0]["status"] == gui.STATUS_PAUSADO
    assert live_items[0]["note"] == "stale note"
    assert live_items[0]["_keep_edited"] is True
    assert live_items[0]["_new_bundle"] is True
    assert live_items[1]["status"] == gui.STATUS_PENDENTE

    # Progress labels used local remaining count (2 then 1)
    queued_labels = [
        ev[1] for ev in list(app.log_queue.queue) if ev[0] == "progress_label"
    ]
    assert "(2 na fila)" in queued_labels[0]
    assert "(1 na fila)" in queued_labels[1]

    # Draining on main thread applies status/note updates, clears temp flags, and removes completed book
    gui.TranslatorApp._drain_log_queue(app)
    assert len(app.book_queue) == 1
    assert app.book_queue[0]["path"] == str(b1)
    assert app.book_queue[0]["status"] == gui.STATUS_ERRO
    assert app.book_queue[0]["note"] == "Falha simulada"
    assert "_keep_edited" not in app.book_queue[0]
    assert "_new_bundle" not in app.book_queue[0]
    assert len(app.completed_books) == 1


def test_stop_translation_confirms_locks_buttons_and_guards_reentry(monkeypatch):
    from types import SimpleNamespace

    terminated = []
    logs = []
    stop_cfg = {}
    pause_cfg = {}
    progress_cfg = {}

    class FakeProc:
        def poll(self):
            return None

        def terminate(self):
            assert stop_cfg.get("state") == gui.tk.DISABLED
            assert pause_cfg.get("state") == gui.tk.DISABLED
            terminated.append(True)

    app = SimpleNamespace(
        queue_running=True,
        stop_requested=False,
        pause_requested=False,
        running_proc=FakeProc(),
        btn_stop=SimpleNamespace(configure=lambda **kw: stop_cfg.update(kw)),
        btn_pause=SimpleNamespace(configure=lambda **kw: pause_cfg.update(kw)),
        progress_lbl=SimpleNamespace(configure=lambda **kw: progress_cfg.update(kw)),
        log=logs.append,
    )

    asked = []
    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda title, msg, **kw: asked.append((title, msg, kw)) or False,
    )
    gui.TranslatorApp.stop_translation(app)
    assert len(asked) == 1
    assert "Pausar" in asked[0][1]
    assert asked[0][2].get("default") == gui.messagebox.NO
    assert app.stop_requested is False
    assert terminated == []
    assert stop_cfg == {} and pause_cfg == {}

    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda title, msg, **kw: asked.append((title, msg, kw)) or True,
    )
    gui.TranslatorApp.stop_translation(app)
    assert len(asked) == 2
    assert app.stop_requested is True
    assert stop_cfg["state"] == gui.tk.DISABLED
    assert pause_cfg["state"] == gui.tk.DISABLED
    assert progress_cfg["text"] == "Cancelando fila..."
    assert terminated == [True]
    assert any("CANCELADO" in line for line in logs)

    # Re-entry guard: calling again while stop_requested is True does not prompt again
    gui.TranslatorApp.stop_translation(app)
    assert len(asked) == 2
    assert terminated == [True]


def test_build_run_config_snapshots_gdrive_folder_id_from_var_or_env(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv(gui.GDRIVE_FOLDER_ID_ENV, "env_folder_77")
    app = SimpleNamespace(
        engine_var=SimpleNamespace(get=lambda: "Codex CLI (ChatGPT Plus)"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: ""),
        model_var=SimpleNamespace(get=lambda: "gpt-6-luna"),
        effort_var=SimpleNamespace(get=lambda: "medium"),
        deliver_dir=SimpleNamespace(get=lambda: ""),
        single_var=SimpleNamespace(get=lambda: True),
        resume_var=SimpleNamespace(get=lambda: True),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        cleanup_var=SimpleNamespace(get=lambda: False),
        gdrive_var=SimpleNamespace(get=lambda: True),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: "  gui_folder_99  "),
    )
    cfg = gui.TranslatorApp._build_run_config(app)
    assert cfg.gdrive_upload is True
    assert cfg.gdrive_folder_id == "gui_folder_99"

    app.gdrive_folder_id_var = SimpleNamespace(get=lambda: "   ")
    cfg_env = gui.TranslatorApp._build_run_config(app)
    assert cfg_env.gdrive_folder_id == "env_folder_77"


def test_start_queue_prompts_when_gdrive_enabled_without_folder_id(
    monkeypatch, tmp_path
):
    from types import SimpleNamespace

    book = tmp_path / "livro.epub"
    book.write_text("epub", encoding="utf-8")

    monkeypatch.delenv(gui.GDRIVE_FOLDER_ID_ENV, raising=False)
    monkeypatch.setattr(gui, "GDRIVE_FOLDER_ID", "")

    began = []
    monkeypatch.setattr(
        gui.TranslatorApp,
        "_begin_queue_execution",
        lambda self: began.append(True),
    )

    asked = []
    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda title, msg, **kw: asked.append((title, msg, kw)) or False,
    )

    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        sample_running=False,
        paused=False,
        book_queue=[
            {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        engine_var=SimpleNamespace(
            get=lambda: "Google Tradutor (Grátis / Sem API Key)"
        ),
        key_var=SimpleNamespace(get=lambda: ""),
        gdrive_var=SimpleNamespace(get=lambda: True),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: ""),
    )

    # User declines -> does not start queue
    gui.TranslatorApp.start_queue(app)
    assert len(asked) == 1
    assert began == []

    # User confirms -> proceeds without upload
    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda title, msg, **kw: asked.append((title, msg, kw)) or True,
    )
    gui.TranslatorApp.start_queue(app)
    assert len(asked) == 2
    assert began == [True]

    # With folder ID filled -> no prompt
    app.gdrive_folder_id_var = SimpleNamespace(get=lambda: "folder_ok")
    gui.TranslatorApp.start_queue(app)
    assert len(asked) == 2
    assert began == [True, True]

    # PDF-only conversion run -> never prompts even if gdrive_var is True and ID is empty
    pdf_book = tmp_path / "doc.pdf"
    pdf_book.write_text("pdf", encoding="utf-8")
    app.gdrive_folder_id_var = SimpleNamespace(get=lambda: "")
    app.book_queue = [
        {
            "path": str(pdf_book),
            "status": gui.STATUS_PENDENTE,
            "percent": None,
            "pdf_epub": {
                "mode": gui.pej.MODE_CONVERT,
                "parser": gui.pej.PARSER_DOCLING,
                "pages": "",
            },
        }
    ]
    monkeypatch.setattr(
        gui.TranslatorApp, "_collect_pdf_epub_parsers", lambda self, runnable: set()
    )
    gui.TranslatorApp.start_queue(app)
    assert len(asked) == 2
    assert began == [True, True, True]


def test_remove_selected_last_paused_resets_pause_and_retries_failed_and_canceled(
    monkeypatch, tmp_path
):
    from types import SimpleNamespace

    paused_book = tmp_path / "pausado.epub"
    err_book = tmp_path / "erro.epub"
    cancel_book = tmp_path / "cancelado.epub"
    for p in (paused_book, err_book, cancel_book):
        p.write_text("data", encoding="utf-8")

    monkeypatch.setattr(gui, "save_queue_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **kw: True)

    btn_run_cfg = {}
    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        sample_running=False,
        paused=True,
        book_queue=[
            {"path": str(paused_book), "status": gui.STATUS_PAUSADO, "percent": 50},
            {"path": str(err_book), "status": gui.STATUS_ERRO, "percent": None},
            {"path": str(cancel_book), "status": gui.STATUS_CANCELADO, "percent": None},
        ],
        queue_listbox=SimpleNamespace(
            curselection=lambda: (0,),
            selection_clear=lambda *a: None,
        ),
        btn_run=SimpleNamespace(configure=lambda **kw: btn_run_cfg.update(kw)),
        btn_pause=SimpleNamespace(configure=lambda **kw: None),
        btn_stop=SimpleNamespace(configure=lambda **kw: None),
        engine_var=SimpleNamespace(
            get=lambda: "Google Tradutor (Grátis / Sem API Key)"
        ),
        key_var=SimpleNamespace(get=lambda: ""),
        gdrive_var=SimpleNamespace(get=lambda: False),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: ""),
        _refresh_queue_view=lambda: None,
        clear_log=lambda: None,
    )
    app._update_run_button_label = lambda: gui.TranslatorApp._update_run_button_label(
        app
    )

    gui.TranslatorApp.remove_selected(app)

    assert app.paused is False
    assert btn_run_cfg["text"] == "\u25b6 INICIAR FILA DE TRADU\u00c7\u00c3O"

    # Now start_queue() sees both ERRO and CANCELADO items as runnable and resets them
    started_threads = []

    class DummyThread:
        def __init__(self, target=None, daemon=None):
            self.target = target

        def start(self):
            started_threads.append(self.target)

    monkeypatch.setattr(gui.threading, "Thread", DummyThread)
    app._run_queue = lambda run_config=None: None

    gui.TranslatorApp.start_queue(app)

    assert len(started_threads) == 1
    assert [item["status"] for item in app.book_queue] == [
        gui.STATUS_PENDENTE,
        gui.STATUS_PENDENTE,
    ]


def test_remove_selected_keeps_paused_true_when_another_paused_item_remains(
    monkeypatch,
):
    from types import SimpleNamespace

    monkeypatch.setattr(gui, "save_queue_state", lambda *a, **kw: None)
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **kw: True)
    btn_run_cfg = {}
    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        paused=True,
        book_queue=[
            {"path": "p1.epub", "status": gui.STATUS_PAUSADO, "percent": 20},
            {"path": "p2.epub", "status": gui.STATUS_PAUSADO, "percent": 30},
        ],
        queue_listbox=SimpleNamespace(
            curselection=lambda: (0,),
            selection_clear=lambda *a: None,
        ),
        btn_run=SimpleNamespace(configure=lambda **kw: btn_run_cfg.update(kw)),
        _refresh_queue_view=lambda: None,
    )
    app._update_run_button_label = lambda: gui.TranslatorApp._update_run_button_label(
        app
    )

    gui.TranslatorApp.remove_selected(app)

    assert app.paused is True
    assert btn_run_cfg["text"] == "\u23f5 CONTINUAR FILA"


def test_run_queue_logs_gdrive_warning_without_reading_tk_var_when_folder_empty(
    monkeypatch, tmp_path
):
    from queue import Queue
    from types import SimpleNamespace

    monkeypatch.delenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", raising=False)
    monkeypatch.setattr(gui, "GDRIVE_FOLDER_ID", "")

    book = tmp_path / "livro.epub"
    book.write_text("orig", encoding="utf-8")
    translated = tmp_path / "livro_bilingual.epub"
    translated.write_text("trans", encoding="utf-8")
    uploaded = []

    monkeypatch.setattr(gui, "find_translated_book", lambda *_args: str(translated))
    monkeypatch.setattr(
        gui,
        "upload_to_gdrive",
        lambda *args, **kwargs: uploaded.append((args, kwargs)) or True,
    )

    def forbidden():
        raise AssertionError("Worker thread must not read live Tk variables")

    cfg = gui.RunConfig(
        engine="Codex CLI",
        lang="pt-br",
        api_key="",
        model="",
        effort="",
        deliver_dir="",
        single_mode=False,
        resume_wanted=False,
        continue_on_error=True,
        cleanup=False,
        gdrive_upload=True,
    )
    app = SimpleNamespace(
        book_queue=[
            {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        stop_requested=False,
        pause_requested=False,
        gdrive_folder_id_var=SimpleNamespace(get=forbidden),
        log_queue=Queue(),
    )
    app.log = lambda text: app.log_queue.put(("log", text))
    app._set_item_status = lambda *a, **kw: gui.TranslatorApp._set_item_status(
        app, *a, **kw
    )
    app._run_cli_book = lambda *args: (True, str(translated))

    gui.TranslatorApp._run_queue(app, run_config=cfg)

    assert not uploaded
    logs = [item[1] for item in app.log_queue.queue if item[0] == "log"]
    assert any("[AVISO GDRIVE]" in line for line in logs)


def test_build_run_config_snapshots_gdrive_folder_id_gui_over_env(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", "folder_from_env")
    monkeypatch.setattr(gui, "GDRIVE_FOLDER_ID", "")

    app_gui = SimpleNamespace(
        engine_var=SimpleNamespace(get=lambda: "Codex CLI"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        gdrive_var=SimpleNamespace(get=lambda: True),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: "  folder_from_gui  "),
    )
    cfg_gui = gui.TranslatorApp._build_run_config(app_gui)
    assert cfg_gui.gdrive_folder_id == "folder_from_gui"

    app_blank = SimpleNamespace(
        engine_var=SimpleNamespace(get=lambda: "Codex CLI"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        gdrive_var=SimpleNamespace(get=lambda: True),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: "   "),
    )
    cfg_env = gui.TranslatorApp._build_run_config(app_blank)
    assert cfg_env.gdrive_folder_id == "folder_from_env"

    monkeypatch.delenv("BOOKCONVERTER_GDRIVE_FOLDER_ID", raising=False)
    cfg_empty = gui.TranslatorApp._build_run_config(app_blank)
    assert cfg_empty.gdrive_folder_id == ""


def test_per_provider_key_storage_isolation_permissions_and_migration(tmp_path):
    import json
    import os
    import stat

    keys_file = tmp_path / ".gui_keys.json"
    legacy_file = tmp_path / ".gui_config.txt"

    # Save isolated keys; blank values and unknown providers are excluded
    gui.save_saved_keys(
        {
            "gemini": "  AIza-gem-1  ",
            "openai": "sk-openai-2",
            "anthropic": "   ",
            "unknown_vendor": "should-not-save",
        },
        filepath=str(keys_file),
    )
    assert keys_file.exists()
    assert not (tmp_path / ".gui_keys.json.tmp").exists()
    if os.name == "posix":
        mode = stat.S_IMODE(keys_file.stat().st_mode)
        assert mode == 0o600

    raw = json.loads(keys_file.read_text(encoding="utf-8"))
    assert raw == {"gemini": "AIza-gem-1", "openai": "sk-openai-2"}

    loaded = gui.load_saved_keys(
        filepath=str(keys_file), legacy_filepath=str(legacy_file)
    )
    assert loaded == {"gemini": "AIza-gem-1", "openai": "sk-openai-2"}

    # Corrupted JSON falls back cleanly to empty dict
    keys_file.write_text("{corrupt", encoding="utf-8")
    assert (
        gui.load_saved_keys(filepath=str(keys_file), legacy_filepath=str(legacy_file))
        == {}
    )

    # Legacy migration on first load when .gui_keys.json does not exist
    keys_file.unlink()
    legacy_file.write_text("sk-ant-legacy-claude\n", encoding="utf-8")
    migrated = gui.load_saved_keys(
        filepath=str(keys_file), legacy_filepath=str(legacy_file)
    )
    assert migrated == {"anthropic": "sk-ant-legacy-claude"}
    assert keys_file.exists()

    # Legacy migration with OpenAI prefix
    keys_file.unlink()
    legacy_file.write_text("sk-legacy-openai", encoding="utf-8")
    assert gui.load_saved_keys(
        filepath=str(keys_file), legacy_filepath=str(legacy_file)
    ) == {"openai": "sk-legacy-openai"}

    # Legacy migration with unrecognized prefix falls back to default_provider
    keys_file.unlink()
    legacy_file.write_text("custom-legacy-token", encoding="utf-8")
    assert gui.load_saved_keys(
        filepath=str(keys_file),
        legacy_filepath=str(legacy_file),
        default_provider="gemini",
    ) == {"gemini": "custom-legacy-token"}


def test_build_translate_command_omits_key_when_blank_and_includes_when_provided():
    for engine, expected_fmt in (
        ("Google Gemini API", "gemini"),
        ("OpenAI (API Key)", "openai"),
        ("Claude (Anthropic API Key)", "anthropic"),
    ):
        cmd_blank = gui.build_translate_command(
            "py.exe", "livro.epub", engine, "pt-br", api_key=""
        )
        assert "--api_format" in cmd_blank and expected_fmt in cmd_blank
        assert "--key" not in cmd_blank

        cmd_spaces = gui.build_translate_command(
            "py.exe", "livro.epub", engine, "pt-br", api_key="   "
        )
        assert "--key" not in cmd_spaces

        cmd_explicit = gui.build_translate_command(
            "py.exe", "livro.epub", engine, "pt-br", api_key="  secret-123  "
        )
        idx = cmd_explicit.index("--key")
        assert cmd_explicit[idx + 1] == "secret-123"


def test_start_queue_allows_env_keys_and_blocks_when_both_missing(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    book = tmp_path / "livro.epub"
    book.write_text("epub", encoding="utf-8")

    all_env_vars = {name for names in gui.FORMAT_ENV_KEYS.values() for name in names}
    for name in all_env_vars:
        monkeypatch.delenv(name, raising=False)

    errors = []
    started = []
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda title, msg: errors.append(msg)
    )
    monkeypatch.setattr(
        gui.TranslatorApp,
        "_begin_queue_execution",
        lambda self: started.append(self.engine_var.get()),
    )

    def _make_app(engine, key=""):
        return SimpleNamespace(
            queue_running=False,
            queue_checking=False,
            sample_running=False,
            paused=False,
            book_queue=[
                {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
            ],
            engine_var=SimpleNamespace(get=lambda: engine),
            key_var=SimpleNamespace(get=lambda: key),
        )

    cases = (
        ("Google Gemini API", "GEMINI_API_KEY"),
        ("OpenAI (API Key)", "OPENAI_API_KEY"),
        ("Claude (Anthropic API Key)", "ANTHROPIC_API_KEY"),
        ("OpenAI (API Key)", "BBM_API_KEY"),
    )
    for engine, env_var in cases:
        # Missing both GUI key and env var -> error dialog, no start
        errors.clear()
        started.clear()
        gui.TranslatorApp.start_queue(_make_app(engine, ""))
        assert len(errors) == 1 and "API Key" in errors[0]
        assert started == []

        # Matching env var set -> proceeds without error dialog
        monkeypatch.setenv(env_var, "env-secret-value")
        try:
            errors.clear()
            started.clear()
            gui.TranslatorApp.start_queue(_make_app(engine, ""))
            assert errors == []
            assert started == [engine]
        finally:
            monkeypatch.delenv(env_var, raising=False)


def test_build_translate_command_emits_glossary_prompt_test_num_and_batch_api(tmp_path):
    glossary_file = tmp_path / "glossario.txt"
    glossary_file.write_text("Arrakis -> Arrakis\n", encoding="utf-8")

    # OpenAI supports glossary, glossary-auto, prompt; ignores batch-api
    cmd_openai = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "OpenAI (API Key)",
        "pt-br",
        api_key="sk-1",
        glossary_path=str(glossary_file),
        glossary_auto=True,
        prompt_arg="prompt_template.json",
        batch_api=True,
    )
    assert "--glossary" in cmd_openai
    assert cmd_openai[cmd_openai.index("--glossary") + 1] == str(glossary_file)
    assert "--glossary-auto" in cmd_openai
    assert cmd_openai[cmd_openai.index("--glossary-auto") + 1] == "on"
    assert "--prompt" in cmd_openai
    assert cmd_openai[cmd_openai.index("--prompt") + 1].endswith("prompt_template.json")
    assert "--batch-api" not in cmd_openai

    # Claude supports prompt and batch-api (suppresses parallel-workers), ignores glossary
    cmd_claude = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "Claude (Anthropic API Key)",
        "pt-br",
        api_key="sk-ant",
        glossary_path=str(glossary_file),
        glossary_auto=True,
        prompt_arg="prompt_template.json",
        batch_api=True,
    )
    assert "--glossary" not in cmd_claude
    assert "--glossary-auto" not in cmd_claude
    assert "--prompt" in cmd_claude
    assert "--batch-api" in cmd_claude
    assert "--parallel-workers" not in cmd_claude

    # Google Tradutor ignores glossary, prompt, and batch-api
    cmd_google = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "Google Tradutor (Grátis / Sem API Key)",
        "pt-br",
        glossary_path=str(glossary_file),
        glossary_auto=True,
        prompt_arg="prompt_template.json",
        batch_api=True,
    )
    assert "--glossary" not in cmd_google
    assert "--glossary-auto" not in cmd_google
    assert "--prompt" not in cmd_google
    assert "--batch-api" not in cmd_google

    # Test mode emits --test and --test_num, disables batch optimization and --batch-api
    cmd_sample = gui.build_translate_command(
        "py.exe",
        "livro.epub",
        "Claude (Anthropic API Key)",
        "pt-br",
        api_key="sk-ant",
        test_mode=True,
        test_num=15,
        optimize_batches=True,
        batch_api=True,
    )
    assert "--test" in cmd_sample
    assert cmd_sample[cmd_sample.index("--test_num") + 1] == "15"
    assert "--batch-api" not in cmd_sample
    assert "--max-batch-units" not in cmd_sample
    assert "--parallel-workers" not in cmd_sample


def test_build_pdf_epub_translate_command_forwards_quality_and_batch_api(tmp_path):
    glossary_file = tmp_path / "gloss.txt"
    glossary_file.write_text("Dune -> Duna\n", encoding="utf-8")
    settings = gui.pej.PdfEpubSettings(mode=gui.pej.MODE_TRANSLATE)

    cmd_codex = gui.build_pdf_epub_translate_command(
        "py.exe",
        "manual.pdf",
        "Codex CLI (ChatGPT Plus)",
        "pt-br",
        settings,
        glossary_path=str(glossary_file),
        glossary_auto=True,
        prompt_arg="prompt_template.json",
        batch_api=True,
    )
    assert "--glossary" in cmd_codex
    assert "--glossary-auto" in cmd_codex
    assert "--prompt" in cmd_codex
    assert "--batch-api" not in cmd_codex

    cmd_claude = gui.build_pdf_epub_translate_command(
        "py.exe",
        "manual.pdf",
        "Claude (Anthropic API Key)",
        "pt-br",
        settings,
        api_key="sk-ant",
        prompt_arg="prompt_template.json",
        batch_api=True,
    )
    assert "--prompt" in cmd_claude
    assert "--batch-api" in cmd_claude
    assert "--glossary" not in cmd_claude


def test_save_and_load_prefs_quality_fields_and_test_num_clamping(tmp_path):
    prefs_file = tmp_path / ".gui_prefs.json"
    gui.save_prefs(
        {
            "glossary_path": "  /tmp/gloss.txt  ",
            "glossary_auto": True,
            "prompt_arg": "  prompt_template.json  ",
            "test_num": 999,
            "batch_api": True,
        },
        filepath=str(prefs_file),
    )
    loaded = gui.load_saved_prefs(filepath=str(prefs_file))
    assert loaded["glossary_path"] == "/tmp/gloss.txt"
    assert loaded["glossary_auto"] is True
    assert loaded["prompt_arg"] == "prompt_template.json"
    assert loaded["test_num"] == gui.SAMPLE_PARAGRAPHS_MAX
    assert loaded["batch_api"] is True

    gui.save_prefs({"test_num": 0, "prompt_arg": "(Padrão)"}, filepath=str(prefs_file))
    loaded2 = gui.load_saved_prefs(filepath=str(prefs_file))
    assert loaded2["test_num"] == gui.SAMPLE_PARAGRAPHS_MIN
    assert loaded2["prompt_arg"] == ""


def test_validate_glossary_and_prompt_helpers(tmp_path):
    good_gloss = tmp_path / "good.txt"
    good_gloss.write_text("Paul Atreides -> Paul Atreides # hero\n", encoding="utf-8")
    glossary, err = gui.validate_glossary_file(str(good_gloss))
    assert err is None
    assert len(glossary) == 1

    bad_gloss = tmp_path / "bad.txt"
    bad_gloss.write_text("linha sem seta\n", encoding="utf-8")
    glossary, err = gui.validate_glossary_file(str(bad_gloss))
    assert glossary is None
    assert err and "termo -> tradução" in err

    # Repository presets validate cleanly
    for preset in (
        "prompt_template.json",
        "prompt_md.prompt.md",
        "prompt_template_sample.txt",
    ):
        parsed, p_err = gui.validate_prompt_input(preset)
        assert p_err is None, f"{preset} failed: {p_err}"
        assert parsed and "{text}" in parsed["user"]

    # Missing {text} fails clearly in Portuguese
    bad_prompt = tmp_path / "bad_prompt.json"
    bad_prompt.write_text('{"user": "Translate to {language}"}', encoding="utf-8")
    parsed, p_err = gui.validate_prompt_input(str(bad_prompt))
    assert parsed is None
    assert p_err and "{text}" in p_err

    # Unknown placeholder fails clearly
    parsed_unk, err_unk = gui.validate_prompt_input(
        "Translate {text} for {unknown_var}"
    )
    assert parsed_unk is None
    assert err_unk is not None

    # Google Tradutor skips glossary/prompt validation since they are unsupported
    assert (
        gui.validate_quality_inputs(
            "Google Tradutor (Grátis / Sem API Key)",
            glossary_path=str(bad_gloss),
            prompt_value=str(bad_prompt),
        )
        == []
    )
    # OpenAI catches both
    errs = gui.validate_quality_inputs(
        "OpenAI (API Key)",
        glossary_path=str(bad_gloss),
        prompt_value=str(bad_prompt),
    )
    assert len(errs) == 2


def test_start_queue_blocks_before_subprocess_on_invalid_glossary_or_prompt(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    book = tmp_path / "livro.epub"
    book.write_text("epub", encoding="utf-8")
    bad_gloss = tmp_path / "bad.txt"
    bad_gloss.write_text("malformed line\n", encoding="utf-8")

    errors = []
    started = []
    monkeypatch.setattr(
        gui.messagebox, "showerror", lambda title, msg: errors.append((title, msg))
    )
    monkeypatch.setattr(
        gui.TranslatorApp,
        "_begin_queue_execution",
        lambda self: started.append(True),
    )

    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        sample_running=False,
        paused=False,
        book_queue=[
            {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}
        ],
        engine_var=SimpleNamespace(get=lambda: "OpenAI (API Key)"),
        key_var=SimpleNamespace(get=lambda: "sk-test"),
        glossary_path_var=SimpleNamespace(get=lambda: str(bad_gloss)),
        prompt_var=SimpleNamespace(get=lambda: "Translate without placeholder"),
    )
    gui.TranslatorApp.start_queue(app)
    assert started == []
    assert len(errors) == 1
    assert "{text}" in errors[0][1]
    assert "Glossário inválido" in errors[0][1]


def test_start_sample_preview_runs_isolated_and_preserves_queue_state(
    tmp_path, monkeypatch
):
    from queue import Queue
    from types import SimpleNamespace

    book = tmp_path / "livro.epub"
    book.write_text("epub", encoding="utf-8")
    sample_out = tmp_path / "livro_bilingual.epub"
    sample_out.write_text("sample translated", encoding="utf-8")
    gloss = tmp_path / "gloss.txt"
    gloss.write_text("Spice -> Especiaria\n", encoding="utf-8")

    captured_cmds = []
    cleanup_calls = []
    gdrive_calls = []

    monkeypatch.setattr(
        gui,
        "cleanup_translation_artifacts",
        lambda *a, **kw: cleanup_calls.append((a, kw)),
    )
    monkeypatch.setattr(
        gui,
        "upload_to_gdrive",
        lambda *a, **kw: gdrive_calls.append((a, kw)),
    )

    class ImmediateThread:
        def __init__(self, target=None, daemon=None):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(gui.threading, "Thread", ImmediateThread)

    log_q = Queue()
    queue_item = {"path": str(book), "status": gui.STATUS_PENDENTE, "percent": None}

    def fake_run_process(cmd, index_or_path, env=None, line_hook=None):
        captured_cmds.append((cmd, index_or_path))
        return True, str(sample_out)

    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        sample_running=False,
        stop_requested=False,
        pause_requested=False,
        last_stop_status=None,
        book_queue=[queue_item],
        queue_listbox=SimpleNamespace(curselection=lambda: (0,)),
        engine_var=SimpleNamespace(get=lambda: "OpenAI (API Key)"),
        lang_var=SimpleNamespace(get=lambda: "pt-br"),
        key_var=SimpleNamespace(get=lambda: "sk-test"),
        model_var=SimpleNamespace(get=lambda: "gpt-5-mini"),
        effort_var=SimpleNamespace(get=lambda: "medium"),
        deliver_dir=SimpleNamespace(get=lambda: ""),
        single_var=SimpleNamespace(get=lambda: True),
        resume_var=SimpleNamespace(get=lambda: True),
        continue_on_error_var=SimpleNamespace(get=lambda: True),
        cleanup_var=SimpleNamespace(get=lambda: True),
        gdrive_var=SimpleNamespace(get=lambda: True),
        gdrive_folder_id_var=SimpleNamespace(get=lambda: "folder-1"),
        glossary_path_var=SimpleNamespace(get=lambda: str(gloss)),
        glossary_auto_var=SimpleNamespace(get=lambda: True),
        prompt_var=SimpleNamespace(get=lambda: "prompt_template.json"),
        sample_count_var=SimpleNamespace(get=lambda: "12"),
        batch_api_var=SimpleNamespace(get=lambda: False),
        log_queue=log_q,
        log=lambda text: log_q.put(("log", text)),
        _run_process=fake_run_process,
    )

    gui.TranslatorApp.start_sample_preview(app)

    assert len(captured_cmds) == 1
    cmd, target_idx = captured_cmds[0]
    assert target_idx is None
    assert "--test" in cmd
    assert cmd[cmd.index("--test_num") + 1] == "12"
    assert "--resume" not in cmd
    assert "--max-batch-units" not in cmd
    assert "--parallel-workers" not in cmd
    assert "--batch-api" not in cmd
    assert "--glossary" in cmd
    assert "--glossary-auto" in cmd
    assert "--prompt" in cmd

    # Queue item remains untouched in pendente, no cleanup, no gdrive upload
    assert queue_item["status"] == gui.STATUS_PENDENTE
    assert queue_item["percent"] is None
    assert cleanup_calls == []
    assert gdrive_calls == []
    assert book.exists()

    events = []
    while not log_q.empty():
        events.append(log_q.get_nowait())
    done_events = [e for e in events if e[0] == "translation_sample_done"]
    assert len(done_events) == 1
    assert done_events[0][1] == str(sample_out)
    assert done_events[0][2] == 12
    assert done_events[0][3] == str(book)


def test_remove_selected_skips_prompt_for_plain_pending_items(monkeypatch):
    from types import SimpleNamespace

    prompts = []
    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda *a, **kw: prompts.append((a, kw)) or True,
    )
    saved = []
    monkeypatch.setattr(gui, "save_queue_state", lambda q: saved.append(list(q)))

    app = SimpleNamespace(
        queue_running=False,
        queue_checking=False,
        paused=False,
        book_queue=[
            {"path": "livro1.epub", "status": gui.STATUS_PENDENTE, "percent": None},
            {"path": "livro2.pdf", "status": gui.STATUS_PENDENTE, "percent": None},
        ],
        queue_listbox=SimpleNamespace(
            curselection=lambda: (0, 1),
            selection_clear=lambda *a: None,
        ),
        _refresh_queue_view=lambda: None,
        _update_run_button_label=lambda: None,
    )

    gui.TranslatorApp.remove_selected(app)

    assert prompts == []
    assert app.book_queue == []
    assert saved == [[]]


def test_remove_selected_prompts_for_paused_or_custom_pdf_items(monkeypatch):
    from types import SimpleNamespace

    saved = []
    monkeypatch.setattr(gui, "save_queue_state", lambda q: saved.append(list(q)))

    def _make_app(items, sel):
        return SimpleNamespace(
            queue_running=False,
            queue_checking=False,
            paused=any(i.get("status") == gui.STATUS_PAUSADO for i in items),
            book_queue=list(items),
            queue_listbox=SimpleNamespace(
                curselection=lambda: sel,
                selection_clear=lambda *a: None,
            ),
            _refresh_queue_view=lambda: None,
            _update_run_button_label=lambda: None,
        )

    # 1) Paused item: declines -> kept; confirms -> removed
    paused_items = [
        {"path": "pausado.epub", "status": gui.STATUS_PAUSADO, "percent": 35},
        {"path": "pendente.epub", "status": gui.STATUS_PENDENTE, "percent": None},
    ]
    prompts = []
    answer = {"value": False}
    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda title, msg, **kw: (prompts.append((title, msg, kw)), answer["value"])[1],
    )
    app_paused = _make_app(paused_items, (0,))
    gui.TranslatorApp.remove_selected(app_paused)
    assert len(prompts) == 1
    assert prompts[0][0] == "Confirmar"
    assert prompts[0][2].get("default") == gui.messagebox.NO
    assert "progresso pausado" in prompts[0][1]
    assert len(app_paused.book_queue) == 2
    assert saved == []

    answer["value"] = True
    gui.TranslatorApp.remove_selected(app_paused)
    assert len(prompts) == 2
    assert [i["path"] for i in app_paused.book_queue] == ["pendente.epub"]
    assert app_paused.paused is False
    assert len(saved) == 1

    # 2) Custom PDF settings item (pending): declines -> kept; confirms -> removed
    pdf_items = [
        {
            "path": "artigo.pdf",
            "status": gui.STATUS_PENDENTE,
            "percent": None,
            "pdf_epub": {
                "mode": gui.pej.MODE_CONVERT,
                "parser": gui.pej.PARSER_DOCLING,
                "pages": "1-5",
            },
        },
        {"path": "normal.epub", "status": gui.STATUS_PENDENTE, "percent": None},
    ]
    prompts.clear()
    saved.clear()
    answer["value"] = False
    app_pdf = _make_app(pdf_items, (0,))
    gui.TranslatorApp.remove_selected(app_pdf)
    assert len(prompts) == 1
    assert prompts[0][0] == "Confirmar"
    assert prompts[0][2].get("default") == gui.messagebox.NO
    assert "PDF" in prompts[0][1]
    assert len(app_pdf.book_queue) == 2
    assert saved == []

    answer["value"] = True
    gui.TranslatorApp.remove_selected(app_pdf)
    assert len(prompts) == 2
    assert [i["path"] for i in app_pdf.book_queue] == ["normal.epub"]
    assert len(saved) == 1


def test_on_close_prompts_during_queue_checking_and_gdrive_uploading(monkeypatch):
    from types import SimpleNamespace

    def _verify_flag(flag, expected_text):
        prompts = []
        saved_queue = []
        saved_completed = []
        destroyed = []
        answer = {"value": False}

        monkeypatch.setattr(
            gui.messagebox,
            "askyesno",
            lambda title, msg, **kw: (
                prompts.append((title, msg, kw)),
                answer["value"],
            )[1],
        )
        monkeypatch.setattr(
            gui, "save_queue_state", lambda q: saved_queue.append(list(q))
        )
        monkeypatch.setattr(
            gui, "save_completed_state", lambda c: saved_completed.append(list(c))
        )

        app = SimpleNamespace(
            queue_running=False,
            sample_running=False,
            queue_checking=(flag == "queue_checking"),
            gdrive_uploading=(flag == "gdrive_uploading"),
            book_queue=[{"path": "a.epub", "status": gui.STATUS_PENDENTE}],
            completed_books=[],
            destroy=lambda: destroyed.append(True),
        )

        # User declines -> stays open
        gui.TranslatorApp.on_close(app)
        assert len(prompts) == 1
        assert prompts[0][0] == "Fechar aplicativo"
        assert expected_text in prompts[0][1]
        assert prompts[0][2].get("default") == gui.messagebox.NO
        assert saved_queue == []
        assert saved_completed == []
        assert destroyed == []

        # User confirms -> saves state and destroys window
        answer["value"] = True
        gui.TranslatorApp.on_close(app)
        assert len(prompts) == 2
        assert len(saved_queue) == 1
        assert len(saved_completed) == 1
        assert destroyed == [True]

    _verify_flag("queue_checking", "PDF")
    _verify_flag("gdrive_uploading", "Google Drive")


def test_on_close_waits_for_running_proc_before_saving_and_destroying(monkeypatch):
    from types import SimpleNamespace

    events = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda title, msg, **kw: True)
    monkeypatch.setattr(
        gui, "save_queue_state", lambda q: events.append(("save_queue", len(q)))
    )
    monkeypatch.setattr(
        gui,
        "save_completed_state",
        lambda c: events.append(("save_completed", len(c))),
    )

    class FakeProc:
        def poll(self):
            return None

        def send_signal(self, sig):
            events.append(("signal", sig))

        def terminate(self):
            events.append(("terminate",))

        def wait(self, timeout=None):
            events.append(("wait", timeout))
            return 0

    app = SimpleNamespace(
        queue_running=True,
        sample_running=False,
        queue_checking=False,
        gdrive_uploading=False,
        pause_requested=False,
        running_proc=FakeProc(),
        book_queue=[{"path": "livro.epub", "status": gui.STATUS_TRADUZINDO}],
        completed_books=[],
        destroy=lambda: events.append(("destroy",)),
    )

    gui.TranslatorApp.on_close(app)

    assert app.pause_requested is True
    wait_idx = next(i for i, ev in enumerate(events) if ev[0] == "wait")
    save_idx = next(i for i, ev in enumerate(events) if ev[0] == "save_queue")
    destroy_idx = next(i for i, ev in enumerate(events) if ev[0] == "destroy")
    assert events[wait_idx] == ("wait", gui.CLOSE_WAIT_TIMEOUT_S)
    assert wait_idx < save_idx < destroy_idx


def test_on_close_handles_timeout_expired_without_hanging(monkeypatch):
    import subprocess
    from types import SimpleNamespace

    events = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda title, msg, **kw: True)
    monkeypatch.setattr(
        gui, "save_queue_state", lambda q: events.append(("save_queue", len(q)))
    )
    monkeypatch.setattr(
        gui,
        "save_completed_state",
        lambda c: events.append(("save_completed", len(c))),
    )

    class HungProc:
        def poll(self):
            return None

        def send_signal(self, sig):
            events.append(("signal", sig))

        def terminate(self):
            events.append(("terminate",))

        def wait(self, timeout=None):
            events.append(("wait", timeout))
            raise subprocess.TimeoutExpired(cmd="make_book.py", timeout=timeout)

    app = SimpleNamespace(
        queue_running=True,
        sample_running=False,
        queue_checking=False,
        gdrive_uploading=False,
        pause_requested=False,
        running_proc=HungProc(),
        book_queue=[{"path": "livro.epub", "status": gui.STATUS_TRADUZINDO}],
        completed_books=[],
        destroy=lambda: events.append(("destroy",)),
    )

    gui.TranslatorApp.on_close(app)

    assert ("wait", gui.CLOSE_WAIT_TIMEOUT_S) in events
    assert ("terminate",) in events
    assert events[-1] == ("destroy",)
