import os
import sys
import shutil
import subprocess
import threading
import queue
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ERROR_LOG = os.path.join(BASE_DIR, "gui_error.log")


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

class TranslatorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Bilingual Book Maker - Tradutor com IA")
        self.geometry("750x620")
        self.minsize(650, 520)

        # Style
        self.style = ttk.Style(self)
        try:
            self.style.theme_use("vista")
        except Exception:
            pass

        self.log_queue = queue.Queue()
        self.running_proc = None
        self.create_widgets()
        self.after(100, self._drain_log_queue)
        self.log(f"Python usado para traduzir: {VENV_PYTHON}\n")

    def create_widgets(self):
        main_frame = ttk.Frame(self, padding="15 15 15 15")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # File Selection Frame
        file_frame = ttk.LabelFrame(main_frame, text="Arquivo do Livro / Documento", padding="10")
        file_frame.pack(fill=tk.X, pady=(0, 10))

        self.file_path_var = tk.StringVar()
        file_entry = ttk.Entry(file_frame, textvariable=self.file_path_var, font=("Segoe UI", 9))
        file_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

        btn_browse = ttk.Button(file_frame, text="Procurar...", command=self.browse_file)
        btn_browse.pack(side=tk.RIGHT)

        # Options Frame
        opts_frame = ttk.LabelFrame(main_frame, text="Configurações de Tradução", padding="10")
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
                "Google Tradutor (Grátis / Sem API Key)",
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
        chk_test = ttk.Checkbutton(row4, text="Modo Teste (traduz apenas 10 parágrafos para validar)", variable=self.test_var)
        chk_test.pack(side=tk.LEFT, padx=(0, 20))

        self.single_var = tk.BooleanVar(value=False)
        chk_single = ttk.Checkbutton(row4, text="Apenas tradução (não bilíngue)", variable=self.single_var)
        chk_single.pack(side=tk.LEFT)

        row5 = ttk.Frame(opts_frame)
        row5.pack(fill=tk.X, pady=(4, 2))
        self.resume_var = tk.BooleanVar(value=True)
        self.chk_resume = ttk.Checkbutton(
            row5,
            text="Continuar de onde parou (--resume) se houver progresso salvo",
            variable=self.resume_var,
        )
        self.chk_resume.pack(side=tk.LEFT)
        self.status_checkpoint_lbl = ttk.Label(row5, text="", font=("Segoe UI", 9, "bold"))
        self.status_checkpoint_lbl.pack(side=tk.LEFT, padx=(10, 0))

        # Buttons Frame
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(5, 10))

        self.btn_run = tk.Button(
            btn_frame,
            text="▶ INICIAR TRADUÇÃO",
            command=self.start_translation,
            bg="#2e7d32",
            fg="white",
            font=("Segoe UI", 10, "bold"),
            padx=15,
            pady=6,
            relief=tk.FLAT,
            cursor="hand2",
        )
        self.btn_run.pack(side=tk.LEFT)

        self.btn_stop = tk.Button(
            btn_frame,
            text="⏹ Cancelar",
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
        self.btn_stop.pack(side=tk.LEFT, padx=10)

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
        if "Grátis" in engine or "Codex" in engine or "Antigravity" in engine:
            self.key_entry.configure(state=tk.DISABLED)
        else:
            self.key_entry.configure(state=tk.NORMAL)

    def check_checkpoint(self, path):
        if not path or not os.path.exists(path):
            self.status_checkpoint_lbl.configure(text="")
            return False
        dirname = os.path.dirname(path)
        stem = os.path.splitext(os.path.basename(path))[0]
        chk_file = os.path.join(dirname, f".{stem}.temp.bin")
        if os.path.exists(chk_file):
            self.resume_var.set(True)
            self.test_var.set(False)
            self.status_checkpoint_lbl.configure(text="[Checkpoint detectado!]", foreground="#2e7d32")
            return True
        else:
            self.status_checkpoint_lbl.configure(text="")
            return False

    def browse_file(self):
        types = [
            ("Livros e Documentos (*.epub;*.pdf;*.txt;*.md;*.srt)", "*.epub;*.pdf;*.txt;*.md;*.srt"),
            ("ePub (*.epub)", "*.epub"),
            ("PDF (*.pdf)", "*.pdf"),
            ("Texto / Markdown (*.txt;*.md)", "*.txt;*.md"),
            ("Legendas (*.srt)", "*.srt"),
            ("Todos os Arquivos (*.*)", "*.*"),
        ]
        chosen = filedialog.askopenfilename(
            title="Escolha o arquivo para traduzir",
            filetypes=types,
            initialdir=os.path.join(BASE_DIR, "test_books"),
        )
        if chosen:
            self.file_path_var.set(chosen)
            self.check_checkpoint(chosen)

    def log(self, text):
        # Thread-safe: widgets Tk so podem ser alterados na thread principal
        self.log_queue.put(text)

    def _drain_log_queue(self):
        try:
            while True:
                item = self.log_queue.get_nowait()
                if item is None:
                    self.btn_run.configure(state=tk.NORMAL, bg="#2e7d32")
                    self.btn_stop.configure(state=tk.DISABLED)
                    continue
                self.log_text.insert(tk.END, item)
                self.log_text.see(tk.END)
        except queue.Empty:
            pass
        self.after(100, self._drain_log_queue)

    def start_translation(self):
        book_path = self.file_path_var.get().strip()
        if not book_path or not os.path.exists(book_path):
            messagebox.showerror("Aviso", "Por favor, selecione um arquivo válido antes de continuar.")
            return

        engine = self.engine_var.get()

        if "Antigravity" in engine:
            lang = self.lang_var.get().strip() or "pt-br"
            prompt = f"Por favor, use a skill bbm-plan para traduzir o livro '{book_path}' para o idioma '{lang}'."
            self.log("\n========================================================\n")
            self.log("Iniciando sessao do Antigravity CLI com a skill bbm-plan...\n")
            self.log(f"Livro: {book_path}\n")
            self.log(f"Idioma: {lang}\n")
            self.log("O agente Antigravity assumira o processo em modo plano.\n")
            self.log("========================================================\n")
            try:
                subprocess.Popen(["cmd.exe", "/c", "start", "agy", "chat", prompt], cwd=BASE_DIR)
            except Exception as e:
                messagebox.showerror("Erro", f"Falha ao abrir Antigravity CLI: {e}")
            return

        cmd = [VENV_PYTHON, "make_book.py", "--book_name", book_path, "--language", self.lang_var.get().strip() or "pt-br"]

        dirname = os.path.dirname(book_path)
        stem = os.path.splitext(os.path.basename(book_path))[0]
        chk_file = os.path.join(dirname, f".{stem}.temp.bin")

        has_checkpoint = os.path.exists(chk_file)
        if has_checkpoint and self.resume_var.get():
            cmd.append("--resume")
            self.log("[INFO] Checkpoint encontrado! Continuando traducao de onde parou (--resume)...\n")
        elif has_checkpoint and not self.resume_var.get():
            try:
                shutil.copy2(chk_file, f"{chk_file}.bak")
                self.log(f"[SEGURANCA] Copia de seguranca do checkpoint anterior salva em .{stem}.temp.bin.bak\n")
            except Exception:
                pass

        if "Codex" in engine:
            cmd.extend(["--api_format", "codex"])
        elif "Gemini" in engine:
            key = self.key_var.get().strip()
            if not key:
                messagebox.showerror("Aviso", "Por favor, insira sua API Key do Google Gemini.")
                return
            save_key(key)
            cmd.extend(["--api_format", "gemini", "--key", key])
        elif "Grátis" in engine:
            cmd.extend(["--api_format", "google"])
        elif "OpenAI" in engine:
            key = self.key_var.get().strip()
            if not key:
                messagebox.showerror("Aviso", "Por favor, insira sua OpenAI API Key.")
                return
            save_key(key)
            cmd.extend(["--api_format", "openai", "--key", key])
        elif "Claude" in engine:
            key = self.key_var.get().strip()
            if not key:
                messagebox.showerror("Aviso", "Por favor, insira sua Anthropic API Key.")
                return
            save_key(key)
            cmd.extend(["--api_format", "anthropic", "--key", key, "-m", "claude-sonnet-5"])

        if self.test_var.get() and not (has_checkpoint and self.resume_var.get()):
            cmd.append("--test")

        if self.single_var.get():
            cmd.append("--single_translate")

        self.btn_run.configure(state=tk.DISABLED, bg="#555555")
        self.btn_stop.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log(f"Iniciando comando:\n{' '.join(cmd)}\n\n")

        thread = threading.Thread(target=self._run_process, args=(cmd,), daemon=True)
        thread.start()

    def _run_process(self, cmd):
        env = os.environ.copy()
        # Evita UnicodeEncodeError (cp1252) no Windows quando a saida e redirecionada
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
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
            self.running_proc.wait()
            ret = self.running_proc.returncode
            if ret == 0:
                self.log("\n[SUCESSO] Tradução concluída com êxito!\n")
            else:
                self.log(f"\n[FINALIZADO] Processo terminou com código: {ret}\n")
        except Exception as e:
            self.log(f"\n[ERRO]: {e}\n")
        finally:
            self.running_proc = None
            self.log_queue.put(None)

    def stop_translation(self):
        if self.running_proc and self.running_proc.poll() is None:
            self.running_proc.terminate()
            self.log("\n[CANCELADO] Processo interrompido pelo usuário.\n")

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
