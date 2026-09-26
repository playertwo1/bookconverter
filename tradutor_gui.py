import os
import re
import sys
import shutil
import signal
import subprocess
import threading
import queue
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ERROR_LOG = os.path.join(BASE_DIR, "gui_error.log")

# Casa com a barra de progresso padrao do tqdm, com ou sem "desc:" na
# frente (ex.: "45%|###   | 90/200" ou "Extracting text:  45%|###|...").
PERCENT_RE = re.compile(r"(\d{1,3})%\|")


def find_python():
    # Prefere python.exe (console) do .venv local; pythonw.exe nao serve para subprocessos com saida
    for cand in (
        os.path.join(BASE_DIR, ".venv", "Scripts", "python.exe"),
        os.path.join(BASE_DIR, ".venv", "bin", "python"),
    ):
        if os.path.exists(cand):
            return cand
    exe = sys.executable
    if os.path.basename(exe).lower() == "pythonw.exe":
        console = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.exists(console):
            return console
    return exe


VENV_PYTHON = find_python()

CONFIG_FILE = os.path.join(BASE_DIR, ".gui_config.txt")

# Status possiveis de um item da fila
STATUS_PENDENTE = "pendente"
STATUS_TRADUZINDO = "traduzindo"
STATUS_PAUSADO = "pausado"
STATUS_CONCLUIDO = "concluido"
STATUS_ERRO = "erro"
STATUS_CANCELADO = "cancelado"

STATUS_ICON = {
    STATUS_PENDENTE: "\u23f3",
    STATUS_TRADUZINDO: "\u25b6",
    STATUS_PAUSADO: "\u23f8",
    STATUS_CONCLUIDO: "\u2714",
    STATUS_ERRO: "\u2716",
    STATUS_CANCELADO: "\u23f9",
}


def load_saved_key():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return f.read().strip()
        except Exception:
            pass
    return ""


def save_key(key):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            f.write(key.strip())
    except Exception:
        pass


def checkpoint_path_for(book_path):
    """Caminho do arquivo de checkpoint (.temp.bin) associado a um livro."""
    dirname = os.path.dirname(book_path)
    stem = os.path.splitext(os.path.basename(book_path))[0]
    return os.path.join(dirname, f".{stem}.temp.bin")


def parse_progress_percent(line):
    """Extrai a porcentagem de uma linha de barra de progresso do tqdm.

    Retorna um int 0-100, ou None se a linha nao contiver progresso.
    Funcao pura, sem dependencia do Tk, para poder ser testada isoladamente.
    """
    match = PERCENT_RE.search(line)
    if not match:
        return None
    try:
        value = int(match.group(1))
    except ValueError:
        return None
    return max(0, min(100, value))


def build_translate_command(
    python_exe,
    book_path,
    engine,
    lang,
    api_key=None,
    test_mode=False,
    single_mode=False,
    has_checkpoint=False,
    resume_wanted=True,
):
    """Monta a linha de comando do make_book.py para um unico livro.

    Funcao pura (sem Tk) para ser testada isoladamente: dado o motor
    escolhido na combobox, o idioma e as flags, retorna a lista de
    argumentos exatamente como seria passada ao subprocess.Popen.
    """
    cmd = [
        python_exe,
        os.path.join(BASE_DIR, "make_book.py"),
        "--book_name",
        book_path,
        "--language",
        lang or "pt-br",
    ]

    use_resume = has_checkpoint and resume_wanted

    if "Codex" in engine:
        cmd.extend(["--api_format", "codex"])
    elif "Gemini" in engine:
        cmd.extend(["--api_format", "gemini", "--key", api_key or ""])
    elif "Gr\u00e1tis" in engine:
        cmd.extend(["--api_format", "google"])
    elif "OpenAI" in engine:
        cmd.extend(["--api_format", "openai", "--key", api_key or ""])
    elif "Claude" in engine:
        cmd.extend(["--api_format", "anthropic", "--key", api_key or "", "-m", "claude-sonnet-5"])

    if use_resume:
        cmd.append("--resume")
    elif test_mode:
        cmd.append("--test")

    if single_mode:
        cmd.append("--single_translate")

    return cmd


class TranslatorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Bilingual Book Maker - Tradutor com IA (Fila de Livros)")
        self.geometry("820x700")
        self.minsize(700, 580)

        # Style
        self.style = ttk.Style(self)
        try:
            self.style.theme_use("vista")
        except Exception:
            pass

        self.log_queue = queue.Queue()
        self.running_proc = None
        self.stop_requested = False
        self.pause_requested = False
        self.queue_running = False
        self.paused = False
        # Cada item: {"path": str, "status": str, "percent": int|None}
        self.book_queue = []

        self.create_widgets()
        self.after(100, self._drain_log_queue)
        self.log(f"Python usado para traduzir: {VENV_PYTHON}\n")

    def create_widgets(self):
        main_frame = ttk.Frame(self, padding="15 15 15 15")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Queue Frame (fila de livros)
        queue_frame = ttk.LabelFrame(main_frame, text="Fila de Livros / Documentos", padding="10")
        queue_frame.pack(fill=tk.X, pady=(0, 10))

        list_row = ttk.Frame(queue_frame)
        list_row.pack(fill=tk.X)

        self.queue_listbox = tk.Listbox(list_row, height=6, font=("Consolas", 9), selectmode=tk.EXTENDED)
        queue_scroll = ttk.Scrollbar(list_row, orient=tk.VERTICAL, command=self.queue_listbox.yview)
        self.queue_listbox.configure(yscrollcommand=queue_scroll.set)
        queue_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.queue_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        queue_btns = ttk.Frame(queue_frame)
        queue_btns.pack(fill=tk.X, pady=(6, 0))

        ttk.Button(queue_btns, text="+ Adicionar Livros...", command=self.add_files).pack(side=tk.LEFT)
        ttk.Button(queue_btns, text="Remover Selecionado(s)", command=self.remove_selected).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(queue_btns, text="Limpar Fila", command=self.clear_queue).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(queue_btns, text="\u25b2 Subir", command=self.move_up).pack(side=tk.LEFT, padx=(20, 0))
        ttk.Button(queue_btns, text="\u25bc Descer", command=self.move_down).pack(side=tk.LEFT, padx=(6, 0))

        self.queue_summary_lbl = ttk.Label(queue_frame, text="Fila vazia.", foreground="gray")
        self.queue_summary_lbl.pack(anchor=tk.W, pady=(6, 0))

        # Options Frame
        opts_frame = ttk.LabelFrame(main_frame, text="Configura\u00e7\u00f5es de Tradu\u00e7\u00e3o (aplicadas a toda a fila)", padding="10")
        opts_frame.pack(fill=tk.X, pady=(0, 10))

        # Engine Selection
        row1 = ttk.Frame(opts_frame)
        row1.pack(fill=tk.X, pady=4)
        ttk.Label(row1, text="Ferramenta de IA:", width=18).pack(side=tk.LEFT)
        self.engine_var = tk.StringVar(value="Codex CLI (ChatGPT Plus)")
        engine_combo = ttk.Combobox(
            row1,
            textvariable=self.engine_var,
            values=[
                "Codex CLI (ChatGPT Plus)",
                "Antigravity CLI (Agent / bbm-plan)",
                "Google Gemini API",
                "Google Tradutor (Gr\u00e1tis / Sem API Key)",
                "OpenAI (API Key)",
                "Claude (Anthropic API Key)",
            ],
            state="readonly",
            width=38,
        )
        engine_combo.pack(side=tk.LEFT)
        engine_combo.bind("<<ComboboxSelected>>", self.on_engine_change)

        # API Key row
        self.key_frame = ttk.Frame(opts_frame)
        self.key_frame.pack(fill=tk.X, pady=4)
        ttk.Label(self.key_frame, text="Chave de API (Key):", width=18).pack(side=tk.LEFT)
        self.key_var = tk.StringVar(value=load_saved_key())
        self.key_entry = ttk.Entry(self.key_frame, textvariable=self.key_var, show="*", width=40)
        self.key_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Language row
        row3 = ttk.Frame(opts_frame)
        row3.pack(fill=tk.X, pady=4)
        ttk.Label(row3, text="Idioma de Destino:", width=18).pack(side=tk.LEFT)
        self.lang_var = tk.StringVar(value="pt-br")
        lang_entry = ttk.Entry(row3, textvariable=self.lang_var, width=15)
        lang_entry.pack(side=tk.LEFT)
        ttk.Label(row3, text="  (ex: pt-br, Portuguese, en, es, fr)", foreground="gray").pack(side=tk.LEFT)

        # Checkboxes
        row4 = ttk.Frame(opts_frame)
        row4.pack(fill=tk.X, pady=(6, 2))
        self.test_var = tk.BooleanVar(value=True)
        chk_test = ttk.Checkbutton(row4, text="Modo Teste (traduz apenas 10 par\u00e1grafos para validar)", variable=self.test_var)
        chk_test.pack(side=tk.LEFT, padx=(0, 20))

        self.single_var = tk.BooleanVar(value=False)
        chk_single = ttk.Checkbutton(row4, text="Apenas tradu\u00e7\u00e3o (n\u00e3o bil\u00edngue)", variable=self.single_var)
        chk_single.pack(side=tk.LEFT)

        row5 = ttk.Frame(opts_frame)
        row5.pack(fill=tk.X, pady=(4, 2))
        self.resume_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            row5,
            text="Continuar de onde parou (--resume) quando houver checkpoint salvo",
            variable=self.resume_var,
        ).pack(side=tk.LEFT)

        row6 = ttk.Frame(opts_frame)
        row6.pack(fill=tk.X, pady=(4, 2))
        self.continue_on_error_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            row6,
            text="Continuar a fila mesmo se um livro falhar",
            variable=self.continue_on_error_var,
        ).pack(side=tk.LEFT)

        # Buttons Frame
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(5, 10))

        self.btn_run = tk.Button(
            btn_frame,
            text="\u25b6 INICIAR FILA DE TRADU\u00c7\u00c3O",
            command=self.start_queue,
            bg="#2e7d32",
            fg="white",
            font=("Segoe UI", 10, "bold"),
            padx=15,
            pady=6,
            relief=tk.FLAT,
            cursor="hand2",
        )
        self.btn_run.pack(side=tk.LEFT)

        self.btn_pause = tk.Button(
            btn_frame,
            text="\u23f8 Pausar",
            command=self.pause_queue,
            bg="#f9a825",
            fg="black",
            font=("Segoe UI", 10),
            padx=10,
            pady=6,
            relief=tk.FLAT,
            state=tk.DISABLED,
            cursor="hand2",
        )
        self.btn_pause.pack(side=tk.LEFT, padx=10)

        self.btn_stop = tk.Button(
            btn_frame,
            text="\u23f9 Cancelar Fila",
            command=self.stop_translation,
            bg="#c62828",
            fg="white",
            font=("Segoe UI", 10),
            padx=10,
            pady=6,
            relief=tk.FLAT,
            state=tk.DISABLED,
            cursor="hand2",
        )
        self.btn_stop.pack(side=tk.LEFT)

        self.progress_lbl = ttk.Label(btn_frame, text="", font=("Segoe UI", 9, "bold"))
        self.progress_lbl.pack(side=tk.LEFT, padx=(15, 0))

        # Log Console Frame
        log_frame = ttk.LabelFrame(main_frame, text="Progresso / Terminal", padding="6")
        log_frame.pack(fill=tk.BOTH, expand=True)

        self.log_text = tk.Text(log_frame, wrap=tk.WORD, font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4")
        scrollbar = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.on_engine_change()

    def on_engine_change(self, event=None):
        engine = self.engine_var.get()
        if "Gr\u00e1tis" in engine or "Codex" in engine or "Antigravity" in engine:
            self.key_entry.configure(state=tk.DISABLED)
        else:
            self.key_entry.configure(state=tk.NORMAL)

    # ------------------------------------------------------------------
    # Gerenciamento da fila
    # ------------------------------------------------------------------
    def add_files(self):
        types = [
            ("Livros e Documentos (*.epub;*.pdf;*.txt;*.md;*.srt)", "*.epub;*.pdf;*.txt;*.md;*.srt"),
            ("ePub (*.epub)", "*.epub"),
            ("PDF (*.pdf)", "*.pdf"),
            ("Texto / Markdown (*.txt;*.md)", "*.txt;*.md"),
            ("Legendas (*.srt)", "*.srt"),
            ("Todos os Arquivos (*.*)", "*.*"),
        ]
        chosen = filedialog.askopenfilenames(
            title="Escolha um ou mais livros para traduzir em sequ\u00eancia",
            filetypes=types,
            initialdir=os.path.join(BASE_DIR, "test_books"),
        )
        if not chosen:
            return
        existing = {item["path"] for item in self.book_queue}
        for path in chosen:
            if path in existing:
                continue
            self.book_queue.append({"path": path, "status": STATUS_PENDENTE, "percent": None})
            existing.add(path)
        self._refresh_queue_view()

    def remove_selected(self):
        if self.queue_running:
            return
        selected = set(self.queue_listbox.curselection())
        if not selected:
            return
        self.book_queue = [item for i, item in enumerate(self.book_queue) if i not in selected]
        self._refresh_queue_view()

    def clear_queue(self):
        if self.queue_running:
            return
        self.book_queue = []
        self.paused = False
        self._refresh_queue_view()
        self._update_run_button_label()

    def move_up(self):
        if self.queue_running:
            return
        sel = self.queue_listbox.curselection()
        if len(sel) != 1 or sel[0] == 0:
            return
        i = sel[0]
        self.book_queue[i - 1], self.book_queue[i] = self.book_queue[i], self.book_queue[i - 1]
        self._refresh_queue_view()
        self.queue_listbox.selection_set(i - 1)

    def move_down(self):
        if self.queue_running:
            return
        sel = self.queue_listbox.curselection()
        if len(sel) != 1 or sel[0] >= len(self.book_queue) - 1:
            return
        i = sel[0]
        self.book_queue[i + 1], self.book_queue[i] = self.book_queue[i], self.book_queue[i + 1]
        self._refresh_queue_view()
        self.queue_listbox.selection_set(i + 1)

    def _refresh_queue_view(self):
        self.queue_listbox.delete(0, tk.END)
        for item in self.book_queue:
            icon = STATUS_ICON.get(item["status"], "?")
            name = os.path.basename(item["path"])
            percent = item.get("percent")
            if percent is not None and item["status"] in (STATUS_TRADUZINDO, STATUS_PAUSADO):
                self.queue_listbox.insert(tk.END, f"{icon}  {name} \u2014 {percent}%")
            else:
                self.queue_listbox.insert(tk.END, f"{icon}  {name}")
        total = len(self.book_queue)
        if total == 0:
            self.queue_summary_lbl.configure(text="Fila vazia.")
        else:
            self.queue_summary_lbl.configure(text=f"{total} livro(s) na fila.")

    def _update_run_button_label(self):
        if self.paused:
            self.btn_run.configure(text="\u23f5 CONTINUAR FILA")
        else:
            self.btn_run.configure(text="\u25b6 INICIAR FILA DE TRADU\u00c7\u00c3O")

    def log(self, text):
        # Thread-safe: widgets Tk so podem ser alterados na thread principal
        self.log_queue.put(("log", text))

    def _set_item_status(self, index, status, percent=None):
        self.log_queue.put(("status", index, status, percent))

    def _set_item_percent(self, index, percent):
        self.log_queue.put(("percent", index, percent))

    def _drain_log_queue(self):
        try:
            while True:
                item = self.log_queue.get_nowait()
                if item is None:
                    continue
                kind = item[0]
                if kind == "log":
                    self.log_text.insert(tk.END, item[1])
                    self.log_text.see(tk.END)
                elif kind == "status":
                    _, index, status, percent = item
                    if 0 <= index < len(self.book_queue):
                        self.book_queue[index]["status"] = status
                        if percent is not None:
                            self.book_queue[index]["percent"] = percent
                        self._refresh_queue_view()
                elif kind == "percent":
                    _, index, percent = item
                    if 0 <= index < len(self.book_queue):
                        self.book_queue[index]["percent"] = percent
                        self._refresh_queue_view()
                elif kind == "progress_label":
                    _, text = item
                    self.progress_lbl.configure(text=text)
                elif kind == "queue_done":
                    self._on_queue_finished(item[1])
        except queue.Empty:
            pass
        self.after(150, self._drain_log_queue)

    def _on_queue_finished(self, paused):
        self.queue_running = False
        self.paused = paused
        self.btn_run.configure(state=tk.NORMAL, bg="#2e7d32")
        self.btn_pause.configure(state=tk.DISABLED)
        self.btn_stop.configure(state=tk.DISABLED)
        self._update_run_button_label()
        if not paused:
            self.progress_lbl.configure(text="")

    # ------------------------------------------------------------------
    # Execucao da fila
    # ------------------------------------------------------------------
    def start_queue(self):
        if self.queue_running:
            return
        if not self.book_queue:
            messagebox.showerror("Aviso", "Adicione pelo menos um livro \u00e0 fila antes de continuar.")
            return
        for item in self.book_queue:
            if not os.path.exists(item["path"]):
                messagebox.showerror("Aviso", f"Arquivo n\u00e3o encontrado: {item['path']}")
                return

        engine = self.engine_var.get()
        if "Gemini" in engine or "OpenAI" in engine or "Claude" in engine:
            if not self.key_var.get().strip():
                messagebox.showerror("Aviso", "Por favor, insira a API Key exigida por esta ferramenta.")
                return

        resuming = self.paused
        start_index = 0
        if resuming:
            start_index = len(self.book_queue)
            for i, item in enumerate(self.book_queue):
                if item["status"] != STATUS_CONCLUIDO:
                    start_index = i
                    break
        else:
            for item in self.book_queue:
                item["status"] = STATUS_PENDENTE
                item["percent"] = None
            self.log_text.delete("1.0", tk.END)

        self._refresh_queue_view()

        self.stop_requested = False
        self.pause_requested = False
        self.paused = False
        self.queue_running = True
        self.btn_run.configure(state=tk.DISABLED, bg="#555555")
        self.btn_pause.configure(state=tk.NORMAL)
        self.btn_stop.configure(state=tk.NORMAL)

        thread = threading.Thread(target=self._run_queue, args=(start_index,), daemon=True)
        thread.start()

    def _run_queue(self, start_index=0):
        total = len(self.book_queue)
        engine = self.engine_var.get()
        lang = self.lang_var.get().strip() or "pt-br"
        api_key = self.key_var.get().strip()
        ended_in_pause = False

        for index, item in enumerate(self.book_queue):
            if index < start_index:
                continue

            if self.stop_requested:
                self._set_item_status(index, STATUS_CANCELADO)
                continue

            if self.pause_requested:
                # Pausa solicitada antes deste livro comecar: nao inicia mais nada.
                ended_in_pause = True
                break

            book_path = item["path"]
            self.log_queue.put(("progress_label", f"Livro {index + 1}/{total}: {os.path.basename(book_path)}"))
            self._set_item_status(index, STATUS_TRADUZINDO, percent=0)
            self.log(f"\n======================== Livro {index + 1}/{total}: {os.path.basename(book_path)} ========================\n")

            if "Antigravity" in engine:
                ok = self._run_antigravity_book(book_path, lang)
            else:
                ok = self._run_cli_book(book_path, engine, lang, api_key, index)

            if self.pause_requested:
                self._set_item_status(index, STATUS_PAUSADO)
                self.log("\n[PAUSADO] Progresso salvo. Use 'Continuar Fila' para retomar deste ponto.\n")
                ended_in_pause = True
                break
            elif self.stop_requested:
                self._set_item_status(index, STATUS_CANCELADO)
            elif ok:
                self._set_item_status(index, STATUS_CONCLUIDO, percent=100)
            else:
                self._set_item_status(index, STATUS_ERRO)
                if not self.continue_on_error_var.get():
                    self.log("\n[FILA INTERROMPIDA] Um livro falhou e 'Continuar mesmo se falhar' est\u00e1 desmarcado.\n")
                    break

        if not ended_in_pause:
            self.log("\n======================== Fila finalizada ========================\n")
        self.log_queue.put(("queue_done", ended_in_pause))

    def _run_antigravity_book(self, book_path, lang):
        prompt = f"Por favor, use a skill bbm-plan para traduzir o livro '{book_path}' para o idioma '{lang}'."
        self.log("Iniciando sessao do Antigravity CLI com a skill bbm-plan...\n")
        self.log("[INFO] Pausar nao esta disponivel para o motor Antigravity (sessao interativa do agente).\n")
        try:
            proc = subprocess.Popen(["agy", "--prompt-interactive", prompt], cwd=BASE_DIR)
            self.running_proc = proc
            proc.wait()
            self.running_proc = None
            return proc.returncode == 0
        except Exception as e:
            self.log(f"\n[ERRO] Falha ao abrir Antigravity CLI: {e}\n")
            self.running_proc = None
            return False

    def _run_cli_book(self, book_path, engine, lang, api_key, index):
        chk_file = checkpoint_path_for(book_path)
        has_checkpoint = os.path.exists(chk_file)

        if has_checkpoint and self.resume_var.get():
            self.log("[INFO] Checkpoint encontrado! Continuando tradu\u00e7\u00e3o de onde parou (--resume)...\n")
        elif has_checkpoint and not self.resume_var.get():
            try:
                shutil.copy2(chk_file, f"{chk_file}.bak")
                self.log(f"[SEGURAN\u00c7A] C\u00f3pia de seguran\u00e7a do checkpoint anterior salva em {os.path.basename(chk_file)}.bak\n")
            except Exception:
                pass

        cmd = build_translate_command(
            VENV_PYTHON,
            book_path,
            engine,
            lang,
            api_key=api_key,
            test_mode=self.test_var.get(),
            single_mode=self.single_var.get(),
            has_checkpoint=has_checkpoint,
            resume_wanted=self.resume_var.get(),
        )

        self.log(f"Iniciando comando:\n{' '.join(cmd)}\n\n")
        return self._run_process(cmd, index)

    def _run_process(self, cmd, index):
        env = os.environ.copy()
        # Evita UnicodeEncodeError (cp1252) no Windows quando a saida e redirecionada
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        # CREATE_NEW_PROCESS_GROUP e necessario para poder enviar
        # CTRL_BREAK_EVENT (pausa graciosa) sem afetar este processo pai.
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self.running_proc = subprocess.Popen(
                cmd,
                cwd=BASE_DIR,
                env=env,
                creationflags=flags,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                encoding="utf-8",
                errors="replace",
            )
            for line in self.running_proc.stdout:
                self.log(line)
                percent = parse_progress_percent(line)
                if percent is not None:
                    self._set_item_percent(index, percent)
            self.running_proc.wait()
            ret = self.running_proc.returncode
            if self.pause_requested:
                self.log("\n[PAUSA] Processo interrompido graciosamente para salvar o checkpoint.\n")
            elif ret == 0:
                self.log("\n[SUCESSO] Tradu\u00e7\u00e3o conclu\u00edda com \u00eaxito!\n")
            else:
                self.log(f"\n[FINALIZADO] Processo terminou com c\u00f3digo: {ret}\n")
            return ret == 0
        except Exception as e:
            self.log(f"\n[ERRO]: {e}\n")
            return False
        finally:
            self.running_proc = None

    def pause_queue(self):
        if not self.queue_running or self.pause_requested:
            return
        self.pause_requested = True
        self.btn_pause.configure(state=tk.DISABLED)
        self.log("\n[PAUSA SOLICITADA] Aguardando o livro atual salvar o progresso...\n")
        proc = self.running_proc
        if proc and proc.poll() is None:
            try:
                if hasattr(signal, "CTRL_BREAK_EVENT"):
                    proc.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    proc.terminate()
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass

    def stop_translation(self):
        self.stop_requested = True
        self.pause_requested = False
        if self.running_proc and self.running_proc.poll() is None:
            self.running_proc.terminate()
        self.log("\n[CANCELADO] Fila interrompida pelo usu\u00e1rio; livros restantes n\u00e3o ser\u00e3o traduzidos.\n")


def main():
    try:
        app = TranslatorApp()
        app.mainloop()
    except Exception:
        # pythonw nao mostra erros: grava em arquivo e avisa o usuario
        err = traceback.format_exc()
        try:
            with open(ERROR_LOG, "w", encoding="utf-8") as f:
                f.write(err)
        except Exception:
            pass
        try:
            messagebox.showerror("Erro ao abrir o tradutor", f"{err}\n\nDetalhes salvos em {ERROR_LOG}")
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
