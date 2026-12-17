"""Tk dialog components extracted from tradutor_gui.py."""

import os
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from book_maker import gui_commands, gui_state, pdf_epub_job as pej


def _resolve_gui_hook(name, default):
    """Resolve a hook through tradutor_gui when loaded so monkeypatches apply."""
    facade = sys.modules.get("tradutor_gui")
    if facade is not None and hasattr(facade, name):
        return getattr(facade, name)
    return default


class PdfEpubDialog(tk.Toplevel):
    """Ficha 'Transformar em EPUB' de um PDF da fila. So le/grava parametros tipados."""

    def __init__(self, app, item):
        super().__init__(app)
        self.app = app
        self.item = item
        self._busy = False
        self.title("Transformar em EPUB")
        self.resizable(False, False)
        self.transient(app)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        current = (
            pej.PdfEpubSettings.from_dict(item.get("pdf_epub")) or pej.PdfEpubSettings()
        )
        self.mode_var = tk.StringVar(
            value=current.mode if current.mode != pej.MODE_SAMPLE else pej.MODE_CONVERT
        )
        self.parser_var = tk.StringVar(value=current.parser)
        self.pages_var = tk.StringVar(value=current.pages)
        self.ocr_var = tk.BooleanVar(value=current.ocr)
        self.ocr_lang_var = tk.StringVar(value=current.ocr_lang)
        self.src_lang_var = tk.StringVar(value=current.source_language)

        body = ttk.Frame(self, padding=12)
        body.pack(fill=tk.BOTH, expand=True)
        ttk.Label(
            body, text=os.path.basename(item["path"]), font=("Segoe UI", 9, "bold")
        ).pack(anchor=tk.W)
        ttk.Label(
            body,
            text="O texto e extraido localmente (Docling). OCR vem desligado.",
            foreground="gray",
        ).pack(anchor=tk.W, pady=(0, 6))

        for mode in (pej.MODE_CONVERT, pej.MODE_TRANSLATE):
            ttk.Radiobutton(
                body, text=pej.MODE_LABELS[mode], value=mode, variable=self.mode_var
            ).pack(anchor=tk.W)
        ttk.Label(
            body,
            text="Sem traduzir: EPUB no idioma original, sem chave e sem enviar nada a IA.",
            foreground="gray",
        ).pack(anchor=tk.W)

        prow = ttk.Frame(body)
        prow.pack(fill=tk.X, pady=(8, 2))
        ttk.Label(prow, text="Motor:", width=10).pack(side=tk.LEFT)
        ttk.Radiobutton(
            prow,
            text="Docling local (padrao)",
            value=pej.PARSER_DOCLING,
            variable=self.parser_var,
        ).pack(side=tk.LEFT)
        ttk.Radiobutton(
            prow,
            text="Datalab (envia o PDF; pago)",
            value=pej.PARSER_DATALAB,
            variable=self.parser_var,
        ).pack(side=tk.LEFT, padx=(8, 0))

        grow = ttk.Frame(body)
        grow.pack(fill=tk.X, pady=2)
        ttk.Label(grow, text="Paginas:", width=10).pack(side=tk.LEFT)
        ttk.Entry(grow, textvariable=self.pages_var, width=14).pack(side=tk.LEFT)
        ttk.Label(
            grow,
            text="  (vazio = livro todo; amostra: 1-2; numero real da pagina no arquivo)",
            foreground="gray",
        ).pack(side=tk.LEFT)

        orow = ttk.Frame(body)
        orow.pack(fill=tk.X, pady=2)
        self.ocr_check = ttk.Checkbutton(
            orow, text="Ativar OCR (paginas escaneadas)", variable=self.ocr_var
        )
        self.ocr_check.pack(side=tk.LEFT)
        ttk.Label(orow, text="  Idioma do OCR:").pack(side=tk.LEFT)
        self.ocr_lang_entry = ttk.Entry(orow, textvariable=self.ocr_lang_var, width=12)
        self.ocr_lang_entry.pack(side=tk.LEFT)

        lrow = ttk.Frame(body)
        lrow.pack(fill=tk.X, pady=2)
        ttk.Label(lrow, text="Idioma do livro:", width=14).pack(side=tk.LEFT)
        ttk.Entry(lrow, textvariable=self.src_lang_var, width=12).pack(side=tk.LEFT)
        ttk.Label(
            lrow,
            text="  (opcional, ex.: en; vai no metadado do EPUB)",
            foreground="gray",
        ).pack(side=tk.LEFT)

        self.status_lbl = ttk.Label(body, text="", foreground="gray")
        self.status_lbl.pack(anchor=tk.W, pady=(8, 0))

        brow = ttk.Frame(body)
        brow.pack(fill=tk.X, pady=(8, 0))
        self.btn_sample = ttk.Button(
            brow, text="Testar ate 2 paginas", command=self._sample
        )
        self.btn_sample.pack(side=tk.LEFT)
        self.btn_check = ttk.Button(
            brow, text="Verificar requisitos", command=self._check
        )
        self.btn_check.pack(side=tk.LEFT, padx=(6, 0))
        self.btn_save = ttk.Button(brow, text="Salvar na fila", command=self._save)
        self.btn_save.pack(side=tk.RIGHT)
        self.btn_clear = ttk.Button(brow, text="Remover ficha", command=self._clear)
        self.btn_clear.pack(side=tk.RIGHT, padx=(0, 6))
        self._action_buttons = [
            self.btn_sample,
            self.btn_check,
            self.btn_save,
            self.btn_clear,
        ]

        self.parser_var.trace_add("write", self._on_parser_change)
        self._on_parser_change()

    def _on_close(self):
        if getattr(self, "_busy", False) or getattr(self.app, "sample_running", False):
            return
        self.destroy()

    def destroy(self):
        if getattr(self.app, "_pdf_epub_dialog", None) is self:
            self.app._pdf_epub_dialog = None
        try:
            self.grab_release()
        except Exception:
            pass
        super().destroy()

    def _on_parser_change(self, *_args):
        if self.parser_var.get() == pej.PARSER_DATALAB:
            self.ocr_var.set(False)
            self.ocr_lang_var.set("")
            self.ocr_check.configure(state=tk.DISABLED)
            self.ocr_lang_entry.configure(state=tk.DISABLED)
        else:
            self.ocr_check.configure(state=tk.NORMAL)
            self.ocr_lang_entry.configure(state=tk.NORMAL)

    def set_busy(self, busy, status_text=""):
        self._busy = bool(busy)
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        state = tk.DISABLED if self._busy else tk.NORMAL
        for btn in getattr(self, "_action_buttons", ()):
            btn.configure(state=state)
        status_lbl = getattr(self, "status_lbl", None)
        if status_lbl is not None:
            status_lbl.configure(text=status_text if self._busy else "")

    def _settings(self, mode=None):
        return pej.PdfEpubSettings(
            mode=mode or self.mode_var.get(),
            parser=self.parser_var.get(),
            pages=self.pages_var.get().strip(),
            ocr=self.ocr_var.get(),
            ocr_lang=self.ocr_lang_var.get().strip(),
            source_language=self.src_lang_var.get().strip(),
        )

    def _save(self):
        settings = self._settings()
        problems = pej.validate_settings(
            settings,
            page_count=pej.pdf_page_count(self.item["path"]),
            environ=os.environ,
            datalab_confirmed=True,
        )
        if problems:
            messagebox.showerror(
                "Parametros invalidos", "\n".join(problems), parent=self
            )
            return
        self.item["pdf_epub"] = settings.to_dict()
        save_queue = _resolve_gui_hook("save_queue_state", gui_state.save_queue_state)
        save_queue(self.app.book_queue)
        self.app._refresh_queue_view()
        self.destroy()

    def _clear(self):
        self.item.pop("pdf_epub", None)
        save_queue = _resolve_gui_hook("save_queue_state", gui_state.save_queue_state)
        save_queue(self.app.book_queue)
        self.app._refresh_queue_view()
        self.destroy()

    def _check(self):
        if getattr(self, "_busy", False):
            return
        parser = self.parser_var.get()
        self.set_busy(True, "Verificando requisitos do PDF...")
        preflight = _resolve_gui_hook(
            "run_pdf_preflight", gui_commands.run_pdf_preflight
        )
        python_exe = _resolve_gui_hook("VENV_PYTHON", gui_commands.find_python())

        def work():
            report = preflight(python_exe, parser)
            log_queue = getattr(self.app, "log_queue", None)
            if log_queue is not None:
                log_queue.put(("pdf_preflight_done", self, report))
            else:
                try:
                    self.after(0, self._on_preflight_done, report)
                except Exception:
                    pass

        threading.Thread(target=work, daemon=True).start()

    def _on_preflight_done(self, report):
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        self.set_busy(False)
        notes = "\n".join(report.notes)
        body = report.text() + (f"\n\n{notes}" if notes else "")
        messagebox.showinfo("Requisitos do PDF", body, parent=self)

    def _sample(self):
        self.app.run_sample(self.item["path"], self._settings(pej.MODE_SAMPLE))
