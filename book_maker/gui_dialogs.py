"""Tk dialog components extracted from tradutor_gui.py."""

import json
import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from book_maker import gui_commands, gui_state, pdf_epub_job as pej
from book_maker.atomic import atomic_write_bytes
from book_maker.glossary import Glossary, GlossaryEntry
from book_maker.gui_state import MUTED_TEXT_COLOR


def _resolve_gui_hook(name, default):
    """Resolve a hook through tradutor_gui when loaded so monkeypatches apply."""
    facade = sys.modules.get("tradutor_gui")
    if facade is not None and hasattr(facade, name):
        return getattr(facade, name)
    return default


ERROR_TEXT_COLOR = "#b00020"
SUCCESS_TEXT_COLOR = "#1b6e2d"


def bind_dynamic_wrap(container, label, padding=16, min_wrap=120):
    """Dynamically keep a label's wraplength synced to its container width."""

    def _update_wrap(event):
        width = getattr(event, "width", 0)
        if not isinstance(width, (int, float)) or width <= 1:
            return
        target = max(int(min_wrap), int(width) - int(padding))
        try:
            current = int(float(label.cget("wraplength") or 0))
        except (tk.TclError, ValueError, TypeError):
            return
        if current != target:
            try:
                label.configure(wraplength=target)
            except tk.TclError:
                pass

    container.bind("<Configure>", _update_wrap, add="+")
    return _update_wrap


def create_scrolled_text(
    parent, *, height=3, wrap=tk.WORD, font=("Segoe UI", 9), **text_kwargs
):
    """Create an editable tk.Text paired with a vertical ttk.Scrollbar and Tab traversal."""
    frame = ttk.Frame(parent)
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)

    text_widget = tk.Text(frame, height=height, wrap=wrap, font=font, **text_kwargs)
    scrollbar = ttk.Scrollbar(
        frame, orient=tk.VERTICAL, command=text_widget.yview, takefocus=0
    )
    text_widget.configure(yscrollcommand=scrollbar.set)
    text_widget.grid(row=0, column=0, sticky="nsew")
    scrollbar.grid(row=0, column=1, sticky="ns")

    def _focus_next(event):
        target = event.widget.tk_focusNext()
        if target is not None:
            try:
                target.focus_set()
            except tk.TclError:
                pass
        return "break"

    def _focus_prev(event):
        target = event.widget.tk_focusPrev()
        if target is not None:
            try:
                target.focus_set()
            except tk.TclError:
                pass
        return "break"

    text_widget.bind("<Tab>", _focus_next)
    text_widget.bind("<Shift-Tab>", _focus_prev)
    text_widget.bind("<ISO_Left_Tab>", _focus_prev)
    return frame, text_widget, scrollbar


class ModalDialogMixin:
    """Shared modal ergonomics: Escape-to-close, initial focus, and safe grab_release."""

    def configure_modal(
        self, parent, *, close_handler=None, initial_focus=None, modal=True
    ):
        close_cb = close_handler or self.destroy
        self.transient(parent)
        if modal:
            self.grab_set()
        self.protocol("WM_DELETE_WINDOW", close_cb)

        def _on_escape(_event=None):
            close_cb()
            return "break"

        self.bind("<Escape>", _on_escape)
        target = initial_focus
        if target is not None:
            try:
                if str(target.cget("state")) == tk.DISABLED:
                    target = None
            except Exception:
                pass
        try:
            (target if target is not None else self).focus_set()
        except Exception:
            pass

    def destroy(self):
        try:
            self.grab_release()
        except Exception:
            pass
        super().destroy()


class PdfEpubDialog(ModalDialogMixin, tk.Toplevel):
    """Ficha 'Transformar em EPUB' de um PDF da fila. So le/grava parametros tipados."""

    def __init__(self, app, item):
        super().__init__(app)
        self.app = app
        self.item = item
        self._busy = False
        self._active_task = None
        self._preflight_cancel_event = None
        self._preflight_proc = None
        self._preflight_token = 0
        self.title("Transformar em EPUB")
        self.resizable(True, True)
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
        self._body = body
        ttk.Label(
            body, text=os.path.basename(item["path"]), font=("Segoe UI", 9, "bold")
        ).pack(anchor=tk.W)
        self._subtitle_lbl = ttk.Label(
            body,
            text="O texto e extraido localmente (Docling). OCR vem desligado.",
            foreground=MUTED_TEXT_COLOR,
            justify=tk.LEFT,
        )
        self._subtitle_lbl.pack(anchor=tk.W, fill=tk.X, pady=(0, 6))

        for mode in (pej.MODE_CONVERT, pej.MODE_TRANSLATE):
            ttk.Radiobutton(
                body, text=pej.MODE_LABELS[mode], value=mode, variable=self.mode_var
            ).pack(anchor=tk.W)
        self._mode_hint_lbl = ttk.Label(
            body,
            text="Sem traduzir: EPUB no idioma original, sem chave e sem enviar nada a IA.",
            foreground=MUTED_TEXT_COLOR,
            justify=tk.LEFT,
        )
        self._mode_hint_lbl.pack(anchor=tk.W, fill=tk.X)

        prow = ttk.Frame(body)
        prow.pack(fill=tk.X, pady=(8, 2))
        ttk.Label(prow, text="Motor:", width=14).pack(side=tk.LEFT)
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
        grow.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(grow, text="Paginas:", width=14).pack(side=tk.LEFT)
        self.pages_entry = ttk.Entry(grow, textvariable=self.pages_var, width=16)
        self.pages_entry.pack(side=tk.LEFT)
        self.pages_hint_lbl = ttk.Label(
            body,
            text="Vazio = livro todo; amostra: 1-2; numero real da pagina no arquivo.",
            foreground=MUTED_TEXT_COLOR,
            justify=tk.LEFT,
        )
        self.pages_hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(1, 4))

        orow = ttk.Frame(body)
        orow.pack(fill=tk.X, pady=(2, 4))
        self.ocr_check = ttk.Checkbutton(
            orow, text="Ativar OCR (paginas escaneadas)", variable=self.ocr_var
        )
        self.ocr_check.pack(side=tk.LEFT)
        self.ocr_lang_lbl = ttk.Label(orow, text="Idioma do OCR:")
        self.ocr_lang_lbl.pack(side=tk.LEFT, padx=(12, 4))
        self.ocr_lang_entry = ttk.Entry(orow, textvariable=self.ocr_lang_var, width=12)
        self.ocr_lang_entry.pack(side=tk.LEFT)

        lrow = ttk.Frame(body)
        lrow.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(lrow, text="Idioma do livro:", width=14).pack(side=tk.LEFT)
        self.src_lang_entry = ttk.Entry(lrow, textvariable=self.src_lang_var, width=12)
        self.src_lang_entry.pack(side=tk.LEFT)
        self.src_lang_hint_lbl = ttk.Label(
            body,
            text="Opcional, ex.: en; vai no metadado do EPUB.",
            foreground=MUTED_TEXT_COLOR,
            justify=tk.LEFT,
        )
        self.src_lang_hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(1, 4))

        self.status_row = ttk.Frame(body)
        self.status_row.pack(fill=tk.X, pady=(6, 0))
        self.status_lbl = ttk.Label(
            self.status_row, text="", foreground=MUTED_TEXT_COLOR, justify=tk.LEFT
        )
        self.status_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_cancel_task = ttk.Button(
            self.status_row,
            text="Cancelar operacao",
            command=self._cancel_active_task,
            state=tk.DISABLED,
        )
        self.btn_cancel_task.pack(side=tk.RIGHT, padx=(8, 0))

        brow = ttk.Frame(body)
        brow.pack(fill=tk.X, pady=(10, 0))
        btn_style = "PdfDialog.TButton"
        try:
            ttk.Style(self).configure(btn_style, padding=(4, 3))
        except Exception:
            btn_style = "TButton"
        self.btn_sample = ttk.Button(
            brow, text="Testar ate 2 paginas", command=self._sample, style=btn_style
        )
        self.btn_sample.pack(side=tk.LEFT)
        self.btn_check = ttk.Button(
            brow, text="Verificar requisitos", command=self._check, style=btn_style
        )
        self.btn_check.pack(side=tk.LEFT, padx=(4, 0))
        self.btn_save = ttk.Button(
            brow, text="Salvar na fila", command=self._save, style=btn_style
        )
        self.btn_save.pack(side=tk.RIGHT)
        self.btn_cancel = ttk.Button(
            brow, text="Cancelar", command=self._on_close, style=btn_style
        )
        self.btn_cancel.pack(side=tk.RIGHT, padx=(0, 4))
        self.btn_clear = ttk.Button(
            brow, text="Remover ficha", command=self._clear, style=btn_style
        )
        self.btn_clear.pack(side=tk.RIGHT, padx=(0, 4))
        self._action_buttons = [
            self.btn_sample,
            self.btn_check,
            self.btn_save,
            self.btn_clear,
        ]

        self._wrapped_labels = [
            self._subtitle_lbl,
            self._mode_hint_lbl,
            self.pages_hint_lbl,
            self.src_lang_hint_lbl,
        ]
        for lbl in self._wrapped_labels:
            lbl.configure(wraplength=520)
        body.bind("<Configure>", self._update_wraplengths, add="+")

        self.parser_var.trace_add("write", self._on_parser_change)
        self.ocr_var.trace_add("write", self._on_parser_change)
        self._on_parser_change()
        self._initial_settings = self._settings()
        if not self._has_saved_settings():
            self.btn_clear.configure(state=tk.DISABLED)
        self.configure_modal(
            app,
            close_handler=self._on_close,
            initial_focus=self.pages_entry,
            modal=False,
        )

        self.bind("<Return>", self._on_return)

        self.update_idletasks()
        req_w = min(max(self.winfo_reqwidth(), 540), 690)
        max_initial_h = max(540, self.winfo_screenheight() - 120)
        req_h = min(self.winfo_reqheight(), max_initial_h)
        self.minsize(min(req_w, 540), min(req_h, 460))
        self.geometry(f"{req_w}x{req_h}")
        self.btn_cancel_task.pack_forget()
        self.after_idle(self._focus_initial)

    def _update_wraplengths(self, event=None):
        width = getattr(event, "width", 0) or self._body.winfo_width()
        if width <= 1:
            return
        wrap = max(200, width - 24)
        for lbl in getattr(self, "_wrapped_labels", ()):
            try:
                if int(lbl.cget("wraplength") or 0) != wrap:
                    lbl.configure(wraplength=wrap)
            except Exception:
                pass

    def _focus_initial(self):
        try:
            if self.winfo_exists():
                self.pages_entry.focus_set()
        except Exception:
            pass

    def _on_return(self, _event=None):
        if getattr(self, "_busy", False) or getattr(self.app, "sample_running", False):
            return "break"
        self._save()
        return "break"

    def _has_active_task(self):
        return bool(
            getattr(self, "_busy", False) or getattr(self.app, "sample_running", False)
        )

    def _cancel_active_task(self):
        cancelled = False
        cancel_event = getattr(self, "_preflight_cancel_event", None)
        preflight_proc = getattr(self, "_preflight_proc", None)
        if (
            getattr(self, "_active_task", None) == "preflight"
            or cancel_event is not None
            or preflight_proc is not None
        ):
            self._preflight_token = getattr(self, "_preflight_token", 0) + 1
            if cancel_event is not None:
                cancel_event.set()
            gui_commands._terminate_process(preflight_proc)
            self._preflight_proc = None
            self._preflight_cancel_event = None
            self._active_task = None
            cancelled = True
            if hasattr(self.app, "log"):
                self.app.log("\n[INFO] Verificacao de requisitos cancelada.\n")
            self.set_busy(False)
        if getattr(self.app, "sample_running", False):
            if hasattr(self.app, "cancel_sample"):
                self.app.cancel_sample()
            else:
                app_cls = _resolve_gui_hook("TranslatorApp", None)
                if app_cls is not None:
                    app_cls.cancel_sample(self.app)
            cancelled = True
        elif not cancelled and getattr(self, "_busy", False):
            self.set_busy(False)
        return cancelled

    def _has_saved_settings(self):
        item = getattr(self, "item", None)
        if not isinstance(item, dict):
            return False
        return pej.PdfEpubSettings.from_dict(item.get("pdf_epub")) is not None

    def _has_unsaved_changes(self):
        initial = getattr(self, "_initial_settings", None)
        if initial is None:
            return False
        settings_fn = getattr(self, "_settings", None)
        if not callable(settings_fn):
            return False
        return settings_fn() != initial

    def _on_close(self):
        if PdfEpubDialog._has_active_task(self):
            if not messagebox.askyesno(
                "Operacao em andamento",
                "Ha uma operacao de PDF em andamento.\n\n"
                "Deseja cancelar a operacao e fechar esta janela?",
                parent=self,
            ):
                return
            PdfEpubDialog._cancel_active_task(self)
        else:
            has_unsaved_fn = getattr(self, "_has_unsaved_changes", None)
            has_unsaved = (
                bool(has_unsaved_fn())
                if callable(has_unsaved_fn)
                else PdfEpubDialog._has_unsaved_changes(self)
            )
            if has_unsaved:
                discard = messagebox.askyesno(
                    "Descartar alterações?",
                    "Existem alterações não salvas na ficha de PDF. Deseja descartá-las e fechar?",
                    default=messagebox.NO,
                    parent=self,
                )
                if not discard:
                    return
        self.destroy()

    def destroy(self):
        cancel_event = getattr(self, "_preflight_cancel_event", None)
        preflight_proc = getattr(self, "_preflight_proc", None)
        if cancel_event is not None:
            cancel_event.set()
        gui_commands._terminate_process(preflight_proc)
        self._preflight_proc = None
        self._preflight_cancel_event = None
        self._preflight_token = getattr(self, "_preflight_token", 0) + 1
        if getattr(self.app, "_pdf_epub_dialog", None) is self:
            self.app._pdf_epub_dialog = None
        super().destroy()

    def _on_parser_change(self, *_args):
        if self.parser_var.get() == pej.PARSER_DATALAB:
            if self.ocr_var.get():
                self.ocr_var.set(False)
            if self.ocr_lang_var.get():
                self.ocr_lang_var.set("")
            self.ocr_check.configure(state=tk.DISABLED)
            self.ocr_lang_entry.configure(state=tk.DISABLED)
            ocr_lang_lbl = getattr(self, "ocr_lang_lbl", None)
            if ocr_lang_lbl is not None:
                ocr_lang_lbl.configure(foreground=MUTED_TEXT_COLOR)
        else:
            self.ocr_check.configure(state=tk.NORMAL)
            ocr_enabled = bool(self.ocr_var.get())
            self.ocr_lang_entry.configure(
                state=tk.NORMAL if ocr_enabled else tk.DISABLED
            )
            ocr_lang_lbl = getattr(self, "ocr_lang_lbl", None)
            if ocr_lang_lbl is not None:
                ocr_lang_lbl.configure(
                    foreground="" if ocr_enabled else MUTED_TEXT_COLOR
                )

    def set_busy(self, busy, status_text=""):
        self._busy = bool(busy)
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        state = tk.DISABLED if self._busy else tk.NORMAL
        btn_clear = getattr(self, "btn_clear", None)
        for btn in getattr(self, "_action_buttons", ()):
            if (
                btn is btn_clear
                and not self._busy
                and not PdfEpubDialog._has_saved_settings(self)
            ):
                btn.configure(state=tk.DISABLED)
            else:
                btn.configure(state=state)
        status_lbl = getattr(self, "status_lbl", None)
        if status_lbl is not None:
            status_lbl.configure(text=status_text if self._busy else "")
        btn_cancel_task = getattr(self, "btn_cancel_task", None)
        if btn_cancel_task is not None:
            btn_cancel_task.configure(state=tk.NORMAL if self._busy else tk.DISABLED)
            if hasattr(btn_cancel_task, "pack") and hasattr(
                btn_cancel_task, "pack_forget"
            ):
                if self._busy:
                    if not btn_cancel_task.winfo_ismapped():
                        btn_cancel_task.pack(side=tk.RIGHT, padx=(8, 0))
                else:
                    btn_cancel_task.pack_forget()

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
        if not PdfEpubDialog._has_saved_settings(self):
            return
        confirm = messagebox.askyesno(
            "Remover ficha?",
            "Deseja remover as configurações salvas de PDF deste livro?",
            default=messagebox.NO,
            parent=self,
        )
        if not confirm:
            return
        self.item.pop("pdf_epub", None)
        save_queue = _resolve_gui_hook("save_queue_state", gui_state.save_queue_state)
        save_queue(self.app.book_queue)
        self.app._refresh_queue_view()
        self.destroy()

    def _check(self):
        if getattr(self, "_busy", False) or getattr(self.app, "sample_running", False):
            return
        parser = self.parser_var.get()
        token = getattr(self, "_preflight_token", 0) + 1
        self._preflight_token = token
        cancel_event = threading.Event()
        self._preflight_cancel_event = cancel_event
        self._preflight_proc = None
        self._active_task = "preflight"
        self.set_busy(True, "Verificando requisitos do PDF...")
        preflight = _resolve_gui_hook(
            "run_pdf_preflight", gui_commands.run_pdf_preflight
        )
        python_exe = _resolve_gui_hook("VENV_PYTHON", gui_commands.find_python())

        def set_proc(proc):
            if getattr(self, "_preflight_token", token) == token:
                self._preflight_proc = proc

        def work():
            report = gui_commands._invoke_pdf_preflight(
                preflight,
                python_exe,
                parser,
                cancel_event=cancel_event,
                on_process=set_proc,
            )
            if cancel_event.is_set() or report is None:
                return
            log_queue = getattr(self.app, "log_queue", None)
            if log_queue is not None:
                log_queue.put(("pdf_preflight_done", self, report, token))
            else:
                try:
                    self.after(0, self._on_preflight_done, report, token)
                except Exception:
                    pass

        threading.Thread(target=work, daemon=True).start()

    def _on_preflight_done(self, report, token=None):
        if token is not None and token != getattr(self, "_preflight_token", token):
            return
        cancel_event = getattr(self, "_preflight_cancel_event", None)
        if cancel_event is not None and cancel_event.is_set():
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        self._active_task = None
        self._preflight_cancel_event = None
        self._preflight_proc = None
        self.set_busy(False)
        notes = "\n".join(report.notes)
        body = report.text() + (f"\n\n{notes}" if notes else "")
        messagebox.showinfo("Requisitos do PDF", body, parent=self)

    def _sample(self):
        self.app.run_sample(self.item["path"], self._settings(pej.MODE_SAMPLE))


class PromptEditorDialog(ModalDialogMixin, tk.Toplevel):
    """Dialogo rapido para editar secoes system, style e user de um prompt personalizado."""

    DEFAULT_USER_TEMPLATE = (
        "Translate the following paragraphs into {language}.\n\n{text}"
    )

    def __init__(self, app, initial_prompt=""):
        super().__init__(app)
        self.app = app
        self.result_prompt = None
        self.title("Editar Prompt Personalizado")
        self.geometry("560x440")
        self.minsize(460, 360)

        validate_prompt = _resolve_gui_hook(
            "validate_prompt_input", gui_state.validate_prompt_input
        )
        parsed = {}
        initial_error = ""
        if initial_prompt:
            cfg, err = validate_prompt(initial_prompt)
            if isinstance(cfg, dict):
                parsed = cfg
            if err:
                initial_error = str(err)

        body = ttk.Frame(self, padding=12)
        body.pack(fill=tk.BOTH, expand=True)

        self.hint_lbl = ttk.Label(
            body,
            text="Edite as instruções do prompt. O campo Usuário precisa conter {text}.",
            foreground=MUTED_TEXT_COLOR,
            wraplength=520,
            justify=tk.LEFT,
        )
        self.hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(0, 8))
        bind_dynamic_wrap(body, self.hint_lbl, padding=24, min_wrap=200)

        ttk.Label(body, text="System (papel do tradutor — opcional):").pack(anchor=tk.W)
        system_frame, self.system_text, self.system_scrollbar = create_scrolled_text(
            body, height=3, wrap=tk.WORD, font=("Segoe UI", 9)
        )
        system_frame.pack(fill=tk.X, pady=(2, 8))
        if parsed.get("system"):
            self.system_text.insert("1.0", str(parsed["system"]))

        ttk.Label(body, text="Style (tom/estilo — opcional):").pack(anchor=tk.W)
        style_frame, self.style_text, self.style_scrollbar = create_scrolled_text(
            body, height=3, wrap=tk.WORD, font=("Segoe UI", 9)
        )
        style_frame.pack(fill=tk.X, pady=(2, 8))
        if parsed.get("style"):
            self.style_text.insert("1.0", str(parsed["style"]))

        ttk.Label(
            body, text="User (obrigatório — use {text} e opcionalmente {language}):"
        ).pack(anchor=tk.W)
        user_frame, self.user_text, self.user_scrollbar = create_scrolled_text(
            body, height=5, wrap=tk.WORD, font=("Consolas", 9)
        )
        user_frame.pack(fill=tk.BOTH, expand=True, pady=(2, 8))
        self.user_text.insert(
            "1.0", str(parsed.get("user") or self.DEFAULT_USER_TEMPLATE)
        )

        self._initial_values = self._current_values()

        self.error_lbl = ttk.Label(
            body,
            text=initial_error,
            foreground=ERROR_TEXT_COLOR,
            wraplength=520,
            justify=tk.LEFT,
        )
        self.error_lbl.pack(anchor=tk.W, fill=tk.X, pady=(0, 6))
        bind_dynamic_wrap(body, self.error_lbl, padding=24, min_wrap=200)

        btn_row = ttk.Frame(body)
        btn_row.pack(fill=tk.X)
        ttk.Button(
            btn_row, text="Salvar como JSON...", command=self._save_to_file
        ).pack(side=tk.LEFT)
        self.btn_cancel = ttk.Button(
            btn_row, text="Cancelar", command=self._request_close
        )
        self.btn_cancel.pack(side=tk.RIGHT)
        ttk.Button(btn_row, text="Aplicar", command=self._apply).pack(
            side=tk.RIGHT, padx=(0, 6)
        )

        self.configure_modal(
            app, close_handler=self._request_close, initial_focus=self.system_text
        )

    def _current_values(self):
        return (
            self.system_text.get("1.0", "end-1c"),
            self.style_text.get("1.0", "end-1c"),
            self.user_text.get("1.0", "end-1c"),
        )

    def _has_unsaved_changes(self):
        return self._current_values() != self._initial_values

    def _request_close(self):
        if self._has_unsaved_changes():
            discard = messagebox.askyesno(
                "Descartar alterações?",
                "Existem alterações não salvas no prompt. Deseja descartá-las e fechar?",
                default=messagebox.NO,
                parent=self,
            )
            if not discard:
                return
        self.destroy()

    def _build_payload(self):
        payload = {}
        sys_val = self.system_text.get("1.0", "end-1c").strip()
        style_val = self.style_text.get("1.0", "end-1c").strip()
        user_val = self.user_text.get("1.0", "end-1c").strip()
        if sys_val:
            payload["system"] = sys_val
        if style_val:
            payload["style"] = style_val
        payload["user"] = user_val
        serialized = json.dumps(payload, ensure_ascii=False)
        validate_prompt = _resolve_gui_hook(
            "validate_prompt_input", gui_state.validate_prompt_input
        )
        _, err = validate_prompt(serialized)
        if err:
            self.error_lbl.configure(text=err)
            return None, None
        self.error_lbl.configure(text="")
        return payload, serialized

    def _apply(self):
        _, serialized = self._build_payload()
        if not serialized:
            return
        self.result_prompt = serialized
        self.destroy()

    def _save_to_file(self):
        payload, _ = self._build_payload()
        if payload is None:
            return
        base_dir = _resolve_gui_hook("BASE_DIR", gui_state.BASE_DIR)
        target = filedialog.asksaveasfilename(
            parent=self,
            title="Salvar arquivo de prompt JSON",
            defaultextension=".json",
            filetypes=[("Prompt JSON (*.json)", "*.json"), ("Todos (*.*)", "*.*")],
            initialdir=getattr(self.app, "last_dir", base_dir),
        )
        if not target:
            return
        try:
            with open(target, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
                f.write("\n")
        except OSError as err:
            self.error_lbl.configure(text=f"Erro ao salvar arquivo: {err}")
            return
        self.result_prompt = target
        self.destroy()


def validate_glossary_row(term, translation, note=""):
    """Valida um par (termo, traducao, nota) para o formato de glossario.

    Retorna (GlossaryEntry|None, mensagem_erro_pt_br|None).
    """
    clean_term = str(term or "").strip()
    clean_translation = str(translation or "").strip()
    clean_note = str(note or "").strip()

    if not clean_term and not clean_translation:
        return None, "Informe o Termo e a Tradução."
    if not clean_term:
        return None, "O campo Termo é obrigatório."
    if not clean_translation:
        return None, "O campo Tradução é obrigatório."
    if any(ch in clean_term for ch in ("\r", "\n")):
        return None, "O Termo não pode conter quebras de linha."
    if any(ch in clean_translation for ch in ("\r", "\n")):
        return None, "A Tradução não pode conter quebras de linha."
    if any(ch in clean_note for ch in ("\r", "\n")):
        return None, "A Nota não pode conter quebras de linha."
    if "#" in clean_term or "->" in clean_term or "\u2192" in clean_term:
        return (
            None,
            "O Termo não pode conter '#', '->' ou '\u2192'.",
        )
    if "#" in clean_translation:
        return None, "A Tradução não pode conter '#' (use o campo Nota)."
    return GlossaryEntry(clean_term, clean_translation, clean_note), None


def find_duplicate_glossary_terms(entries):
    """Retorna lista de termos duplicados (comparacao sem diferenciar maiusculas)."""
    seen = set()
    duplicates = []
    reported = set()
    for entry in entries:
        term = (
            entry.term
            if isinstance(entry, GlossaryEntry)
            else str(entry[0] if isinstance(entry, (tuple, list)) else "")
        ).strip()
        if not term:
            continue
        folded = term.lower()
        if folded in seen:
            if folded not in reported:
                duplicates.append(term)
                reported.add(folded)
        else:
            seen.add(folded)
    return duplicates


def validate_glossary_entries(entries):
    """Valida todas as linhas e detecta termos duplicados antes de salvar.

    Retorna (list[GlossaryEntry]|None, mensagem_erro_pt_br|None).
    """
    validated = []
    for idx, entry in enumerate(entries, start=1):
        if isinstance(entry, GlossaryEntry):
            term, translation, note = entry.term, entry.translation, entry.note
        elif isinstance(entry, (tuple, list)):
            term = entry[0] if len(entry) > 0 else ""
            translation = entry[1] if len(entry) > 1 else ""
            note = entry[2] if len(entry) > 2 else ""
        else:
            return None, f"Linha {idx}: formato de entrada inválido."
        row, err = validate_glossary_row(term, translation, note)
        if err:
            return None, f"Linha {idx}: {err}"
        validated.append(row)

    duplicates = find_duplicate_glossary_terms(validated)
    if duplicates:
        joined = ", ".join(duplicates)
        label = "Termo duplicado" if len(duplicates) == 1 else "Termos duplicados"
        return (
            None,
            f"{label}: {joined}. Remova ou edite as duplicatas antes de salvar.",
        )
    return validated, None


def serialize_glossary_entries(entries):
    """Serializa entradas via GlossaryEntry.to_line() para texto UTF-8."""
    return "".join(f"{entry.to_line()}\n" for entry in entries)


class GlossaryEditorDialog(ModalDialogMixin, tk.Toplevel):
    """Editor modal em tabela (Termo, Traducao, Nota) para glossarios .txt."""

    def __init__(self, app, initial_path=""):
        super().__init__(app)
        self.app = app
        self.current_path = ""
        self.result_path = None
        self.entries = []
        self._editing_index = None

        self.title("Editar Glossário")
        self.geometry("680x500")
        self.minsize(540, 400)
        self.resizable(True, True)

        initial_error = ""
        raw_path = str(initial_path or "").strip()
        if raw_path:
            if os.path.isfile(raw_path):
                try:
                    loaded = Glossary.from_file(raw_path)
                    self.entries = list(loaded.entries)
                    self.current_path = raw_path
                except (ValueError, OSError, UnicodeDecodeError) as err:
                    initial_error = (
                        f"Não foi possível carregar o glossário atual: {err}"
                    )
            else:
                initial_error = (
                    f"Arquivo não encontrado ({os.path.basename(raw_path)}). "
                    "Você pode criar um novo glossário e salvar."
                )

        self._initial_entries = list(self.entries)
        self._initial_path = self.current_path

        body = ttk.Frame(self, padding=12)
        body.pack(fill=tk.BOTH, expand=True)

        header = ttk.Frame(body)
        header.pack(fill=tk.X, pady=(0, 6))
        self.file_lbl = ttk.Label(
            header,
            text=self._file_header_text(),
            font=("Segoe UI", 9, "bold"),
        )
        self.file_lbl.pack(anchor=tk.W)
        self.hint_lbl = ttk.Label(
            header,
            text=(
                "Adicione, edite ou remova termos do glossário. "
                "Cada entrada será salva no formato 'termo → tradução # nota' (UTF-8)."
            ),
            foreground=MUTED_TEXT_COLOR,
            wraplength=640,
            justify=tk.LEFT,
        )
        self.hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        bind_dynamic_wrap(body, self.hint_lbl, padding=24, min_wrap=220)

        # Barra de busca + contador
        search_row = ttk.Frame(body)
        search_row.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(search_row, text="Buscar:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar(value="")
        self.search_entry = ttk.Entry(search_row, textvariable=self.search_var)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 6))
        self.btn_clear_search = ttk.Button(
            search_row,
            text="Limpar",
            command=self._clear_search,
        )
        self.btn_clear_search.pack(side=tk.LEFT)
        self.count_lbl = ttk.Label(
            search_row,
            text="",
            foreground=MUTED_TEXT_COLOR,
        )
        self.count_lbl.pack(side=tk.RIGHT, padx=(8, 0))

        # Rodape de acoes (empacotado antes da tabela para nunca sumir em telas menores)
        btn_row = ttk.Frame(body)
        btn_row.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))
        self.btn_save_as = ttk.Button(
            btn_row, text="Salvar como...", command=self._save_as
        )
        self.btn_save_as.pack(side=tk.LEFT)
        self.btn_cancel = ttk.Button(
            btn_row, text="Cancelar", command=self._request_close
        )
        self.btn_cancel.pack(side=tk.RIGHT)
        self.btn_save = ttk.Button(btn_row, text="Salvar", command=self._save)
        self.btn_save.pack(side=tk.RIGHT, padx=(0, 6))

        self.error_lbl = ttk.Label(
            body,
            text=initial_error,
            foreground=ERROR_TEXT_COLOR,
            wraplength=640,
            justify=tk.LEFT,
        )
        self.error_lbl.pack(side=tk.BOTTOM, anchor=tk.W, fill=tk.X, pady=(4, 0))
        bind_dynamic_wrap(body, self.error_lbl, padding=24, min_wrap=220)

        # Formulario de edicao de linha
        form_frame = ttk.LabelFrame(body, text="Entrada do Glossário", padding=8)
        form_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))
        form_frame.columnconfigure(0, weight=2)
        form_frame.columnconfigure(1, weight=2)
        form_frame.columnconfigure(2, weight=2)

        ttk.Label(form_frame, text="Termo (original):").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(form_frame, text="Tradução:").grid(
            row=0, column=1, sticky="w", padx=(6, 0)
        )
        ttk.Label(form_frame, text="Nota (opcional):").grid(
            row=0, column=2, sticky="w", padx=(6, 0)
        )

        self.term_var = tk.StringVar(value="")
        self.translation_var = tk.StringVar(value="")
        self.note_var = tk.StringVar(value="")

        self.term_entry = ttk.Entry(form_frame, textvariable=self.term_var)
        self.term_entry.grid(row=1, column=0, sticky="ew", pady=(2, 6))
        self.translation_entry = ttk.Entry(
            form_frame, textvariable=self.translation_var
        )
        self.translation_entry.grid(
            row=1, column=1, sticky="ew", padx=(6, 0), pady=(2, 6)
        )
        self.note_entry = ttk.Entry(form_frame, textvariable=self.note_var)
        self.note_entry.grid(row=1, column=2, sticky="ew", padx=(6, 0), pady=(2, 6))

        for entry_widget in (self.term_entry, self.translation_entry, self.note_entry):
            entry_widget.bind("<Return>", self._on_form_return)

        row_actions = ttk.Frame(form_frame)
        row_actions.grid(row=2, column=0, columnspan=3, sticky="ew")
        self.btn_add = ttk.Button(
            row_actions, text="Adicionar", command=self._add_entry
        )
        self.btn_add.pack(side=tk.LEFT)
        self.btn_edit = ttk.Button(
            row_actions, text="Editar", command=self._edit_or_update_entry
        )
        self.btn_edit.pack(side=tk.LEFT, padx=(6, 0))
        self.btn_remove = ttk.Button(
            row_actions, text="Remover", command=self._remove_selected_entry
        )
        self.btn_remove.pack(side=tk.LEFT, padx=(6, 0))
        self.btn_cancel_edit = ttk.Button(
            row_actions, text="Cancelar edição", command=self._cancel_edit
        )
        self.btn_cancel_edit.pack(side=tk.LEFT, padx=(6, 0))

        # Tabela de 3 colunas
        table_container = ttk.Frame(body)
        table_container.pack(fill=tk.BOTH, expand=True)
        table_container.rowconfigure(0, weight=1)
        table_container.columnconfigure(0, weight=1)

        self.tree = ttk.Treeview(
            table_container,
            columns=("term", "translation", "note"),
            show="headings",
            selectmode="browse",
        )
        self.tree.heading("term", text="Termo")
        self.tree.heading("translation", text="Tradução")
        self.tree.heading("note", text="Nota")
        self.tree.column("term", width=180, minwidth=100, stretch=True)
        self.tree.column("translation", width=200, minwidth=100, stretch=True)
        self.tree.column("note", width=220, minwidth=100, stretch=True)

        v_scroll = ttk.Scrollbar(
            table_container, orient=tk.VERTICAL, command=self.tree.yview
        )
        h_scroll = ttk.Scrollbar(
            table_container, orient=tk.HORIZONTAL, command=self.tree.xview
        )
        self.tree.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        v_scroll.grid(row=0, column=1, sticky="ns")
        h_scroll.grid(row=1, column=0, sticky="ew")

        self._empty_state_lbl = ttk.Label(
            table_container,
            text="",
            foreground=MUTED_TEXT_COLOR,
            justify=tk.LEFT,
            anchor=tk.W,
        )
        bind_dynamic_wrap(
            table_container, self._empty_state_lbl, padding=16, min_wrap=220
        )

        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Double-1>", self._on_tree_double_click)
        self.tree.bind("<Delete>", self._on_tree_delete)

        self.search_var.trace_add("write", lambda *_a: self._refresh_table())

        self._refresh_table()
        self._sync_action_buttons()
        self.configure_modal(
            app, close_handler=self._request_close, initial_focus=self.term_entry
        )
        self.bind("<Escape>", self._on_escape)

    def _file_header_text(self):
        if self.current_path:
            return f"Arquivo: {os.path.basename(self.current_path)}"
        return "Novo glossário (ainda não salvo)"

    def _has_pending_form_changes(self):
        term = self.term_var.get().strip()
        translation = self.translation_var.get().strip()
        note = self.note_var.get().strip()
        if self._editing_index is not None and 0 <= self._editing_index < len(
            self.entries
        ):
            entry = self.entries[self._editing_index]
            return (term, translation, note) != (
                entry.term.strip(),
                entry.translation.strip(),
                entry.note.strip(),
            )
        return bool(term or translation or note)

    def _has_unsaved_changes(self):
        return (
            self.entries != self._initial_entries
            or self.current_path != self._initial_path
            or self._has_pending_form_changes()
        )

    def _on_escape(self, _event=None):
        if self._editing_index is not None:
            if self._has_pending_form_changes():
                discard = messagebox.askyesno(
                    "Descartar edição?",
                    "Existem alterações não aplicadas na entrada atual. "
                    "Deseja cancelar a edição desta linha?",
                    default=messagebox.NO,
                    parent=self,
                )
                if not discard:
                    return "break"
            self._cancel_edit()
            return "break"
        self._request_close()
        return "break"

    def _clear_search(self):
        self.search_var.set("")
        try:
            self.search_entry.focus_set()
        except tk.TclError:
            pass

    def _request_close(self):
        if self._has_unsaved_changes():
            discard = messagebox.askyesno(
                "Descartar alterações?",
                "Existem alterações não salvas no glossário. Deseja descartá-las e fechar?",
                default=messagebox.NO,
                parent=self,
            )
            if not discard:
                return
        self.destroy()

    def _selected_entry_index(self):
        selection = self.tree.selection()
        if not selection:
            return None
        try:
            idx = int(selection[0])
        except (ValueError, TypeError):
            return None
        if 0 <= idx < len(self.entries):
            return idx
        return None

    def _refresh_table(self, select_index=None):
        query = self.search_var.get().strip().lower()
        self.btn_clear_search.configure(state=tk.NORMAL if query else tk.DISABLED)
        for iid in self.tree.get_children():
            self.tree.delete(iid)

        shown = 0
        for idx, entry in enumerate(self.entries):
            if query:
                haystack = f"{entry.term}\n{entry.translation}\n{entry.note}".lower()
                if query not in haystack:
                    continue
            self.tree.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(entry.term, entry.translation, entry.note),
            )
            shown += 1

        total = len(self.entries)
        if query:
            self.count_lbl.configure(text=f"{shown}/{total} termos")
        else:
            suffix = "termo" if total == 1 else "termos"
            self.count_lbl.configure(text=f"{total} {suffix}")

        if total == 0:
            self._empty_state_lbl.configure(
                text=(
                    "Nenhum termo no glossário ainda. "
                    "Preencha os campos abaixo e clique em Adicionar."
                )
            )
            self._empty_state_lbl.grid(
                row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0)
            )
        elif shown == 0:
            self._empty_state_lbl.configure(text="Nenhum termo corresponde à busca.")
            self._empty_state_lbl.grid(
                row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0)
            )
        else:
            self._empty_state_lbl.configure(text="")
            self._empty_state_lbl.grid_remove()

        if select_index is not None and self.tree.exists(str(select_index)):
            self.tree.selection_set(str(select_index))
            self.tree.see(str(select_index))

        self._sync_action_buttons()

    def _sync_action_buttons(self):
        has_sel = self._selected_entry_index() is not None
        editing = self._editing_index is not None
        if editing:
            self.btn_edit.configure(text="Atualizar", state=tk.NORMAL)
            self.btn_cancel_edit.configure(state=tk.NORMAL)
        else:
            self.btn_edit.configure(
                text="Editar", state=tk.NORMAL if has_sel else tk.DISABLED
            )
            self.btn_cancel_edit.configure(state=tk.DISABLED)
        self.btn_remove.configure(state=tk.NORMAL if has_sel else tk.DISABLED)

    def _clear_form(self):
        self.term_var.set("")
        self.translation_var.set("")
        self.note_var.set("")
        self._editing_index = None
        self._sync_action_buttons()

    def _cancel_edit(self):
        self._clear_form()
        self.error_lbl.configure(text="")

    def _find_existing_term_index(self, term, *, exclude_index=None):
        folded = term.strip().lower()
        for idx, entry in enumerate(self.entries):
            if exclude_index is not None and idx == exclude_index:
                continue
            if entry.term.strip().lower() == folded:
                return idx
        return None

    def _on_tree_select(self, _event=None):
        self._sync_action_buttons()

    def _on_tree_double_click(self, _event=None):
        self._start_edit_selected()

    def _on_tree_delete(self, _event=None):
        self._remove_selected_entry()
        return "break"

    def _on_form_return(self, _event=None):
        if self._editing_index is not None:
            self._apply_edit()
        else:
            self._add_entry()
        return "break"

    def _add_entry(self):
        entry, err = validate_glossary_row(
            self.term_var.get(),
            self.translation_var.get(),
            self.note_var.get(),
        )
        if err:
            self.error_lbl.configure(text=err)
            return False

        dup_idx = self._find_existing_term_index(entry.term)
        if dup_idx is not None:
            self.error_lbl.configure(
                text=(
                    f"Termo duplicado: '{entry.term}' já existe no glossário. "
                    "Selecione o termo existente e clique em Editar para alterá-lo."
                )
            )
            if self.tree.exists(str(dup_idx)):
                self.tree.selection_set(str(dup_idx))
                self.tree.see(str(dup_idx))
            return False

        self.entries.append(entry)
        new_idx = len(self.entries) - 1
        self._clear_form()
        self.error_lbl.configure(text="")
        self._refresh_table(select_index=new_idx)
        self.term_entry.focus_set()
        return True

    def _start_edit_selected(self):
        idx = self._selected_entry_index()
        if idx is None:
            self.error_lbl.configure(text="Selecione um termo na tabela para editar.")
            return False
        entry = self.entries[idx]
        self._editing_index = idx
        self.term_var.set(entry.term)
        self.translation_var.set(entry.translation)
        self.note_var.set(entry.note)
        self.error_lbl.configure(text="")
        self._sync_action_buttons()
        self.term_entry.focus_set()
        self.term_entry.selection_range(0, tk.END)
        return True

    def _apply_edit(self):
        idx = self._editing_index
        if idx is None or not (0 <= idx < len(self.entries)):
            self._clear_form()
            return False
        entry, err = validate_glossary_row(
            self.term_var.get(),
            self.translation_var.get(),
            self.note_var.get(),
        )
        if err:
            self.error_lbl.configure(text=err)
            return False

        dup_idx = self._find_existing_term_index(entry.term, exclude_index=idx)
        if dup_idx is not None:
            self.error_lbl.configure(
                text=f"Termo duplicado: '{entry.term}' já existe em outra linha."
            )
            return False

        self.entries[idx] = entry
        self._clear_form()
        self.error_lbl.configure(text="")
        self._refresh_table(select_index=idx)
        return True

    def _edit_or_update_entry(self):
        if self._editing_index is not None:
            return self._apply_edit()
        return self._start_edit_selected()

    def _remove_selected_entry(self):
        idx = self._selected_entry_index()
        if idx is None:
            return False
        self.entries.pop(idx)
        if self._editing_index is not None:
            if self._editing_index == idx:
                self._clear_form()
            elif self._editing_index > idx:
                self._editing_index -= 1
        self.error_lbl.configure(text="")
        next_sel = min(idx, len(self.entries) - 1) if self.entries else None
        self._refresh_table(select_index=next_sel)
        return True

    def _commit_pending_form_if_any(self):
        has_input = any(
            v.get().strip()
            for v in (self.term_var, self.translation_var, self.note_var)
        )
        if not has_input:
            return True
        if self._editing_index is not None:
            return self._apply_edit()
        return self._add_entry()

    def _prepare_serialized_content(self):
        if not self._commit_pending_form_if_any():
            return None
        validated, err = validate_glossary_entries(self.entries)
        if err:
            self.error_lbl.configure(text=err)
            return None
        self.entries = validated
        self.error_lbl.configure(text="")
        return serialize_glossary_entries(validated)

    def _write_to_path(self, target, content):
        try:
            atomic_write_bytes(target, content.encode("utf-8"))
        except OSError as err:
            self.error_lbl.configure(text=f"Erro ao salvar arquivo: {err}")
            return False
        self.current_path = target
        self._initial_entries = list(self.entries)
        self._initial_path = self.current_path
        self.result_path = target
        self.file_lbl.configure(text=self._file_header_text())
        self.destroy()
        return True

    def _save(self):
        if not self.current_path:
            return self._save_as()
        content = self._prepare_serialized_content()
        if content is None:
            return False
        return self._write_to_path(self.current_path, content)

    def _save_as(self):
        content = self._prepare_serialized_content()
        if content is None:
            return False
        base_dir = _resolve_gui_hook("BASE_DIR", gui_state.BASE_DIR)
        initial_dir = (
            os.path.dirname(self.current_path)
            if self.current_path and os.path.isdir(os.path.dirname(self.current_path))
            else getattr(self.app, "last_dir", base_dir)
        )
        initial_file = (
            os.path.basename(self.current_path)
            if self.current_path
            else "glossario.txt"
        )
        target = filedialog.asksaveasfilename(
            parent=self,
            title="Salvar arquivo de glossário",
            defaultextension=".txt",
            initialfile=initial_file,
            filetypes=[
                ("Glossário (*.txt)", "*.txt"),
                ("Todos os Arquivos (*.*)", "*.*"),
            ],
            initialdir=initial_dir,
        )
        if not target:
            return False
        return self._write_to_path(target, content)


class SamplePreviewDialog(ModalDialogMixin, tk.Toplevel):
    """Resumo somente leitura exibido ao concluir uma amostra (--test --test_num)."""

    def __init__(self, app, output_path, paragraph_count, source_path=""):
        super().__init__(app)
        self.app = app
        self.output_path = str(output_path or "")
        self.paragraph_count = gui_state.clamp_test_num(paragraph_count)
        self.source_path = str(source_path or "")

        self.title("Prévia da Amostra Concluída")
        self.resizable(True, True)

        body = ttk.Frame(self, padding=14)
        body.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            body,
            text="Amostra traduzida com sucesso!",
            font=("Segoe UI", 10, "bold"),
            foreground=SUCCESS_TEXT_COLOR,
        ).pack(anchor=tk.W, pady=(0, 6))

        if self.source_path:
            ttk.Label(
                body,
                text=f"Livro original: {os.path.basename(self.source_path)}",
            ).pack(anchor=tk.W, pady=(0, 2))

        self.count_lbl = ttk.Label(
            body,
            text=f"Parágrafos traduzidos na amostra: {self.paragraph_count}",
            font=("Segoe UI", 9, "bold"),
        )
        self.count_lbl.pack(anchor=tk.W, pady=(0, 8))

        ttk.Label(body, text="Arquivo da amostra gerado:").pack(anchor=tk.W)
        self.path_var = tk.StringVar(
            value=self.output_path or "(Arquivo não localizado no disco)"
        )
        self.path_entry = ttk.Entry(
            body, textvariable=self.path_var, width=62, state="readonly"
        )
        self.path_entry.pack(fill=tk.X, pady=(2, 8))

        self.note_lbl = ttk.Label(
            body,
            text=(
                "A fila permaneceu intacta, nenhum arquivo original foi apagado "
                "e nada foi enviado ao Google Drive."
            ),
            foreground=MUTED_TEXT_COLOR,
            wraplength=460,
            justify=tk.LEFT,
        )
        self.note_lbl.pack(anchor=tk.W, fill=tk.X, pady=(0, 12))
        bind_dynamic_wrap(body, self.note_lbl, padding=28, min_wrap=240)

        btn_row = ttk.Frame(body)
        btn_row.pack(fill=tk.X)
        has_file = bool(self.output_path and os.path.exists(self.output_path))
        self.btn_open_file = ttk.Button(
            btn_row,
            text="Abrir Arquivo",
            command=self._open_file,
            state=tk.NORMAL if has_file else tk.DISABLED,
        )
        self.btn_open_file.pack(side=tk.LEFT)
        self.btn_open_folder = ttk.Button(
            btn_row,
            text="Abrir Pasta",
            command=self._open_folder,
            state=tk.NORMAL if self.output_path else tk.DISABLED,
        )
        self.btn_open_folder.pack(side=tk.LEFT, padx=(8, 0))
        self.btn_close = ttk.Button(btn_row, text="Fechar", command=self.destroy)
        self.btn_close.pack(side=tk.RIGHT)

        self.configure_modal(
            app,
            close_handler=self.destroy,
            initial_focus=self.btn_open_file if has_file else self.btn_close,
        )
        self.update_idletasks()
        self.minsize(420, 220)

    def destroy(self):
        if getattr(self.app, "_sample_preview_dialog", None) is self:
            self.app._sample_preview_dialog = None
        super().destroy()

    def _open_file(self):
        if not self.output_path or not os.path.exists(self.output_path):
            messagebox.showerror(
                "Erro",
                f"Arquivo não encontrado no disco:\n{self.output_path}",
                parent=self,
            )
            return
        open_file = _resolve_gui_hook("_open_file_in_os", gui_commands._open_file_in_os)
        try:
            open_file(self.output_path)
        except Exception as err:
            messagebox.showerror(
                "Erro", f"Não foi possível abrir o arquivo:\n{err}", parent=self
            )

    def _open_folder(self):
        if not self.output_path:
            return
        open_folder = _resolve_gui_hook(
            "_open_folder_in_os", gui_commands._open_folder_in_os
        )
        try:
            open_folder(self.output_path)
        except Exception as err:
            messagebox.showerror(
                "Erro", f"Não foi possível abrir a pasta:\n{err}", parent=self
            )


class WidgetTooltip:
    """Tooltip leve para widgets Tk (funciona tambem quando desabilitado)."""

    def __init__(self, widget, text="", delay_ms=350):
        self.widget = widget
        self.text = str(text or "")
        self.delay_ms = int(delay_ms)
        self._after_id = None
        self._tip_window = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<FocusIn>", self._schedule, add="+")
        widget.bind("<FocusOut>", self._hide, add="+")
        widget.bind("<Escape>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def set_text(self, text):
        self.text = str(text or "")
        if not self.text:
            self._hide()

    def _schedule(self, _event=None):
        self._cancel_scheduled()
        if not self.text:
            return
        try:
            if not self.widget.winfo_exists():
                return
            self._after_id = self.widget.after(self.delay_ms, self._show)
        except Exception:
            self._after_id = None

    def _cancel_scheduled(self):
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self):
        self._after_id = None
        if not self.text or self._tip_window is not None:
            return
        try:
            if not self.widget.winfo_exists():
                return
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        except Exception:
            return
        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)
        tip.wm_geometry(f"+{x}+{y}")
        lbl = tk.Label(
            tip,
            text=self.text,
            justify=tk.LEFT,
            background="#fffbe6",
            foreground="#2b2b2b",
            relief=tk.SOLID,
            borderwidth=1,
            font=("Segoe UI", 8),
            padx=6,
            pady=4,
            wraplength=320,
        )
        lbl.pack()
        self._tip_window = tip

    def _hide(self, _event=None):
        self._cancel_scheduled()
        tip = self._tip_window
        self._tip_window = None
        if tip is not None:
            try:
                tip.destroy()
            except Exception:
                pass


def _format_int_br(value):
    if value is None:
        return "—"
    return f"{int(value):,}".replace(",", ".")


class PlanPreviewDialog(ModalDialogMixin, tk.Toplevel):
    """Modal somente leitura exibindo o relatorio de --plan-dry-run."""

    COPY_STATUS_TIMEOUT_MS = 3000

    def __init__(self, app, book_path, summary):
        super().__init__(app)
        self.app = app
        self.book_path = str(book_path or "")
        if isinstance(summary, str):
            summary = gui_commands.parse_plan_dry_run_output(summary)
        self.summary = summary
        self.fixed_layout_banner = None
        self.fixed_layout_warning_lbl = None
        self._copy_status_after_id = None

        self.title("Prévia do Plano de Tradução (Custo Zero)")
        self.geometry("760x560")
        self.minsize(600, 420)
        self.resizable(True, True)

        body = ttk.Frame(self, padding=14)
        body.pack(fill=tk.BOTH, expand=True)

        header_frame = ttk.Frame(body)
        header_frame.pack(fill=tk.X, pady=(0, 8))
        book_label = os.path.basename(self.book_path) if self.book_path else "EPUB"
        ttk.Label(
            header_frame,
            text=f"Plano de tradução: {book_label}",
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor=tk.W)
        self.subtitle_lbl = ttk.Label(
            header_frame,
            text=(
                "Análise local (--plan-dry-run) — nenhuma chamada de API, "
                "nenhuma chave necessária e nenhum crédito consumido."
            ),
            foreground=MUTED_TEXT_COLOR,
            wraplength=720,
            justify=tk.LEFT,
        )
        self.subtitle_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        bind_dynamic_wrap(header_frame, self.subtitle_lbl, padding=8, min_wrap=200)

        if self.summary.fixed_layout_warning:
            banner = tk.Frame(
                body,
                bg="#fff3cd",
                highlightbackground="#e0a800",
                highlightthickness=1,
                padx=10,
                pady=8,
            )
            banner.pack(fill=tk.X, pady=(0, 10))
            tk.Label(
                banner,
                text="\u26a0 Aviso: EPUB de layout fixo (pre-paginated)",
                font=("Segoe UI", 9, "bold"),
                bg="#fff3cd",
                fg="#664d03",
                anchor=tk.W,
            ).pack(fill=tk.X)
            self.fixed_layout_warning_lbl = tk.Label(
                banner,
                text=self.summary.fixed_layout_warning,
                font=("Segoe UI", 9),
                bg="#fff3cd",
                fg="#664d03",
                justify=tk.LEFT,
                wraplength=700,
                anchor=tk.W,
            )
            self.fixed_layout_warning_lbl.pack(fill=tk.X, pady=(2, 0))
            bind_dynamic_wrap(
                banner, self.fixed_layout_warning_lbl, padding=24, min_wrap=180
            )
            self.fixed_layout_banner = banner

        summary_box = ttk.LabelFrame(body, text="Resumo do Plano", padding=10)
        summary_box.pack(fill=tk.X, pady=(0, 10))
        for col in range(5):
            summary_box.columnconfigure(col, weight=1, uniform="metrics")

        docs_val = _format_int_br(self.summary.documents)
        chars_val = _format_int_br(self.summary.total_chars)
        cov_val = (
            f"{self.summary.coverage_pct:.1f}%"
            if self.summary.coverage_pct is not None
            else "—"
        )
        skipped_val = self.summary.skipped_summary or "0 (nenhum)"
        req_val = _format_int_br(self.summary.estimated_requests)

        metrics = [
            ("documents", "Documentos", docs_val),
            ("chars", "Caracteres", chars_val),
            ("coverage", "Cobertura", cov_val),
            ("skipped", "Caracteres ignorados", skipped_val),
            ("requests", "Requisições estimadas", req_val),
        ]
        self.metrics_labels = {}
        for col, (key, title, val) in enumerate(metrics):
            cell = ttk.Frame(summary_box, padding=(4, 0))
            cell.grid(row=0, column=col, sticky="nsew")
            title_lbl = ttk.Label(
                cell,
                text=title,
                foreground=MUTED_TEXT_COLOR,
                font=("Segoe UI", 8),
                justify=tk.LEFT,
            )
            title_lbl.pack(anchor=tk.W, fill=tk.X)
            bind_dynamic_wrap(cell, title_lbl, padding=10, min_wrap=80)
            val_lbl = ttk.Label(
                cell,
                text=val,
                font=("Segoe UI", 10, "bold"),
                wraplength=150,
                justify=tk.LEFT,
            )
            val_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
            bind_dynamic_wrap(cell, val_lbl, padding=10, min_wrap=80)
            self.metrics_labels[key] = val_lbl

        if self.summary.batched_units is not None or self.summary.batch_limit:
            detail_parts = []
            if self.summary.batched_units is not None:
                detail_parts.append(
                    f"{_format_int_br(self.summary.batched_units)} unidade(s) agrupadas"
                )
            if self.summary.batch_limit:
                detail_parts.append(f"limite: {self.summary.batch_limit}")
            ttk.Label(
                summary_box,
                text=" · ".join(detail_parts),
                foreground=MUTED_TEXT_COLOR,
                font=("Segoe UI", 8),
            ).grid(row=1, column=0, columnspan=5, sticky="w", padx=4, pady=(6, 0))

        btn_row = ttk.Frame(body)
        btn_row.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 0))
        self.btn_copy_report = ttk.Button(
            btn_row, text="Copiar Relatório", command=self.copy_report
        )
        self.btn_copy_report.pack(side=tk.LEFT)
        self.copy_status_lbl = ttk.Label(
            btn_row, text="", foreground=SUCCESS_TEXT_COLOR, font=("Segoe UI", 8)
        )
        self.copy_status_lbl.pack(side=tk.LEFT, padx=(8, 0))
        self.btn_close = ttk.Button(btn_row, text="Fechar", command=self.destroy)
        self.btn_close.pack(side=tk.RIGHT)

        table_frame = ttk.LabelFrame(
            body, text="Relatório Completo do Plano", padding=6
        )
        table_frame.pack(fill=tk.BOTH, expand=True)
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)

        self.report_text = tk.Text(
            table_frame,
            height=10,
            wrap=tk.NONE,
            font=("Consolas", 9),
            bg="#f8f9fa",
            fg="#1f2328",
            relief=tk.FLAT,
            padx=6,
            pady=6,
        )
        v_scroll = ttk.Scrollbar(
            table_frame, orient=tk.VERTICAL, command=self.report_text.yview
        )
        h_scroll = ttk.Scrollbar(
            table_frame, orient=tk.HORIZONTAL, command=self.report_text.xview
        )
        self.report_text.configure(
            yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set
        )
        self.report_text.grid(row=0, column=0, sticky="nsew")
        v_scroll.grid(row=0, column=1, sticky="ns")
        h_scroll.grid(row=1, column=0, sticky="ew")

        report_content = self.summary.raw_output or self.summary.plan_table or ""
        self.report_text.insert("1.0", report_content)
        self.report_text.configure(state=tk.DISABLED)

        self.configure_modal(
            app, close_handler=self.destroy, initial_focus=self.btn_copy_report
        )

    def _cancel_copy_status_timer(self):
        after_id = getattr(self, "_copy_status_after_id", None)
        if after_id is not None:
            self._copy_status_after_id = None
            try:
                self.after_cancel(after_id)
            except tk.TclError:
                pass

    def _clear_copy_status(self):
        self._copy_status_after_id = None
        try:
            if self.winfo_exists():
                self.copy_status_lbl.configure(text="")
        except tk.TclError:
            pass

    def copy_report(self):
        text = self.summary.raw_output or self.summary.plan_table or ""
        self._cancel_copy_status_timer()
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update_idletasks()
        except tk.TclError:
            self.copy_status_lbl.configure(
                text="Não foi possível copiar para a área de transferência.",
                foreground=ERROR_TEXT_COLOR,
            )
        else:
            self.copy_status_lbl.configure(
                text="Relatório copiado!",
                foreground=SUCCESS_TEXT_COLOR,
            )
        try:
            self._copy_status_after_id = self.after(
                self.COPY_STATUS_TIMEOUT_MS, self._clear_copy_status
            )
        except tk.TclError:
            self._copy_status_after_id = None

    def destroy(self):
        self._cancel_copy_status_timer()
        if getattr(self.app, "_plan_preview_dialog", None) is self:
            self.app._plan_preview_dialog = None
        super().destroy()


class EpubChapterPickerDialog(ModalDialogMixin, tk.Toplevel):
    """Dialogo modal com checklist de capitulos/documentos de um EPUB."""

    def __init__(
        self,
        app,
        book_path,
        chapters=None,
        *,
        only_filelist="",
        exclude_filelist="",
    ):
        super().__init__(app)
        self.app = app
        self.book_path = book_path
        if chapters is None:
            inspect_fn = _resolve_gui_hook(
                "inspect_epub_chapters", gui_state.inspect_epub_chapters
            )
            chapters = inspect_fn(book_path)
        self.chapters = list(chapters or ())
        self.result = None
        self.chapter_vars = {}
        self.chapter_checks = []
        self._chapter_rows = []
        self._visible_file_names = []
        self.filter_var = tk.StringVar(value="")

        self.title("Cap\u00edtulos do EPUB")
        self.geometry("600x480")
        self.minsize(460, 360)

        body = ttk.Frame(self, padding=12)
        body.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            body,
            text=os.path.basename(str(book_path or "")),
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor=tk.W)
        self.hint_lbl = ttk.Label(
            body,
            text=(
                "Marque os cap\u00edtulos/documentos que deseja traduzir. "
                "Desmarque capa, sum\u00e1rio ou ap\u00eandices para pular."
            ),
            foreground=MUTED_TEXT_COLOR,
            wraplength=560,
            justify=tk.LEFT,
        )
        self.hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 8))
        bind_dynamic_wrap(body, self.hint_lbl, padding=24, min_wrap=220)

        filter_row = ttk.Frame(body)
        filter_row.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(filter_row, text="Filtrar cap\u00edtulos:").pack(
            side=tk.LEFT, padx=(0, 6)
        )
        self.filter_entry = ttk.Entry(filter_row, textvariable=self.filter_var)
        self.filter_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_clear_filter = ttk.Button(
            filter_row,
            text="Limpar",
            command=self.clear_filter,
            state=tk.DISABLED,
        )
        self.btn_clear_filter.pack(side=tk.LEFT, padx=(6, 0))

        toolbar = ttk.Frame(body)
        toolbar.pack(fill=tk.X, pady=(0, 6))
        self.btn_select_all = ttk.Button(
            toolbar, text="Selecionar todos", command=self.select_all
        )
        self.btn_select_all.pack(side=tk.LEFT)
        self.btn_clear_all = ttk.Button(
            toolbar, text="Limpar sele\u00e7\u00e3o", command=self.clear_all
        )
        self.btn_clear_all.pack(side=tk.LEFT, padx=(6, 0))
        self.btn_invert = ttk.Button(
            toolbar, text="Inverter", command=self.invert_selection
        )
        self.btn_invert.pack(side=tk.LEFT, padx=(6, 0))
        self.summary_lbl = ttk.Label(
            toolbar, text="", font=("Segoe UI", 9, "bold"), foreground="#005cba"
        )
        self.summary_lbl.pack(side=tk.RIGHT)

        btn_row = ttk.Frame(body)
        btn_row.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))
        self.btn_cancel = ttk.Button(btn_row, text="Cancelar", command=self._on_cancel)
        self.btn_cancel.pack(side=tk.RIGHT)
        self.btn_apply = ttk.Button(btn_row, text="Aplicar", command=self._apply)
        self.btn_apply.pack(side=tk.RIGHT, padx=(0, 6))

        self.error_lbl = ttk.Label(
            body, text="", foreground=ERROR_TEXT_COLOR, wraplength=560
        )
        self.error_lbl.pack(side=tk.BOTTOM, anchor=tk.W, fill=tk.X, pady=(4, 0))
        bind_dynamic_wrap(body, self.error_lbl, padding=24, min_wrap=220)

        list_container = ttk.Frame(body, relief=tk.SOLID, borderwidth=1)
        list_container.pack(fill=tk.BOTH, expand=True)
        list_container.rowconfigure(0, weight=1)
        list_container.columnconfigure(0, weight=1)

        self._canvas = tk.Canvas(list_container, highlightthickness=0)
        v_scroll = ttk.Scrollbar(
            list_container, orient=tk.VERTICAL, command=self._canvas.yview
        )
        h_scroll = ttk.Scrollbar(
            list_container, orient=tk.HORIZONTAL, command=self._canvas.xview
        )
        self._canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)
        self._canvas.grid(row=0, column=0, sticky="nsew")
        v_scroll.grid(row=0, column=1, sticky="ns")
        h_scroll.grid(row=1, column=0, sticky="ew")

        self._list_frame = ttk.Frame(self._canvas, padding=6)
        self._canvas_window = self._canvas.create_window(
            (0, 0), window=self._list_frame, anchor="nw"
        )

        self._list_frame.bind("<Configure>", self._refresh_scrollregion)
        self.bind("<MouseWheel>", self._on_mousewheel, add="+")
        self.bind("<Button-4>", self._on_mousewheel, add="+")
        self.bind("<Button-5>", self._on_mousewheel, add="+")

        self._no_match_lbl = ttk.Label(
            self._list_frame,
            text="Nenhum cap\u00edtulo corresponde ao filtro.",
            foreground=MUTED_TEXT_COLOR,
        )

        all_files = [ch.file_name for ch in self.chapters]
        selected_files = set(
            gui_state.resolve_selected_chapters(
                all_files,
                only_filelist=only_filelist,
                exclude_filelist=exclude_filelist,
            )
        )

        if not self.chapters:
            ttk.Label(
                self._list_frame,
                text="Nenhum documento HTML/XHTML encontrado neste EPUB.",
                foreground=MUTED_TEXT_COLOR,
            ).pack(anchor=tk.W, pady=6)
        else:
            for idx, chapter in enumerate(self.chapters, start=1):
                var = tk.BooleanVar(value=chapter.file_name in selected_files)
                self.chapter_vars[chapter.file_name] = var
                label = self._format_chapter_label(idx, chapter)
                chk = ttk.Checkbutton(
                    self._list_frame,
                    text=label,
                    variable=var,
                    command=self._update_summary,
                )
                chk.pack(anchor=tk.W, fill=tk.X, pady=1)
                self.chapter_checks.append(chk)
                haystack = f"{chapter.title or ''} {chapter.file_name} {label}".lower()
                self._chapter_rows.append((chapter, var, chk, haystack))
                self._visible_file_names.append(chapter.file_name)

        self._initial_selected = frozenset(self.selected_file_names())
        self.filter_var.trace_add("write", self._on_filter_change)

        self._update_summary()
        self.configure_modal(
            app, close_handler=self._on_cancel, initial_focus=self.btn_apply
        )

    def _refresh_scrollregion(self, _event=None):
        try:
            bbox = self._canvas.bbox("all")
            self._canvas.configure(scrollregion=bbox or (0, 0, 0, 0))
        except tk.TclError:
            pass

    def _on_mousewheel(self, event):
        try:
            bbox = self._canvas.bbox("all")
            if not bbox:
                return
            content_height = bbox[3] - bbox[1]
            if content_height <= self._canvas.winfo_height():
                return
            num = getattr(event, "num", None)
            if num == 4:
                delta = -1
            elif num == 5:
                delta = 1
            else:
                event_delta = getattr(event, "delta", 0) or 0
                if event_delta == 0:
                    return
                delta = -1 if event_delta > 0 else 1
            self._canvas.yview_scroll(delta, "units")
        except tk.TclError:
            return

    def _is_filter_active(self):
        return bool(self.filter_var.get().strip())

    def _on_filter_change(self, *_args):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        self._apply_filter()

    def _apply_filter(self):
        raw_query = self.filter_var.get()
        query = raw_query.strip().lower()
        self.btn_clear_filter.configure(state=tk.NORMAL if raw_query else tk.DISABLED)

        if not self.chapters:
            self._visible_file_names = []
            self._update_summary()
            return

        self._no_match_lbl.pack_forget()
        visible_names = []
        for chapter, _var, chk, haystack in self._chapter_rows:
            chk.pack_forget()
            if not query or query in haystack:
                chk.pack(anchor=tk.W, fill=tk.X, pady=1)
                visible_names.append(chapter.file_name)

        self._visible_file_names = visible_names
        if query and not visible_names:
            self._no_match_lbl.pack(anchor=tk.W, pady=6)

        try:
            self._list_frame.update_idletasks()
            self._refresh_scrollregion()
            self._canvas.yview_moveto(0)
        except tk.TclError:
            pass
        self._update_summary()

    def clear_filter(self):
        self.filter_var.set("")
        try:
            self.filter_entry.focus_set()
        except tk.TclError:
            pass

    @staticmethod
    def _format_chapter_label(idx, chapter):
        base = os.path.basename(chapter.file_name)
        title = (chapter.title or "").strip()
        if len(title) > 44:
            title = title[:41].rstrip() + "..."
        if title and title != base and title != chapter.file_name:
            name_part = f"{title}  [{chapter.file_name}]"
        else:
            name_part = chapter.file_name
        if chapter.char_count > 0:
            chars_part = f" ({_format_int_br(chapter.char_count)} chars)"
        else:
            chars_part = " (sem texto)"
        return f"{idx}. {name_part}{chars_part}"

    def selected_file_names(self):
        return [
            ch.file_name
            for ch in self.chapters
            if self.chapter_vars.get(ch.file_name)
            and self.chapter_vars[ch.file_name].get()
        ]

    def _target_file_names(self):
        if self._is_filter_active():
            return list(self._visible_file_names)
        return [ch.file_name for ch in self.chapters]

    def _has_unsaved_changes(self):
        return frozenset(self.selected_file_names()) != self._initial_selected

    def _on_cancel(self):
        if self._has_unsaved_changes():
            discard = messagebox.askyesno(
                "Descartar altera\u00e7\u00f5es?",
                "Existem altera\u00e7\u00f5es n\u00e3o salvas na sele\u00e7\u00e3o de cap\u00edtulos. Deseja descart\u00e1-las e fechar?",
                default=messagebox.NO,
                parent=self,
            )
            if not discard:
                return
        self.destroy()

    def _update_summary(self):
        total = len(self.chapters)
        selected = len(self.selected_file_names())
        if self._is_filter_active():
            visible = len(self._visible_file_names)
            vis_word = "vis\u00edvel" if visible == 1 else "vis\u00edveis"
            self.summary_lbl.configure(
                text=f"{selected}/{total} cap\u00edtulos ({visible} {vis_word})"
            )
        else:
            self.summary_lbl.configure(text=f"{selected}/{total} cap\u00edtulos")
        if total == 0:
            self.error_lbl.configure(
                text="Nenhum cap\u00edtulo dispon\u00edvel neste EPUB."
            )
            self.btn_apply.configure(state=tk.DISABLED)
        elif selected == 0:
            self.error_lbl.configure(
                text="Selecione ao menos 1 cap\u00edtulo para traduzir."
            )
            self.btn_apply.configure(state=tk.DISABLED)
        else:
            self.error_lbl.configure(text="")
            self.btn_apply.configure(state=tk.NORMAL)

    def select_all(self):
        for file_name in self._target_file_names():
            var = self.chapter_vars.get(file_name)
            if var is not None:
                var.set(True)
        self._update_summary()

    def clear_all(self):
        for file_name in self._target_file_names():
            var = self.chapter_vars.get(file_name)
            if var is not None:
                var.set(False)
        self._update_summary()

    def invert_selection(self):
        for file_name in self._target_file_names():
            var = self.chapter_vars.get(file_name)
            if var is not None:
                var.set(not var.get())
        self._update_summary()

    def _apply(self):
        selected = self.selected_file_names()
        if not selected:
            self._update_summary()
            return
        all_files = [ch.file_name for ch in self.chapters]
        only_csv, exclude_csv = gui_state.compute_chapter_filter_args(
            all_files, selected
        )
        self.result = (only_csv, exclude_csv, len(selected), len(all_files))
        self.destroy()

    def destroy(self):
        if getattr(self.app, "_chapter_picker_dialog", None) is self:
            self.app._chapter_picker_dialog = None
        super().destroy()


class RetranslateDialog(ModalDialogMixin, tk.Toplevel):
    """Dialogo modal guiado para retraducao seletiva (--retranslate) de EPUB bilingue."""

    AUTO_CHAPTER_LABEL = "Autom\u00e1tico (detectar pelo texto inicial)"

    def __init__(self, app, *, initial_source="", initial_translated=""):
        super().__init__(app)
        self.app = app
        self.result = None
        self.chapters = []
        self._chapter_load_token = 0
        self._loaded_chapters_path = ""
        self._chapter_label_to_file = {self.AUTO_CHAPTER_LABEL: ""}

        self.title("Retraduzir Trecho de EPUB")
        self.geometry("660x620")
        self.minsize(540, 520)
        self.resizable(True, True)

        self._initial_source = str(initial_source or "").strip()
        self._initial_translated = str(initial_translated or "").strip()
        self.source_epub_var = tk.StringVar(value=self._initial_source)
        self.translated_epub_var = tk.StringVar(value=self._initial_translated)
        self.chapter_var = tk.StringVar(value=self.AUTO_CHAPTER_LABEL)

        body = ttk.Frame(self, padding=12)
        body.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            body,
            text="Retraduzir trecho espec\u00edfico em EPUB bil\u00edngue",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor=tk.W)
        self.subtitle_lbl = ttk.Label(
            body,
            text=(
                "Selecione o EPUB original e o EPUB bil\u00edngue j\u00e1 traduzido, "
                "cole um trecho do par\u00e1grafo inicial (no idioma original) e "
                "opcionalmente o texto final para retraduzir um intervalo."
            ),
            foreground=MUTED_TEXT_COLOR,
            wraplength=600,
            justify=tk.LEFT,
        )
        self.subtitle_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 10))
        bind_dynamic_wrap(body, self.subtitle_lbl, padding=24, min_wrap=240)

        # Arquivos EPUB
        files_frame = ttk.LabelFrame(body, text="Arquivos EPUB", padding=8)
        files_frame.pack(fill=tk.X, pady=(0, 8))
        files_frame.columnconfigure(1, weight=1)

        ttk.Label(files_frame, text="EPUB original (fonte):").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 6)
        )
        self.source_entry = ttk.Entry(files_frame, textvariable=self.source_epub_var)
        self.source_entry.grid(row=0, column=1, sticky="ew", pady=(0, 6))
        self.btn_browse_source = ttk.Button(
            files_frame, text="Escolher...", command=self._browse_source
        )
        self.btn_browse_source.grid(row=0, column=2, padx=(6, 0), pady=(0, 6))

        ttk.Label(files_frame, text="EPUB traduzido (bil\u00edngue):").grid(
            row=1, column=0, sticky="w", padx=(0, 8)
        )
        self.translated_entry = ttk.Entry(
            files_frame, textvariable=self.translated_epub_var
        )
        self.translated_entry.grid(row=1, column=1, sticky="ew")
        self.btn_browse_translated = ttk.Button(
            files_frame, text="Escolher...", command=self._browse_translated
        )
        self.btn_browse_translated.grid(row=1, column=2, padx=(6, 0))

        # Capitulo opcional
        chapter_frame = ttk.Frame(body)
        chapter_frame.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(
            chapter_frame, text="Cap\u00edtulo / arquivo interno (opcional):"
        ).pack(anchor=tk.W)
        self.chapter_combo = ttk.Combobox(
            chapter_frame,
            textvariable=self.chapter_var,
            values=[self.AUTO_CHAPTER_LABEL],
            state="readonly",
        )
        self.chapter_combo.pack(fill=tk.X, pady=(2, 2))
        self.chapter_combo.bind(
            "<<ComboboxSelected>>", lambda _e: self._update_preview()
        )
        self.chapter_status_lbl = ttk.Label(
            chapter_frame,
            text="Autom\u00e1tico \u2014 o cap\u00edtulo ser\u00e1 localizado pelo texto inicial.",
            foreground=MUTED_TEXT_COLOR,
            wraplength=600,
            justify=tk.LEFT,
        )
        self.chapter_status_lbl.pack(anchor=tk.W, fill=tk.X)
        bind_dynamic_wrap(
            chapter_frame, self.chapter_status_lbl, padding=8, min_wrap=240
        )

        # Botoes (empacotados primeiro no rodape para nunca serem cortados)
        btn_row = ttk.Frame(body)
        btn_row.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))
        self.btn_cancel = ttk.Button(btn_row, text="Cancelar", command=self._on_cancel)
        self.btn_cancel.pack(side=tk.RIGHT)
        self.btn_run = ttk.Button(
            btn_row, text="Executar Retradu\u00e7\u00e3o", command=self._submit
        )
        self.btn_run.pack(side=tk.RIGHT, padx=(0, 6))

        # Erro inline
        self.error_lbl = ttk.Label(
            body,
            text="",
            foreground=ERROR_TEXT_COLOR,
            wraplength=600,
            justify=tk.LEFT,
        )
        self.error_lbl.pack(side=tk.BOTTOM, anchor=tk.W, fill=tk.X, pady=(4, 0))
        bind_dynamic_wrap(body, self.error_lbl, padding=24, min_wrap=240)

        # Previa do alvo
        preview_frame = ttk.LabelFrame(
            body, text="Resumo da Sele\u00e7\u00e3o", padding=6
        )
        preview_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(4, 0))
        self.preview_lbl = ttk.Label(
            preview_frame,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=580,
            justify=tk.LEFT,
        )
        self.preview_lbl.pack(anchor=tk.W, fill=tk.X)
        bind_dynamic_wrap(preview_frame, self.preview_lbl, padding=16, min_wrap=220)

        # Textos do trecho
        ttk.Label(
            body, text="Texto inicial no idioma original (obrigat\u00f3rio):"
        ).pack(anchor=tk.W)
        start_frame, self.start_text, self.start_scrollbar = create_scrolled_text(
            body, height=3, wrap=tk.WORD, font=("Segoe UI", 9)
        )
        start_frame.pack(fill=tk.BOTH, expand=True, pady=(2, 8))
        self.start_text.bind("<KeyRelease>", lambda _e: self._on_text_change())

        self.end_text_lbl = ttk.Label(
            body,
            text=(
                "Texto final no idioma original "
                "(opcional \u2014 deixe vazio para 1 par\u00e1grafo):"
            ),
            wraplength=600,
            justify=tk.LEFT,
        )
        self.end_text_lbl.pack(anchor=tk.W, fill=tk.X)
        bind_dynamic_wrap(body, self.end_text_lbl, padding=24, min_wrap=240)
        end_frame, self.end_text, self.end_scrollbar = create_scrolled_text(
            body, height=3, wrap=tk.WORD, font=("Segoe UI", 9)
        )
        end_frame.pack(fill=tk.BOTH, expand=True, pady=(2, 6))
        self.end_text.bind("<KeyRelease>", lambda _e: self._on_text_change())

        self.source_epub_var.trace_add("write", self._on_paths_changed)
        self.translated_epub_var.trace_add("write", self._on_paths_changed)

        self._update_preview()
        self._schedule_chapter_load()

        initial_focus = (
            self.start_text
            if (self.source_epub_var.get() and self.translated_epub_var.get())
            else self.source_entry
        )
        self.configure_modal(
            app, close_handler=self._on_cancel, initial_focus=initial_focus
        )

    def _dialog_initial_dir(self, current_path=""):
        cur = str(current_path or "").strip()
        if cur:
            parent = os.path.dirname(cur)
            if parent and os.path.isdir(parent):
                return parent
        base_dir = _resolve_gui_hook("BASE_DIR", gui_state.BASE_DIR)
        return getattr(self.app, "last_dir", base_dir) or base_dir

    def _browse_source(self):
        chosen = filedialog.askopenfilename(
            parent=self,
            title="Escolher EPUB original (fonte)",
            filetypes=[("Livros EPUB (*.epub)", "*.epub"), ("Todos (*.*)", "*.*")],
            initialdir=self._dialog_initial_dir(self.source_epub_var.get()),
        )
        if not chosen:
            return
        self.source_epub_var.set(chosen)
        if not self.translated_epub_var.get().strip():
            find_trans = _resolve_gui_hook(
                "find_translated_book", gui_commands.find_translated_book
            )
            suggested = find_trans(chosen)
            if (
                suggested
                and suggested.lower().endswith(".epub")
                and os.path.normcase(os.path.abspath(suggested))
                != os.path.normcase(os.path.abspath(chosen))
            ):
                self.translated_epub_var.set(suggested)

    def _browse_translated(self):
        chosen = filedialog.askopenfilename(
            parent=self,
            title="Escolher EPUB traduzido (bil\u00edngue)",
            filetypes=[("Livros EPUB (*.epub)", "*.epub"), ("Todos (*.*)", "*.*")],
            initialdir=self._dialog_initial_dir(
                self.translated_epub_var.get() or self.source_epub_var.get()
            ),
        )
        if not chosen:
            return
        self.translated_epub_var.set(chosen)

    def _on_paths_changed(self, *_args):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        self.error_lbl.configure(text="")
        self._update_preview()
        self._schedule_chapter_load()

    def _on_text_change(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        self.error_lbl.configure(text="")
        self._update_preview()

    def _chapter_inspection_target(self):
        for candidate in (
            self.translated_epub_var.get().strip(),
            self.source_epub_var.get().strip(),
        ):
            if (
                candidate
                and candidate.lower().endswith(".epub")
                and os.path.isfile(candidate)
            ):
                return candidate
        return ""

    def _schedule_chapter_load(self):
        target = self._chapter_inspection_target()
        if not target:
            self._loaded_chapters_path = ""
            self._chapter_load_token += 1
            self.chapters = []
            self._chapter_label_to_file = {self.AUTO_CHAPTER_LABEL: ""}
            self.chapter_combo.configure(values=[self.AUTO_CHAPTER_LABEL])
            self.chapter_var.set(self.AUTO_CHAPTER_LABEL)
            self.chapter_status_lbl.configure(
                text="Autom\u00e1tico \u2014 o cap\u00edtulo ser\u00e1 localizado pelo texto inicial.",
                foreground=MUTED_TEXT_COLOR,
            )
            return

        norm_target = os.path.abspath(target)
        if norm_target == self._loaded_chapters_path:
            return

        self._loaded_chapters_path = norm_target
        self._chapter_load_token += 1
        token = self._chapter_load_token
        self.chapter_status_lbl.configure(
            text=f"Carregando cap\u00edtulos de {os.path.basename(target)}...",
            foreground=MUTED_TEXT_COLOR,
        )
        inspect_fn = _resolve_gui_hook(
            "inspect_epub_chapters", gui_state.inspect_epub_chapters
        )

        def work():
            chapters = []
            err_msg = None
            try:
                chapters = list(inspect_fn(target) or ())
            except Exception as exc:
                err_msg = str(exc)
            log_queue = getattr(self.app, "log_queue", None)
            if log_queue is not None:
                log_queue.put(
                    (
                        "retranslate_chapters_loaded",
                        self,
                        token,
                        norm_target,
                        chapters,
                        err_msg,
                    )
                )
            else:
                try:
                    self.after(
                        0,
                        self._on_chapters_loaded,
                        token,
                        norm_target,
                        chapters,
                        err_msg,
                    )
                except Exception:
                    pass

        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _format_chapter_option(idx, chapter):
        title = (chapter.title or "").strip()
        base = os.path.basename(chapter.file_name)
        if len(title) > 42:
            title = title[:39].rstrip() + "..."
        if title and title != base and title != chapter.file_name:
            return f"{idx}. {title} [{chapter.file_name}]"
        return f"{idx}. {chapter.file_name}"

    def _on_chapters_loaded(self, token, epub_path, chapters, error_msg=None):
        if token != getattr(self, "_chapter_load_token", token):
            return
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return

        current_file = self.selected_chapter_file()
        self.chapters = list(chapters or ())
        mapping = {self.AUTO_CHAPTER_LABEL: ""}
        options = [self.AUTO_CHAPTER_LABEL]
        selected_label = self.AUTO_CHAPTER_LABEL
        for idx, chapter in enumerate(self.chapters, start=1):
            label = self._format_chapter_option(idx, chapter)
            if label in mapping:
                label = f"{label} (#{idx})"
            mapping[label] = chapter.file_name
            options.append(label)
            if current_file and chapter.file_name == current_file:
                selected_label = label

        self._chapter_label_to_file = mapping
        self.chapter_combo.configure(values=options)
        self.chapter_var.set(selected_label)

        if error_msg:
            self.chapter_status_lbl.configure(
                text=(
                    "N\u00e3o foi poss\u00edvel listar os cap\u00edtulos "
                    "(o modo Autom\u00e1tico continua dispon\u00edvel)."
                ),
                foreground=MUTED_TEXT_COLOR,
            )
        elif self.chapters:
            count = len(self.chapters)
            word = (
                "cap\u00edtulo carregado" if count == 1 else "cap\u00edtulos carregados"
            )
            self.chapter_status_lbl.configure(
                text=(
                    f"{count} {word} de {os.path.basename(epub_path)} "
                    "(deixe em Autom\u00e1tico para detectar pelo texto)."
                ),
                foreground=SUCCESS_TEXT_COLOR,
            )
        else:
            self.chapter_status_lbl.configure(
                text="Nenhum cap\u00edtulo HTML encontrado; use o modo Autom\u00e1tico.",
                foreground=MUTED_TEXT_COLOR,
            )
        self._update_preview()

    def selected_chapter_file(self):
        label = self.chapter_var.get()
        return self._chapter_label_to_file.get(label, "")

    def _get_start_text(self):
        return self.start_text.get("1.0", "end-1c").strip()

    def _get_end_text(self):
        return self.end_text.get("1.0", "end-1c").strip()

    def _update_preview(self):
        trans = self.translated_epub_var.get().strip()
        chapter = self.selected_chapter_file()
        start = self._get_start_text()
        end = self._get_end_text()

        target_name = (
            os.path.basename(trans)
            if trans
            else "(EPUB traduzido n\u00e3o selecionado)"
        )
        chapter_desc = chapter if chapter else "Autom\u00e1tico (pelo texto inicial)"
        if not start:
            scope_desc = "Aguardando texto inicial..."
        elif not end:
            snippet = start if len(start) <= 50 else start[:47].rstrip() + "..."
            scope_desc = f'1 par\u00e1grafo contendo: "{snippet}"'
        else:
            s_snip = start if len(start) <= 32 else start[:29].rstrip() + "..."
            e_snip = end if len(end) <= 32 else end[:29].rstrip() + "..."
            scope_desc = f'Intervalo: "{s_snip}" \u2192 "{e_snip}"'

        self.preview_lbl.configure(
            text=(
                f"Alvo: {target_name}\n"
                f"Cap\u00edtulo: {chapter_desc}\n"
                f"Trecho: {scope_desc}"
            )
        )

    def _submit(self):
        source = self.source_epub_var.get().strip()
        translated = self.translated_epub_var.get().strip()
        chapter_file = self.selected_chapter_file()
        start_str = self._get_start_text()
        end_str = self._get_end_text()

        errors = gui_commands.validate_retranslate_inputs(
            source, translated, start_str, end_str
        )
        if errors:
            self.error_lbl.configure(text="\n".join(errors))
            if (
                not source
                or not source.lower().endswith(".epub")
                or not os.path.isfile(source)
            ):
                self.source_entry.focus_set()
            elif (
                not translated
                or not translated.lower().endswith(".epub")
                or not os.path.isfile(translated)
            ):
                self.translated_entry.focus_set()
            else:
                self.start_text.focus_set()
            return

        self.error_lbl.configure(text="")
        self.result = {
            "source_epub": source,
            "translated_epub": translated,
            "chapter_file": chapter_file,
            "start_str": start_str,
            "end_str": end_str,
        }
        self.destroy()

    def _has_unsaved_changes(self):
        return bool(
            self.source_epub_var.get().strip() != getattr(self, "_initial_source", "")
            or self.translated_epub_var.get().strip()
            != getattr(self, "_initial_translated", "")
            or self._get_start_text()
            or self._get_end_text()
        )

    def _on_cancel(self):
        if self._has_unsaved_changes():
            discard = messagebox.askyesno(
                "Descartar altera\u00e7\u00f5es?",
                "Existem campos preenchidos na retradu\u00e7\u00e3o de EPUB. Deseja descart\u00e1-los e fechar?",
                default=messagebox.NO,
                parent=self,
            )
            if not discard:
                return
        self.result = None
        self.destroy()

    def destroy(self):
        self._chapter_load_token = getattr(self, "_chapter_load_token", 0) + 1
        if getattr(self.app, "_retranslate_dialog", None) is self:
            self.app._retranslate_dialog = None
        super().destroy()
