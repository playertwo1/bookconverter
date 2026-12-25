import os
import sys
import inspect
import shutil
import signal
import datetime
import subprocess
import threading
import queue
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# Modulos puros extraidos sob book_maker/ (sem Tk, exceto gui_dialogs).
from book_maker import (  # noqa: E402
    gui_commands as _gui_commands,
    gui_state as _gui_state,
    pdf_epub_job as pej,
)
from book_maker.gui_commands import (  # noqa: E402
    GDRIVE_BIN_ENV as GDRIVE_BIN_ENV,
    GDRIVE_FOLDER_ID as GDRIVE_FOLDER_ID,
    GDRIVE_FOLDER_ID_ENV as GDRIVE_FOLDER_ID_ENV,
    GDRIVE_UPLOAD_TIMEOUT as GDRIVE_UPLOAD_TIMEOUT,
    PlanDryRunSummary as PlanDryRunSummary,
    _is_valid_epub as _is_valid_epub,
    _open_file_in_os as _open_file_in_os,
    _open_folder_in_os as _open_folder_in_os,
    find_gdrive_cmd as find_gdrive_cmd,
    find_translated_book as find_translated_book,
    parse_plan_dry_run_output as parse_plan_dry_run_output,
    redact_command as redact_command,
    redact_proxy_url as redact_proxy_url,
    validate_retranslate_inputs as validate_retranslate_inputs,
)
from book_maker.gui_dialogs import (  # noqa: E402
    EpubChapterPickerDialog as EpubChapterPickerDialog,
    GlossaryEditorDialog as GlossaryEditorDialog,
    PdfEpubDialog as PdfEpubDialog,
    PlanPreviewDialog as PlanPreviewDialog,
    PromptEditorDialog as PromptEditorDialog,
    RetranslateDialog as RetranslateDialog,
    SamplePreviewDialog as SamplePreviewDialog,
    WidgetTooltip as WidgetTooltip,
)
from book_maker.gui_state import (  # noqa: E402
    ACTION_BTN_DISABLED_BG as ACTION_BTN_DISABLED_BG,
    ACTION_BTN_DISABLED_FG as ACTION_BTN_DISABLED_FG,
    ACTION_BTN_PAUSE_BG as ACTION_BTN_PAUSE_BG,
    ACTION_BTN_PAUSE_FG as ACTION_BTN_PAUSE_FG,
    ACTION_BTN_PLAN_BG as ACTION_BTN_PLAN_BG,
    ACTION_BTN_PLAN_FG as ACTION_BTN_PLAN_FG,
    ACTION_BTN_RUN_BG as ACTION_BTN_RUN_BG,
    ACTION_BTN_RUN_FG as ACTION_BTN_RUN_FG,
    ACTION_BTN_SAMPLE_BG as ACTION_BTN_SAMPLE_BG,
    ACTION_BTN_SAMPLE_FG as ACTION_BTN_SAMPLE_FG,
    ACTION_BTN_STOP_BG as ACTION_BTN_STOP_BG,
    ACTION_BTN_STOP_FG as ACTION_BTN_STOP_FG,
    API_KEY_PROVIDERS as API_KEY_PROVIDERS,
    CONTEXT_MODE_LABELS as CONTEXT_MODE_LABELS,
    CONTEXT_MODE_OFF as CONTEXT_MODE_OFF,
    CONTEXT_MODE_SESSION as CONTEXT_MODE_SESSION,
    CONTEXT_MODE_VALUES as CONTEXT_MODE_VALUES,
    CONTEXT_MODE_WINDOW as CONTEXT_MODE_WINDOW,
    CURATED_PROVIDER_PRESETS as CURATED_PROVIDER_PRESETS,
    DEFAULT_GUI_PREFS as DEFAULT_GUI_PREFS,
    DEFAULT_MODELS as DEFAULT_MODELS,
    ENGINE_MODELS as ENGINE_MODELS,
    ENGINE_STOP_WORDS as ENGINE_STOP_WORDS,
    EXCLUDE_TRANSLATE_TAGS_PRESET as EXCLUDE_TRANSLATE_TAGS_PRESET,
    FORMAT_ENV_KEYS as FORMAT_ENV_KEYS,
    MODEL_EXAMPLES as MODEL_EXAMPLES,
    MUTED_TEXT_COLOR as MUTED_TEXT_COLOR,
    PARALLEL_WORKERS_DEFAULT as PARALLEL_WORKERS_DEFAULT,
    PARALLEL_WORKERS_MAX as PARALLEL_WORKERS_MAX,
    PARALLEL_WORKERS_MIN as PARALLEL_WORKERS_MIN,
    PERCENT_RE as PERCENT_RE,
    PROMPT_DEFAULT_LABEL as PROMPT_DEFAULT_LABEL,
    PROMPT_PRESETS as PROMPT_PRESETS,
    PROVIDER_DEFAULT_LABEL as PROVIDER_DEFAULT_LABEL,
    PROVIDER_PRIMARY_ENV as PROVIDER_PRIMARY_ENV,
    REASONING_EFFORT_CHOICES as REASONING_EFFORT_CHOICES,
    SAMPLE_PARAGRAPHS_DEFAULT as SAMPLE_PARAGRAPHS_DEFAULT,
    SAMPLE_PARAGRAPHS_MAX as SAMPLE_PARAGRAPHS_MAX,
    SAMPLE_PARAGRAPHS_MIN as SAMPLE_PARAGRAPHS_MIN,
    SOURCE_LANG_DEFAULT as SOURCE_LANG_DEFAULT,
    SOURCE_LANG_PRESETS as SOURCE_LANG_PRESETS,
    STATUS_CANCELADO as STATUS_CANCELADO,
    STATUS_CONCLUIDO as STATUS_CONCLUIDO,
    STATUS_ERRO as STATUS_ERRO,
    STATUS_ICON as STATUS_ICON,
    STATUS_PAUSADO as STATUS_PAUSADO,
    STATUS_PENDENTE as STATUS_PENDENTE,
    STATUS_TRADUZINDO as STATUS_TRADUZINDO,
    STOP_NOTES as STOP_NOTES,
    STOP_PREFIX as STOP_PREFIX,
    TEMPERATURE_DEFAULT as TEMPERATURE_DEFAULT,
    TEMPERATURE_MAX as TEMPERATURE_MAX,
    TEMPERATURE_MIN as TEMPERATURE_MIN,
    TRANSLATION_COLOR_PRESETS as TRANSLATION_COLOR_PRESETS,
    TRANSLATION_STYLE_DEFAULT_LABEL as TRANSLATION_STYLE_DEFAULT_LABEL,
    TRANSLATION_STYLE_PRESETS as TRANSLATION_STYLE_PRESETS,
    VALID_CONTEXT_MODES as VALID_CONTEXT_MODES,
    VALID_EFFORTS as VALID_EFFORTS,
    EpubChapterInfo as EpubChapterInfo,
    RunConfig as RunConfig,
    _PROMPT_SECTIONS as _PROMPT_SECTIONS,
    _UNSET as _UNSET,
    _USER_TEMPLATE_PLACEHOLDERS as _USER_TEMPLATE_PLACEHOLDERS,
    _fallback_parse_prompt_arg as _fallback_parse_prompt_arg,
    _format_error_note as _format_error_note,
    _infer_provider_from_key as _infer_provider_from_key,
    active_env_key_name as active_env_key_name,
    available_context_modes as available_context_modes,
    available_provider_presets as available_provider_presets,
    checkpoint_path_for as checkpoint_path_for,
    clamp_parallel_workers as clamp_parallel_workers,
    clamp_test_num as clamp_test_num,
    clear_epub_chapters_cache as clear_epub_chapters_cache,
    compute_chapter_filter_args as compute_chapter_filter_args,
    context_mode_label as context_mode_label,
    engine_capabilities as engine_capabilities,
    engine_to_api_format as engine_to_api_format,
    format_chapter_filter_badge as format_chapter_filter_badge,
    format_queue_item as format_queue_item,
    format_queue_summary as format_queue_summary,
    get_cached_epub_chapters as get_cached_epub_chapters,
    inspect_epub_chapters as inspect_epub_chapters,
    is_epub_path as is_epub_path,
    is_local_api_base as is_local_api_base,
    normalize_context_mode as normalize_context_mode,
    normalize_source_lang as normalize_source_lang,
    parse_stop_status as parse_stop_status,
    pdf_epub_item_settings as pdf_epub_item_settings,
    pdf_epub_label as pdf_epub_label,
    queue_item_label as queue_item_label,
    resolve_context_mode_for_engine as resolve_context_mode_for_engine,
    resolve_plan_preview_target as resolve_plan_preview_target,
    resolve_prompt_arg as resolve_prompt_arg,
    resolve_selected_chapters as resolve_selected_chapters,
    runnable_statuses as runnable_statuses,
    validate_advanced_inputs as validate_advanced_inputs,
    validate_api_base_url as validate_api_base_url,
    validate_glossary_file as validate_glossary_file,
    validate_html_tag_csv as validate_html_tag_csv,
    validate_parallel_workers as validate_parallel_workers,
    validate_prompt_input as validate_prompt_input,
    validate_proxy_url as validate_proxy_url,
    validate_quality_inputs as validate_quality_inputs,
    validate_source_lang as validate_source_lang,
    validate_temperature as validate_temperature,
    validate_translation_color as validate_translation_color,
    validate_translation_style as validate_translation_style,
)

ERROR_LOG = os.path.join(BASE_DIR, "gui_error.log")
_DEFAULT_INSPECT_EPUB_CHAPTERS = inspect_epub_chapters

CONFIG_FILE = os.path.join(BASE_DIR, ".gui_config.txt")
KEYS_FILE = os.path.join(BASE_DIR, ".gui_keys.json")
DIR_CONFIG_FILE = os.path.join(BASE_DIR, ".gui_last_dir.txt")
QUEUE_FILE = os.path.join(BASE_DIR, ".gui_queue.json")
COMPLETED_FILE = os.path.join(BASE_DIR, ".gui_completed.json")
PREFS_FILE = os.path.join(BASE_DIR, ".gui_prefs.json")

CLOSE_WAIT_TIMEOUT_S = 5.0


def find_python():
    return _gui_commands.find_python(base_dir=BASE_DIR)


VENV_PYTHON = find_python()


def load_saved_key(filepath=None):
    return _gui_state.load_saved_key(filepath=filepath or CONFIG_FILE)


def save_saved_keys(keys, filepath=None, error_callback=None):
    return _gui_state.save_saved_keys(
        keys,
        filepath=filepath or KEYS_FILE,
        error_callback=error_callback,
        error_log_path=ERROR_LOG,
    )


def load_saved_keys(
    filepath=None, legacy_filepath=None, default_provider="gemini", error_callback=None
):
    return _gui_state.load_saved_keys(
        filepath=filepath or KEYS_FILE,
        legacy_filepath=CONFIG_FILE if legacy_filepath is None else legacy_filepath,
        default_provider=default_provider,
        error_callback=error_callback,
        error_log_path=ERROR_LOG,
    )


def load_saved_dir(filepath=None):
    return _gui_state.load_saved_dir(
        filepath=filepath or DIR_CONFIG_FILE, base_dir=BASE_DIR
    )


def save_last_dir(directory, filepath=None, error_callback=None):
    return _gui_state.save_last_dir(
        directory,
        filepath=filepath or DIR_CONFIG_FILE,
        error_callback=error_callback,
        error_log_path=ERROR_LOG,
    )


def load_saved_prefs(filepath=None):
    return _gui_state.load_saved_prefs(filepath=filepath or PREFS_FILE)


def save_prefs(prefs, filepath=None, error_callback=None):
    return _gui_state.save_prefs(
        prefs,
        filepath=filepath or PREFS_FILE,
        error_callback=error_callback,
        error_log_path=ERROR_LOG,
    )


def load_saved_queue(filepath=None):
    return _gui_state.load_saved_queue(filepath=filepath or QUEUE_FILE)


def save_queue_state(items, filepath=None, error_callback=None):
    return _gui_state.save_queue_state(
        items,
        filepath=filepath or QUEUE_FILE,
        error_callback=error_callback,
        error_log_path=ERROR_LOG,
    )


def load_saved_completed(filepath=None):
    return _gui_state.load_saved_completed(filepath=filepath or COMPLETED_FILE)


def save_completed_state(items, filepath=None, error_callback=None):
    return _gui_state.save_completed_state(
        items,
        filepath=filepath or COMPLETED_FILE,
        error_callback=error_callback,
        error_log_path=ERROR_LOG,
    )


def parse_progress_percent(line):
    return _gui_state.parse_progress_percent(line)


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
    model=None,
    effort=None,
    optimize_batches=True,
    parallel_workers=None,
    test_num=None,
    glossary_path=None,
    glossary_auto=False,
    prompt_arg=None,
    batch_api=False,
    api_base=None,
    proxy=None,
    provider=None,
    translation_color=None,
    translation_style=None,
    only_filelist=None,
    exclude_filelist=None,
    translate_tags=None,
    exclude_translate_tags=None,
    context_mode=None,
    source_lang=None,
    temperature=None,
):
    return _gui_commands.build_translate_command(
        python_exe,
        book_path,
        engine,
        lang,
        api_key=api_key,
        test_mode=test_mode,
        single_mode=single_mode,
        has_checkpoint=has_checkpoint,
        resume_wanted=resume_wanted,
        model=model,
        effort=effort,
        optimize_batches=optimize_batches,
        parallel_workers=parallel_workers,
        test_num=test_num,
        glossary_path=glossary_path,
        glossary_auto=glossary_auto,
        prompt_arg=prompt_arg,
        batch_api=batch_api,
        api_base=api_base,
        proxy=proxy,
        provider=provider,
        translation_color=translation_color,
        translation_style=translation_style,
        only_filelist=only_filelist,
        exclude_filelist=exclude_filelist,
        translate_tags=translate_tags,
        exclude_translate_tags=exclude_translate_tags,
        context_mode=context_mode,
        source_lang=source_lang,
        temperature=temperature,
        base_dir=BASE_DIR,
    )


def build_plan_dry_run_command(
    python_exe,
    book_path,
    engine="",
    lang="pt-br",
    model=None,
    prompt_arg=None,
    batch_api=False,
    optimize_batches=True,
    only_filelist=None,
    exclude_filelist=None,
    translate_tags=None,
    exclude_translate_tags=None,
    context_mode=None,
    source_lang=None,
    accumulated_num=None,
    max_batch_units=None,
    poetry_group_size=None,
):
    return _gui_commands.build_plan_dry_run_command(
        python_exe,
        book_path,
        engine=engine,
        lang=lang,
        model=model,
        prompt_arg=prompt_arg,
        batch_api=batch_api,
        optimize_batches=optimize_batches,
        only_filelist=only_filelist,
        exclude_filelist=exclude_filelist,
        translate_tags=translate_tags,
        exclude_translate_tags=exclude_translate_tags,
        context_mode=context_mode,
        source_lang=source_lang,
        accumulated_num=accumulated_num,
        max_batch_units=max_batch_units,
        poetry_group_size=poetry_group_size,
        base_dir=BASE_DIR,
    )


def build_pdf_epub_translate_command(
    python_exe,
    book_path,
    engine,
    lang,
    settings,
    api_key=None,
    model=None,
    effort=None,
    glossary_path=None,
    glossary_auto=False,
    prompt_arg=None,
    batch_api=False,
    api_base=None,
    proxy=None,
    provider=None,
    translation_color=None,
    translation_style=None,
    source_lang=None,
    temperature=None,
):
    return _gui_commands.build_pdf_epub_translate_command(
        python_exe,
        book_path,
        engine,
        lang,
        settings,
        api_key=api_key,
        model=model,
        effort=effort,
        glossary_path=glossary_path,
        glossary_auto=glossary_auto,
        prompt_arg=prompt_arg,
        batch_api=batch_api,
        api_base=api_base,
        proxy=proxy,
        provider=provider,
        translation_color=translation_color,
        translation_style=translation_style,
        source_lang=source_lang,
        temperature=temperature,
        base_dir=BASE_DIR,
    )


def build_retranslate_command(
    python_exe,
    book_path,
    translated_epub_path,
    chapter_file="",
    start_str="",
    end_str="",
    engine="",
    lang="pt-br",
    api_key=None,
    model=None,
    effort=None,
    glossary_path=None,
    glossary_auto=False,
    prompt_arg=None,
    api_base=None,
    proxy=None,
    provider=None,
    translation_color=None,
    translation_style=None,
    context_mode=None,
    batch_api=False,
    test_mode=False,
    test_num=None,
    has_checkpoint=False,
    resume_wanted=False,
):
    return _gui_commands.build_retranslate_command(
        python_exe,
        book_path,
        translated_epub_path,
        chapter_file=chapter_file,
        start_str=start_str,
        end_str=end_str,
        engine=engine,
        lang=lang,
        api_key=api_key,
        model=model,
        effort=effort,
        glossary_path=glossary_path,
        glossary_auto=glossary_auto,
        prompt_arg=prompt_arg,
        api_base=api_base,
        proxy=proxy,
        provider=provider,
        translation_color=translation_color,
        translation_style=translation_style,
        context_mode=context_mode,
        batch_api=batch_api,
        test_mode=test_mode,
        test_num=test_num,
        has_checkpoint=has_checkpoint,
        resume_wanted=resume_wanted,
        base_dir=BASE_DIR,
    )


def _terminate_process(proc):
    return _gui_commands._terminate_process(proc)


def _invoke_pdf_preflight(python_exe, parser, *, cancel_event=None, on_process=None):
    return _gui_commands._invoke_pdf_preflight(
        run_pdf_preflight,
        python_exe,
        parser,
        cancel_event=cancel_event,
        on_process=on_process,
    )


def run_pdf_preflight(
    python_exe,
    parser,
    runner=None,
    *,
    cancel_event=None,
    on_process=None,
    timeout=120,
):
    return _gui_commands.run_pdf_preflight(
        python_exe,
        parser,
        runner=runner,
        cancel_event=cancel_event,
        on_process=on_process,
        timeout=timeout,
        base_dir=BASE_DIR,
    )


def get_artifacts_to_cleanup(book_path, translated_path):
    return _gui_commands.get_artifacts_to_cleanup(
        book_path, translated_path, base_dir=BASE_DIR
    )


def get_gdrive_folder_id():
    return _gui_commands.get_gdrive_folder_id(default_folder_id=GDRIVE_FOLDER_ID)


def upload_to_gdrive(
    file_path,
    folder_id=None,
    log_callback=None,
    timeout=GDRIVE_UPLOAD_TIMEOUT,
):
    return _gui_commands.upload_to_gdrive(
        file_path,
        folder_id=folder_id,
        log_callback=log_callback,
        timeout=timeout,
        get_folder_id_fn=get_gdrive_folder_id,
        find_cmd_fn=find_gdrive_cmd,
    )


def cleanup_translation_artifacts(book_path, translated_path, log_callback=None):
    return _gui_commands.cleanup_translation_artifacts(
        book_path,
        translated_path,
        log_callback=log_callback,
        base_dir=BASE_DIR,
        get_artifacts_fn=get_artifacts_to_cleanup,
    )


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
        try:
            self.style.configure(
                "Green.Horizontal.TProgressbar",
                background="#2e7d32",
                troughcolor="#e1e2e4",
            )
        except Exception:
            pass

        self.log_queue = queue.Queue()
        self.running_proc = None
        self.stop_requested = False
        self.pause_requested = False
        self.queue_running = False
        self.queue_checking = False
        self.sample_running = False
        self._sample_cancel_event = None
        self._sample_preflight_proc = None
        self._sample_token = 0
        self.plan_preview_running = False
        self.chapter_picker_loading = False
        self._closing = False
        self.retranslate_running = False
        self.gdrive_uploading = False
        self._controls_locked = False
        self._pdf_epub_dialog = None
        self._plan_preview_dialog = None
        self._retranslate_dialog = None
        self._active_run_config = None
        self.paused = False
        # Cada item: {"path": str, "status": str, "percent": int|None}
        self.book_queue = load_saved_queue()
        self.completed_books = load_saved_completed()
        self.last_dir = load_saved_dir()

        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self._drain_after_id = None
        self._sash_initialized = False
        self._log_min_height = 120
        self._upper_min_height = 180

        self.create_widgets()
        self._refresh_queue_view()
        self._refresh_completed_view()
        self._update_run_button_label()
        self._drain_after_id = self.after(100, self._drain_log_queue)
        self.log(f"Python usado para traduzir: {VENV_PYTHON}\n")

    def _bind_dynamic_wrap(self, container, label, padding=16, min_wrap=120):
        def _update_wrap(event):
            width = max(min_wrap, event.width - padding)
            if int(label.cget("wraplength") or 0) != width:
                label.configure(wraplength=width)

        container.bind("<Configure>", _update_wrap, add="+")

    def _is_descendant(self, widget, ancestor):
        current = widget
        while current is not None:
            if current == ancestor:
                return True
            current = getattr(current, "master", None)
        return False

    def _on_upper_mousewheel(self, event):
        widget = getattr(event, "widget", None)
        if widget in (
            getattr(self, "queue_listbox", None),
            getattr(self, "completed_listbox", None),
            getattr(self, "log_text", None),
        ):
            return
        if not self._is_descendant(widget, self.upper_container):
            return
        if not hasattr(self, "upper_canvas"):
            return
        bbox = self.upper_canvas.bbox("all")
        if not bbox or bbox[3] <= self.upper_canvas.winfo_height():
            return
        if getattr(event, "num", None) == 4:
            delta = -1
        elif getattr(event, "num", None) == 5:
            delta = 1
        else:
            delta = -1 if event.delta > 0 else 1
        self.upper_canvas.yview_scroll(delta, "units")

    def _on_upper_focus_in(self, event=None):
        widget = getattr(event, "widget", None)
        if not isinstance(widget, tk.Misc):
            return
        upper_canvas = getattr(self, "upper_canvas", None)
        upper_frame = getattr(self, "upper_frame", None)
        if upper_canvas is None or upper_frame is None or widget == upper_frame:
            return
        if not self._is_descendant(widget, upper_frame):
            return
        try:
            bbox = upper_canvas.bbox("all")
            if not bbox:
                return
            total_h = bbox[3] - bbox[1]
            canvas_h = upper_canvas.winfo_height()
            if total_h <= canvas_h or canvas_h <= 1 or total_h <= 1:
                return
            widget_top = widget.winfo_rooty() - upper_frame.winfo_rooty()
            widget_h = widget.winfo_height() or widget.winfo_reqheight()
            widget_bottom = widget_top + widget_h
            y0, y1 = upper_canvas.yview()
            view_top = y0 * total_h
            view_bottom = y1 * total_h
            pad = 12
            if widget_top - pad < view_top:
                target_top = max(0.0, widget_top - pad)
                upper_canvas.yview_moveto(target_top / total_h)
            elif widget_bottom + pad > view_bottom:
                target_top = max(
                    0.0, min(total_h - canvas_h, widget_bottom + pad - canvas_h)
                )
                upper_canvas.yview_moveto(target_top / total_h)
        except tk.TclError:
            pass

    def _clamp_sash(self, event=None):
        if not hasattr(self, "paned") or len(self.paned.panes()) < 2:
            return
        total_h = self.paned.winfo_height()
        if total_h <= 1:
            return
        sash_pad = 8
        min_upper = min(
            self._upper_min_height,
            max(80, total_h - self._log_min_height - sash_pad),
        )
        max_sash = max(min_upper, total_h - self._log_min_height - sash_pad)
        try:
            if not self._sash_initialized:
                preferred_log = max(150, int(total_h * 0.28))
                target = max(
                    min_upper, min(max_sash, total_h - preferred_log - sash_pad)
                )
                self.paned.sashpos(0, target)
                self._sash_initialized = True
                return
            current = self.paned.sashpos(0)
            clamped = max(min_upper, min(max_sash, current))
            if clamped != current:
                self.paned.sashpos(0, clamped)
        except tk.TclError:
            pass

    def _is_log_at_bottom(self):
        log_text = getattr(self, "log_text", None)
        if log_text is None or not hasattr(log_text, "yview"):
            return True
        try:
            _, y1 = log_text.yview()
            return y1 >= 0.99
        except (tk.TclError, ValueError, TypeError):
            return True

    def _on_log_autoscroll_toggle(self):
        autoscroll_var = getattr(self, "log_autoscroll_var", None)
        if autoscroll_var is not None and autoscroll_var.get():
            log_text = getattr(self, "log_text", None)
            if log_text is not None:
                log_text.see(tk.END)

    def scroll_log_to_bottom(self):
        autoscroll_var = getattr(self, "log_autoscroll_var", None)
        if autoscroll_var is not None:
            autoscroll_var.set(True)
        log_text = getattr(self, "log_text", None)
        if log_text is not None:
            log_text.see(tk.END)

    def _append_log_text(self, text):
        if not text:
            return
        autoscroll_var = getattr(self, "log_autoscroll_var", None)
        autoscroll_enabled = (
            bool(autoscroll_var.get()) if autoscroll_var is not None else True
        )
        should_scroll = autoscroll_enabled and self._is_log_at_bottom()
        self.log_text.configure(state=tk.NORMAL)
        try:
            self.log_text.insert(tk.END, text)
            total_lines = int(self.log_text.index("end-1c").split(".")[0])
            if total_lines > 1500:
                self.log_text.delete("1.0", f"{total_lines - 1200}.0")
            if should_scroll:
                self.log_text.see(tk.END)
        finally:
            self.log_text.configure(state=tk.DISABLED)

    def clear_log(self):
        self.log_text.configure(state=tk.NORMAL)
        try:
            self.log_text.delete("1.0", tk.END)
        finally:
            self.log_text.configure(state=tk.DISABLED)

    def copy_log(self):
        content = self.log_text.get("1.0", "end-1c")
        self.clipboard_clear()
        if content:
            self.clipboard_append(content)
        self.update_idletasks()

    def create_widgets(self):
        main_frame = ttk.Frame(self, padding="10 10 10 10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        self.paned = ttk.PanedWindow(main_frame, orient=tk.VERTICAL)
        self.paned.pack(fill=tk.BOTH, expand=True)

        # Painel superior com rolagem vertical para caber em 700x580 e 150% DPI
        self.upper_container = ttk.Frame(self.paned)
        upper_scroll_area = ttk.Frame(self.upper_container)
        upper_scroll_area.pack(fill=tk.BOTH, expand=True)

        canvas_bg = self.style.lookup("TFrame", "background") or self.cget("bg")
        self.upper_canvas = tk.Canvas(
            upper_scroll_area,
            highlightthickness=0,
            borderwidth=0,
            bg=canvas_bg,
            height=320,
        )
        self.upper_scrollbar = ttk.Scrollbar(
            upper_scroll_area,
            orient=tk.VERTICAL,
            command=self.upper_canvas.yview,
        )
        self.upper_canvas.configure(yscrollcommand=self.upper_scrollbar.set)
        self.upper_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.upper_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.upper_frame = ttk.Frame(self.upper_canvas, padding="0 0 6 4")
        self._upper_window_id = self.upper_canvas.create_window(
            (0, 0), window=self.upper_frame, anchor="nw"
        )

        def _on_upper_frame_configure(_event):
            self.upper_canvas.configure(scrollregion=self.upper_canvas.bbox("all"))

        def _on_upper_canvas_configure(event):
            self.upper_canvas.itemconfigure(self._upper_window_id, width=event.width)

        self.upper_frame.bind("<Configure>", _on_upper_frame_configure, add="+")
        self.upper_canvas.bind("<Configure>", _on_upper_canvas_configure, add="+")
        self.bind("<FocusIn>", self._on_upper_focus_in, add="+")
        self.bind("<MouseWheel>", self._on_upper_mousewheel, add="+")
        self.bind("<Button-4>", self._on_upper_mousewheel, add="+")
        self.bind("<Button-5>", self._on_upper_mousewheel, add="+")

        # Abas: Fila de Tradu\u00e7\u00e3o e Livros Conclu\u00eddos
        self.notebook = ttk.Notebook(self.upper_frame)
        self.notebook.pack(fill=tk.X, pady=(0, 8))

        # Aba 1: Fila de Tradu\u00e7\u00e3o
        self.tab_queue = ttk.Frame(self.notebook, padding="8")
        self.notebook.add(
            self.tab_queue, text=" \U0001f4d6 Fila de Tradu\u00e7\u00e3o "
        )

        list_row = ttk.Frame(self.tab_queue)
        list_row.pack(fill=tk.X)

        self.queue_listbox = tk.Listbox(
            list_row, height=5, font=("Consolas", 9), selectmode=tk.EXTENDED
        )
        queue_scroll = ttk.Scrollbar(
            list_row, orient=tk.VERTICAL, command=self.queue_listbox.yview
        )
        self.queue_listbox.configure(yscrollcommand=queue_scroll.set)
        queue_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.queue_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.queue_listbox.bind(
            "<<ListboxSelect>>", lambda _e: self._sync_queue_toolbar_state()
        )
        self.queue_listbox.bind("<Double-Button-1>", self._on_queue_item_activate)
        self.queue_listbox.bind("<Return>", self._on_queue_item_activate)
        self.queue_listbox.bind(
            "<Delete>", lambda _e: (self.remove_selected(), "break")[1]
        )
        self.queue_listbox.bind("<Alt-Up>", lambda _e: (self.move_up(), "break")[1])
        self.queue_listbox.bind("<Alt-Down>", lambda _e: (self.move_down(), "break")[1])

        queue_btns = ttk.Frame(self.tab_queue)
        queue_btns.pack(fill=tk.X, pady=(6, 0))
        self.queue_btns = queue_btns
        for col in range(3):
            queue_btns.columnconfigure(col, weight=1, uniform="queue_btns")

        self.btn_add_files = ttk.Button(
            queue_btns, text="+ Adicionar Livros...", command=self.add_files
        )
        self.btn_add_files.grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=(0, 4))
        self.btn_remove_selected = ttk.Button(
            queue_btns, text="Remover Selecionado(s)", command=self.remove_selected
        )
        self.btn_remove_selected.grid(row=0, column=1, sticky="ew", padx=2, pady=(0, 4))
        self.btn_clear_queue = ttk.Button(
            queue_btns, text="Limpar Fila", command=self.clear_queue
        )
        self.btn_clear_queue.grid(
            row=0, column=2, sticky="ew", padx=(4, 0), pady=(0, 4)
        )
        self.btn_pdf_epub = ttk.Button(
            queue_btns, text="Transformar em EPUB...", command=self.open_pdf_epub_dialog
        )
        self.btn_pdf_epub.grid(row=1, column=0, sticky="ew", padx=(0, 4))
        self.btn_move_up = ttk.Button(
            queue_btns, text="\u25b2 Subir", command=self.move_up
        )
        self.btn_move_up.grid(row=1, column=1, sticky="ew", padx=2)
        self.btn_move_down = ttk.Button(
            queue_btns, text="\u25bc Descer", command=self.move_down
        )
        self.btn_move_down.grid(row=1, column=2, sticky="ew", padx=(4, 0))
        self._queue_action_buttons = [
            self.btn_add_files,
            self.btn_remove_selected,
            self.btn_clear_queue,
            self.btn_pdf_epub,
            self.btn_move_up,
            self.btn_move_down,
        ]

        self.queue_summary_lbl = ttk.Label(
            self.tab_queue, text="Fila vazia.", foreground=MUTED_TEXT_COLOR
        )
        self.queue_summary_lbl.pack(anchor=tk.W, pady=(6, 0))

        # Aba 2: Livros Conclu\u00eddos
        self.tab_completed = ttk.Frame(self.notebook, padding="8")
        self.notebook.add(self.tab_completed, text=" \u2705 Livros Conclu\u00eddos ")

        comp_row = ttk.Frame(self.tab_completed)
        comp_row.pack(fill=tk.X)

        self.completed_listbox = tk.Listbox(
            comp_row, height=5, font=("Consolas", 9), selectmode=tk.SINGLE
        )
        comp_scroll = ttk.Scrollbar(
            comp_row, orient=tk.VERTICAL, command=self.completed_listbox.yview
        )
        self.completed_listbox.configure(yscrollcommand=comp_scroll.set)
        comp_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.completed_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.completed_listbox.bind(
            "<<ListboxSelect>>", lambda _e: self._sync_completed_toolbar_state()
        )
        self.completed_listbox.bind(
            "<Double-Button-1>", lambda _e: (self.open_completed_file(), "break")[1]
        )
        self.completed_listbox.bind(
            "<Return>", lambda _e: (self.open_completed_file(), "break")[1]
        )
        self.completed_listbox.bind(
            "<Delete>", lambda _e: (self.remove_completed_selected(), "break")[1]
        )

        comp_btns = ttk.Frame(self.tab_completed)
        comp_btns.pack(fill=tk.X, pady=(6, 0))
        self.comp_btns = comp_btns
        for col in range(3):
            comp_btns.columnconfigure(col, weight=1, uniform="comp_btns")

        self.btn_open_completed_folder = ttk.Button(
            comp_btns, text="\U0001f4c1 Abrir Pasta", command=self.open_completed_folder
        )
        self.btn_open_completed_folder.grid(
            row=0, column=0, sticky="ew", padx=(0, 4), pady=(0, 4)
        )
        self.btn_open_completed_file = ttk.Button(
            comp_btns, text="\U0001f4d6 Abrir Arquivo", command=self.open_completed_file
        )
        self.btn_open_completed_file.grid(
            row=0, column=1, sticky="ew", padx=2, pady=(0, 4)
        )
        self.btn_gdrive_upload = ttk.Button(
            comp_btns,
            text="\u2601\ufe0f Enviar para Google Drive",
            command=self.upload_selected_completed_to_gdrive,
        )
        self.btn_gdrive_upload.grid(
            row=0, column=2, sticky="ew", padx=(4, 0), pady=(0, 4)
        )
        self.btn_deliver_completed = ttk.Button(
            comp_btns,
            text="Entregar em pasta...",
            command=self.deliver_selected_completed,
        )
        self.btn_deliver_completed.grid(row=1, column=0, sticky="ew", padx=(0, 4))
        self.btn_remove_completed = ttk.Button(
            comp_btns,
            text="Remover do Hist\u00f3rico",
            command=self.remove_completed_selected,
        )
        self.btn_remove_completed.grid(row=1, column=1, sticky="ew", padx=2)
        self.btn_clear_completed = ttk.Button(
            comp_btns, text="Limpar Hist\u00f3rico", command=self.clear_completed
        )
        self.btn_clear_completed.grid(row=1, column=2, sticky="ew", padx=(4, 0))
        self._completed_action_buttons = [
            self.btn_open_completed_folder,
            self.btn_open_completed_file,
            self.btn_gdrive_upload,
            self.btn_deliver_completed,
            self.btn_remove_completed,
            self.btn_clear_completed,
        ]

        self.completed_summary_lbl = ttk.Label(
            self.tab_completed,
            text="Nenhum livro conclu\u00eddo ainda.",
            foreground=MUTED_TEXT_COLOR,
        )
        self.completed_summary_lbl.pack(anchor=tk.W, pady=(6, 0))

        # Options Frame (grade compacta de duas colunas)
        opts_frame = ttk.LabelFrame(
            self.upper_frame,
            text="Configura\u00e7\u00f5es de Tradu\u00e7\u00e3o (aplicadas a toda a fila)",
            padding="8",
        )
        opts_frame.pack(fill=tk.X, pady=(0, 8))
        self.opts_frame = opts_frame
        opts_frame.columnconfigure(0, weight=1, uniform="opts")
        opts_frame.columnconfigure(1, weight=1, uniform="opts")

        self._loading_prefs = True
        self._swapping_key = False
        self._key_visible = False
        self._active_key_provider = None
        saved_prefs = load_saved_prefs()
        saved_engine = saved_prefs["engine"]
        if saved_engine not in ENGINE_MODELS:
            saved_engine = DEFAULT_GUI_PREFS["engine"]
        self._provider_keys = load_saved_keys(
            default_provider=engine_to_api_format(saved_engine) or "gemini"
        )

        # Linha 0: Ferramenta de IA (esquerda) e Chave de API (direita)
        row1 = ttk.Frame(opts_frame)
        row1.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 6))
        ttk.Label(row1, text="Ferramenta de IA:").pack(anchor=tk.W)
        self.engine_var = tk.StringVar(value=saved_engine)
        self.engine_combo = ttk.Combobox(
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
            width=28,
        )
        self.engine_combo.pack(fill=tk.X, pady=(2, 0))
        self.engine_combo.bind("<<ComboboxSelected>>", self.on_engine_change)

        self.key_frame = ttk.Frame(opts_frame)
        self.key_frame.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 6))
        ttk.Label(self.key_frame, text="Chave de API (Key):").pack(anchor=tk.W)
        key_input_row = ttk.Frame(self.key_frame)
        key_input_row.pack(fill=tk.X, pady=(2, 0))
        self.key_var = tk.StringVar(value="")
        self.key_entry = ttk.Entry(
            key_input_row, textvariable=self.key_var, show="*", width=18
        )
        self.key_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_toggle_key = ttk.Button(
            key_input_row, text="Mostrar", command=self._toggle_key_visibility
        )
        self.btn_toggle_key.pack(side=tk.LEFT, padx=(4, 0))
        self.key_status_lbl = ttk.Label(
            self.key_frame,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=260,
            justify=tk.LEFT,
        )
        self.key_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(self.key_frame, self.key_status_lbl)
        self.key_var.trace_add("write", self._on_key_var_change)

        # Linha 1: Modelo de IA (esquerda) e Idioma de Destino (direita)
        self.model_frame = ttk.Frame(opts_frame)
        self.model_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(0, 6))
        ttk.Label(self.model_frame, text="Modelo de IA:").pack(anchor=tk.W)
        initial_models = ENGINE_MODELS.get(saved_engine, [])
        initial_model = saved_prefs["model"] or (
            initial_models[0] if initial_models else ""
        )
        self.model_var = tk.StringVar(value=initial_model)
        self.model_combo = ttk.Combobox(
            self.model_frame,
            textvariable=self.model_var,
            values=initial_models,
            width=28,
        )
        self.model_combo.pack(fill=tk.X, pady=(2, 0))
        self.model_var.trace_add("write", self._on_pref_var_change)

        row3 = ttk.Frame(opts_frame)
        row3.grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=(0, 6))
        ttk.Label(row3, text="Idioma de Destino:").pack(anchor=tk.W)
        self.lang_var = tk.StringVar(value=saved_prefs["lang"])
        self.lang_entry = ttk.Entry(row3, textvariable=self.lang_var, width=18)
        self.lang_entry.pack(fill=tk.X, pady=(2, 0))
        self.lang_var.trace_add("write", self._on_pref_var_change)
        self.lang_hint_lbl = ttk.Label(
            row3,
            text="(ex: pt-br, Portuguese, en, es, fr)",
            foreground=MUTED_TEXT_COLOR,
            wraplength=260,
            justify=tk.LEFT,
        )
        self.lang_hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(row3, self.lang_hint_lbl)

        # Linha 2: Esforco (esquerda) e Entregar EPUB de PDF em (direita)
        self.effort_frame = ttk.Frame(opts_frame)
        self.effort_frame.grid(row=2, column=0, sticky="nsew", padx=(0, 8), pady=(0, 6))
        ttk.Label(self.effort_frame, text="Esforço (Reasoning):").pack(anchor=tk.W)
        self.effort_var = tk.StringVar(value=saved_prefs["effort"])
        self.effort_combo = ttk.Combobox(
            self.effort_frame,
            textvariable=self.effort_var,
            values=list(VALID_EFFORTS),
            state="readonly",
            width=22,
        )
        self.effort_combo.pack(fill=tk.X, pady=(2, 0))
        self.effort_var.trace_add("write", self._on_pref_var_change)
        self.effort_hint_lbl = ttk.Label(
            self.effort_frame,
            text="(medium = equilibrado, low/none = rápido, high/max = profundo)",
            foreground=MUTED_TEXT_COLOR,
            wraplength=260,
            justify=tk.LEFT,
        )
        self.effort_hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(self.effort_frame, self.effort_hint_lbl)

        row9 = ttk.Frame(opts_frame)
        row9.grid(row=2, column=1, sticky="nsew", padx=(8, 0), pady=(0, 6))
        ttk.Label(row9, text="Entregar EPUB de PDF em:").pack(anchor=tk.W)
        deliver_input_row = ttk.Frame(row9)
        deliver_input_row.pack(fill=tk.X, pady=(2, 0))
        self.deliver_dir = tk.StringVar(value=saved_prefs["deliver_dir"])
        self.deliver_entry = ttk.Entry(
            deliver_input_row, textvariable=self.deliver_dir, width=18
        )
        self.deliver_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.deliver_dir.trace_add("write", self._on_pref_var_change)
        self.btn_deliver_dir = ttk.Button(
            deliver_input_row, text="Escolher...", command=self._choose_deliver_dir
        )
        self.btn_deliver_dir.pack(side=tk.LEFT, padx=(4, 0))
        self.deliver_hint_lbl = ttk.Label(
            row9,
            text="(opcional; copia segura, sem upload)",
            foreground=MUTED_TEXT_COLOR,
            wraplength=260,
            justify=tk.LEFT,
        )
        self.deliver_hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(row9, self.deliver_hint_lbl)

        # Secao compacta "Qualidade e Previa" (glossario, prompt, amostra e batch-api)
        ttk.Separator(opts_frame, orient=tk.HORIZONTAL).grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=(2, 6)
        )

        quality_frame = ttk.Frame(opts_frame)
        quality_frame.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        self.quality_frame = quality_frame
        quality_frame.columnconfigure(0, weight=1, uniform="quality")
        quality_frame.columnconfigure(1, weight=1, uniform="quality")

        ttk.Label(
            quality_frame,
            text="Qualidade e Pr\u00e9via",
            font=("Segoe UI", 9, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))

        # Coluna esquerda: Glossario + Auto-glossario + Anthropic Batch API
        glossary_col = ttk.Frame(quality_frame)
        glossary_col.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        ttk.Label(glossary_col, text="Gloss\u00e1rio (--glossary):").pack(anchor=tk.W)
        self.glossary_path_var = tk.StringVar(value=saved_prefs["glossary_path"])
        self.glossary_entry = ttk.Entry(
            glossary_col, textvariable=self.glossary_path_var, width=10
        )
        self.glossary_entry.pack(fill=tk.X, pady=(2, 0))
        glossary_btn_row = ttk.Frame(glossary_col)
        glossary_btn_row.pack(fill=tk.X, pady=(3, 0))
        self.btn_glossary_browse = ttk.Button(
            glossary_btn_row,
            text="Escolher...",
            command=self._choose_glossary_file,
        )
        self.btn_glossary_browse.pack(side=tk.LEFT)
        self.btn_glossary_edit = ttk.Button(
            glossary_btn_row,
            text="Editar...",
            command=self._edit_glossary_dialog,
        )
        self.btn_glossary_edit.pack(side=tk.LEFT, padx=(4, 0))
        self.btn_glossary_clear = ttk.Button(
            glossary_btn_row,
            text="Limpar",
            command=self._clear_glossary_file,
        )
        self.btn_glossary_clear.pack(side=tk.LEFT, padx=(4, 0))

        self.glossary_status_lbl = ttk.Label(
            glossary_col,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=260,
            justify=tk.LEFT,
        )
        self.glossary_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(glossary_col, self.glossary_status_lbl)

        self.glossary_auto_var = tk.BooleanVar(value=saved_prefs["glossary_auto"])
        self.glossary_auto_chk = tk.Checkbutton(
            glossary_col,
            text="Auto-gloss\u00e1rio (--glossary-auto)",
            variable=self.glossary_auto_var,
            command=self._save_prefs,
            anchor="w",
            justify=tk.LEFT,
            wraplength=260,
            bg=canvas_bg,
            activebackground=canvas_bg,
            highlightthickness=1,
            highlightbackground=canvas_bg,
            highlightcolor="#0d631b",
            takefocus=True,
            bd=0,
        )
        self.glossary_auto_chk.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(
            glossary_col, self.glossary_auto_chk, padding=28, min_wrap=140
        )

        self.batch_api_var = tk.BooleanVar(value=saved_prefs["batch_api"])
        self.batch_api_chk = tk.Checkbutton(
            glossary_col,
            text="Anthropic Batch API (--batch-api, -50%)",
            variable=self.batch_api_var,
            command=self._on_batch_api_toggle,
            anchor="w",
            justify=tk.LEFT,
            wraplength=260,
            bg=canvas_bg,
            activebackground=canvas_bg,
            highlightthickness=1,
            highlightbackground=canvas_bg,
            highlightcolor="#0d631b",
            takefocus=True,
            bd=0,
        )
        self.batch_api_chk.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(
            glossary_col, self.batch_api_chk, padding=28, min_wrap=140
        )

        # Coluna direita: Prompt Personalizado + Amostra (paragrafos) + Contexto
        prompt_col = ttk.Frame(quality_frame)
        prompt_col.grid(row=1, column=1, sticky="nsew", padx=(8, 0))
        ttk.Label(prompt_col, text="Prompt Personalizado (--prompt):").pack(anchor=tk.W)
        initial_prompt = saved_prefs["prompt_arg"] or PROMPT_DEFAULT_LABEL
        self.prompt_var = tk.StringVar(value=initial_prompt)
        self.prompt_combo = ttk.Combobox(
            prompt_col,
            textvariable=self.prompt_var,
            values=list(PROMPT_PRESETS),
            width=10,
        )
        self.prompt_combo.pack(fill=tk.X, pady=(2, 0))
        prompt_btn_row = ttk.Frame(prompt_col)
        prompt_btn_row.pack(fill=tk.X, pady=(3, 0))
        self.btn_prompt_browse = ttk.Button(
            prompt_btn_row,
            text="Escolher...",
            command=self._choose_prompt_file,
        )
        self.btn_prompt_browse.pack(side=tk.LEFT)
        self.btn_prompt_edit = ttk.Button(
            prompt_btn_row,
            text="Editar...",
            command=self._edit_prompt_dialog,
        )
        self.btn_prompt_edit.pack(side=tk.LEFT, padx=(4, 0))
        self.btn_prompt_clear = ttk.Button(
            prompt_btn_row,
            text="Limpar",
            command=self._clear_prompt_file,
        )
        self.btn_prompt_clear.pack(side=tk.LEFT, padx=(4, 0))

        self.prompt_status_lbl = ttk.Label(
            prompt_col,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=260,
            justify=tk.LEFT,
        )
        self.prompt_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(prompt_col, self.prompt_status_lbl)

        sample_row = ttk.Frame(prompt_col)
        sample_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(sample_row, text="Amostra (par\u00e1grafos):").pack(side=tk.LEFT)
        self.sample_count_var = tk.StringVar(value=str(saved_prefs["test_num"]))
        self.sample_count_spin = ttk.Spinbox(
            sample_row,
            from_=SAMPLE_PARAGRAPHS_MIN,
            to=SAMPLE_PARAGRAPHS_MAX,
            textvariable=self.sample_count_var,
            width=5,
        )
        self.sample_count_spin.pack(side=tk.LEFT, padx=(6, 0))

        self._syncing_context_var = False
        initial_context_mode = normalize_context_mode(saved_prefs.get("context_mode"))
        self.context_mode_var = tk.StringVar(value=initial_context_mode)
        self.context_mode_label_var = tk.StringVar(
            value=context_mode_label(initial_context_mode)
        )
        context_row = ttk.Frame(prompt_col)
        context_row.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(context_row, text="Contexto (--use_context):").pack(anchor=tk.W)
        self.context_mode_combo = ttk.Combobox(
            context_row,
            textvariable=self.context_mode_label_var,
            values=[CONTEXT_MODE_LABELS[m] for m in VALID_CONTEXT_MODES],
            state="readonly",
            width=16,
        )
        self.context_mode_combo.pack(fill=tk.X, pady=(2, 0))
        self.context_mode_combo.bind(
            "<<ComboboxSelected>>", self._on_context_combo_selected
        )
        self.context_mode_var.trace_add("write", self._on_context_mode_var_change)

        # Selecao de capitulos EPUB (escopada ao livro EPUB selecionado na fila)
        self.only_filelist_var = tk.StringVar(value="")
        self.exclude_filelist_var = tk.StringVar(value="")
        self._chapter_filters = {}
        self._active_chapter_book = None
        self._chapter_picker_dialog = None

        chapter_row = ttk.Frame(quality_frame)
        chapter_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.btn_epub_chapters = ttk.Button(
            chapter_row,
            text="Cap\u00edtulos (EPUB)...",
            command=self.open_chapter_picker,
            state=tk.DISABLED,
        )
        self.btn_epub_chapters.pack(side=tk.LEFT)
        self.btn_epub_chapters_clear = ttk.Button(
            chapter_row,
            text="Limpar",
            command=self._clear_chapter_filter,
            state=tk.DISABLED,
        )
        self.btn_epub_chapters_clear.pack(side=tk.LEFT, padx=(4, 0))
        self.chapter_filter_badge_lbl = ttk.Label(
            chapter_row,
            text="Todos os cap\u00edtulos",
            foreground="#555555",
            font=("Segoe UI", 8),
        )
        self.chapter_filter_badge_lbl.pack(side=tk.LEFT, padx=(8, 0))
        self.btn_retranslate_epub = ttk.Button(
            chapter_row,
            text="Retraduzir EPUB...",
            command=self.open_retranslate_dialog,
        )
        self.btn_retranslate_epub.pack(side=tk.RIGHT)
        self._retranslate_tooltip = WidgetTooltip(
            self.btn_retranslate_epub,
            "Retraduzir um par\u00e1grafo ou trecho espec\u00edfico em um EPUB bil\u00edngue (--retranslate).",
        )
        self._chapter_picker_tooltip = WidgetTooltip(
            self.btn_epub_chapters,
            "Adicione um arquivo EPUB \u00e0 fila para selecionar cap\u00edtulos.",
        )

        self.quality_compat_lbl = ttk.Label(
            quality_frame,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=520,
            justify=tk.LEFT,
        )
        self.quality_compat_lbl.grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=(4, 0)
        )
        self._bind_dynamic_wrap(quality_frame, self.quality_compat_lbl)

        self.glossary_path_var.trace_add("write", self._on_glossary_var_change)
        self.prompt_var.trace_add("write", self._on_prompt_var_change)
        self.sample_count_var.trace_add("write", self._on_sample_count_change)

        # Separador e 5 checkboxes em grade de duas colunas
        ttk.Separator(opts_frame, orient=tk.HORIZONTAL).grid(
            row=5, column=0, columnspan=2, sticky="ew", pady=(4, 6)
        )

        checks_frame = ttk.Frame(opts_frame)
        checks_frame.grid(row=6, column=0, columnspan=2, sticky="ew")
        checks_frame.columnconfigure(0, weight=1, uniform="checks")
        checks_frame.columnconfigure(1, weight=1, uniform="checks")

        self.single_var = tk.BooleanVar(value=True)
        self.resume_var = tk.BooleanVar(value=True)
        self.continue_on_error_var = tk.BooleanVar(value=True)
        self.cleanup_var = tk.BooleanVar(value=False)
        self.gdrive_var = tk.BooleanVar(value=False)
        self.gdrive_folder_id_var = tk.StringVar(value="")

        self.single_var.set(saved_prefs["single_var"])
        self.resume_var.set(saved_prefs["resume_var"])
        self.continue_on_error_var.set(saved_prefs["continue_on_error_var"])
        self.cleanup_var.set(saved_prefs["cleanup_var"])
        self.gdrive_var.set(saved_prefs["gdrive_var"])
        self.gdrive_folder_id_var.set(saved_prefs["gdrive_folder_id"])
        self._cleanup_warning_shown = bool(saved_prefs["cleanup_var"])

        left_checks = ttk.Frame(checks_frame)
        left_checks.grid(row=0, column=0, sticky="nwes", padx=(0, 8))
        right_checks = ttk.Frame(checks_frame)
        right_checks.grid(row=0, column=1, sticky="nwes", padx=(8, 0))

        self._option_checkbuttons = []

        def _add_option_check(parent, var, label_text, command):
            chk = tk.Checkbutton(
                parent,
                text=label_text,
                variable=var,
                command=command,
                anchor="w",
                justify=tk.LEFT,
                wraplength=260,
                bg=canvas_bg,
                activebackground=canvas_bg,
                highlightthickness=1,
                highlightbackground=canvas_bg,
                highlightcolor="#0d631b",
                takefocus=True,
                bd=0,
            )
            chk.pack(anchor=tk.W, fill=tk.X, pady=(0, 3))
            self._bind_dynamic_wrap(parent, chk, padding=28, min_wrap=140)
            self._option_checkbuttons.append(chk)
            return chk

        _add_option_check(
            left_checks,
            self.single_var,
            "Apenas tradu\u00e7\u00e3o (n\u00e3o bil\u00edngue)",
            self._save_prefs,
        )
        _add_option_check(
            left_checks,
            self.continue_on_error_var,
            "Continuar a fila mesmo se um livro falhar",
            self._save_prefs,
        )
        _add_option_check(
            left_checks,
            self.resume_var,
            "Continuar de onde parou (--resume)",
            self._save_prefs,
        )

        _add_option_check(
            right_checks,
            self.gdrive_var,
            "Salvar automaticamente no Google Drive",
            self._save_prefs,
        )

        gdrive_folder_row = ttk.Frame(right_checks)
        gdrive_folder_row.pack(fill=tk.X, padx=(20, 0), pady=(0, 4))
        self.gdrive_folder_lbl = ttk.Label(
            gdrive_folder_row, text="Pasta Google Drive (ID):"
        )
        self.gdrive_folder_lbl.pack(side=tk.LEFT, padx=(0, 6))
        self.gdrive_folder_entry = ttk.Entry(
            gdrive_folder_row, textvariable=self.gdrive_folder_id_var, width=16
        )
        self.gdrive_folder_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.gdrive_folder_id_var.trace_add("write", self._on_gdrive_folder_id_change)

        _add_option_check(
            right_checks,
            self.cleanup_var,
            "Apagar livro original e arquivos tempor\u00e1rios ao concluir (permanente)",
            self._on_cleanup_toggle,
        )

        # Secao recolhivel: Avancado (Endpoint personalizado e Estilo Bilingue)
        ttk.Separator(opts_frame, orient=tk.HORIZONTAL).grid(
            row=7, column=0, columnspan=2, sticky="ew", pady=(6, 4)
        )

        self._advanced_expanded = False
        self.advanced_header_frame = ttk.Frame(opts_frame)
        self.advanced_header_frame.grid(
            row=8, column=0, columnspan=2, sticky="ew", pady=(0, 2)
        )
        self.btn_toggle_advanced = ttk.Button(
            self.advanced_header_frame,
            text="\u25b6 Avan\u00e7ado: Endpoint e Estilo Bil\u00edngue",
            command=self.toggle_advanced_panel,
        )
        self.btn_toggle_advanced.pack(side=tk.LEFT)
        self.advanced_summary_lbl = ttk.Label(
            self.advanced_header_frame,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=300,
            justify=tk.LEFT,
        )
        self.advanced_summary_lbl.pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 0)
        )
        self._bind_dynamic_wrap(
            self.advanced_header_frame, self.advanced_summary_lbl, padding=220
        )

        self.advanced_body_frame = ttk.Frame(opts_frame, padding=(4, 6, 4, 2))
        self.advanced_body_frame.grid(row=9, column=0, columnspan=2, sticky="ew")
        self.advanced_body_frame.columnconfigure(0, weight=1, uniform="advanced")
        self.advanced_body_frame.columnconfigure(1, weight=1, uniform="advanced")

        # Coluna esquerda: Endpoint personalizado (--api_base e --provider)
        endpoint_col = ttk.Frame(self.advanced_body_frame)
        endpoint_col.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        ttk.Label(
            endpoint_col,
            text="Endpoint Personalizado",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor=tk.W, pady=(0, 4))

        ttk.Label(endpoint_col, text="URL Base da API (--api_base):").pack(anchor=tk.W)
        self.api_base_var = tk.StringVar(value=saved_prefs["api_base"])
        self.api_base_entry = ttk.Entry(
            endpoint_col, textvariable=self.api_base_var, width=18
        )
        self.api_base_entry.pack(fill=tk.X, pady=(2, 0))
        self.api_base_status_lbl = ttk.Label(
            endpoint_col,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=260,
            justify=tk.LEFT,
        )
        self.api_base_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 4))
        self._bind_dynamic_wrap(endpoint_col, self.api_base_status_lbl)

        ttk.Label(endpoint_col, text="Proxy (--proxy):").pack(anchor=tk.W)
        self.proxy_var = tk.StringVar(value=saved_prefs["proxy"])
        self.proxy_entry = ttk.Entry(
            endpoint_col, textvariable=self.proxy_var, width=18
        )
        self.proxy_entry.pack(fill=tk.X, pady=(2, 0))
        self.proxy_status_lbl = ttk.Label(
            endpoint_col,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=260,
            justify=tk.LEFT,
        )
        self.proxy_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 4))
        self._bind_dynamic_wrap(endpoint_col, self.proxy_status_lbl)

        ttk.Label(endpoint_col, text="Perfil de Provedor (--provider):").pack(
            anchor=tk.W
        )
        initial_provider = saved_prefs["provider"] or PROVIDER_DEFAULT_LABEL
        self.provider_var = tk.StringVar(value=initial_provider)
        self.provider_combo = ttk.Combobox(
            endpoint_col,
            textvariable=self.provider_var,
            values=list(available_provider_presets(BASE_DIR)),
            width=18,
        )
        self.provider_combo.pack(fill=tk.X, pady=(2, 0))
        self.provider_hint_lbl = ttk.Label(
            endpoint_col,
            text="(opcional; ex.: ollama, openrouter, groq)",
            foreground=MUTED_TEXT_COLOR,
            wraplength=260,
            justify=tk.LEFT,
        )
        self.provider_hint_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(endpoint_col, self.provider_hint_lbl)

        # Coluna direita: Estilo Bilingue (--translation_color e --translation_style)
        style_col = ttk.Frame(self.advanced_body_frame)
        style_col.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        ttk.Label(
            style_col,
            text="Estilo Bil\u00edngue",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor=tk.W, pady=(0, 4))

        ttk.Label(
            style_col, text="Cor da Tradu\u00e7\u00e3o (--translation_color):"
        ).pack(anchor=tk.W)
        swatch_row = ttk.Frame(style_col)
        swatch_row.pack(fill=tk.X, pady=(2, 4))
        self._color_swatch_buttons = []
        self._color_swatch_tooltips = []
        for label, hex_val in TRANSLATION_COLOR_PRESETS:
            if not hex_val:
                btn = ttk.Button(
                    swatch_row,
                    text="Padr\u00e3o",
                    width=7,
                    command=lambda v=hex_val: self._select_translation_color_preset(v),
                )
            else:
                btn = tk.Button(
                    swatch_row,
                    text="",
                    width=1,
                    padx=5,
                    pady=0,
                    bg=hex_val,
                    activebackground=hex_val,
                    relief=tk.SOLID,
                    bd=1,
                    cursor="hand2",
                    command=lambda v=hex_val: self._select_translation_color_preset(v),
                )
            btn.pack(side=tk.LEFT, padx=(0, 3))
            tip_text = f"{label} ({hex_val})" if hex_val else "Sem cor personalizada"
            self._color_swatch_tooltips.append(WidgetTooltip(btn, tip_text))
            self._color_swatch_buttons.append(btn)

        color_input_row = ttk.Frame(style_col)
        color_input_row.pack(fill=tk.X, pady=(0, 2))
        self.translation_color_preview = tk.Label(
            color_input_row,
            text="  ",
            width=3,
            relief=tk.SOLID,
            bd=1,
            bg="#f0f0f0",
        )
        self.translation_color_preview.pack(side=tk.LEFT, padx=(0, 4))
        self.translation_color_var = tk.StringVar(
            value=saved_prefs["translation_color"]
        )
        self.translation_color_entry = ttk.Entry(
            color_input_row, textvariable=self.translation_color_var, width=10
        )
        self.translation_color_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_translation_color_clear = ttk.Button(
            color_input_row,
            text="Limpar",
            command=self._clear_translation_color,
        )
        self.btn_translation_color_clear.pack(side=tk.LEFT, padx=(4, 0))

        self.translation_color_status_lbl = ttk.Label(
            style_col,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=260,
            justify=tk.LEFT,
        )
        self.translation_color_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 4))
        self._bind_dynamic_wrap(style_col, self.translation_color_status_lbl)

        ttk.Label(style_col, text="Estilo CSS (--translation_style):").pack(anchor=tk.W)
        initial_style = (
            saved_prefs["translation_style"] or TRANSLATION_STYLE_DEFAULT_LABEL
        )
        self.translation_style_var = tk.StringVar(value=initial_style)
        self.translation_style_combo = ttk.Combobox(
            style_col,
            textvariable=self.translation_style_var,
            values=list(TRANSLATION_STYLE_PRESETS),
            width=18,
        )
        self.translation_style_combo.pack(fill=tk.X, pady=(2, 0))
        self.translation_style_status_lbl = ttk.Label(
            style_col,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=260,
            justify=tk.LEFT,
        )
        self.translation_style_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(style_col, self.translation_style_status_lbl)

        # Linha inferior: Idioma de Origem, Workers Paralelos e Temperatura
        ttk.Separator(self.advanced_body_frame, orient=tk.HORIZONTAL).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(8, 6)
        )
        tuning_row = ttk.Frame(self.advanced_body_frame)
        tuning_row.grid(row=2, column=0, columnspan=2, sticky="ew")
        tuning_row.columnconfigure(0, weight=1, uniform="advanced_tuning")
        tuning_row.columnconfigure(1, weight=1, uniform="advanced_tuning")
        tuning_row.columnconfigure(2, weight=1, uniform="advanced_tuning")

        # Idioma de origem (--source_lang)
        src_lang_col = ttk.Frame(tuning_row)
        src_lang_col.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        ttk.Label(
            src_lang_col,
            text="Idioma de Origem:",
        ).pack(anchor=tk.W)
        self.source_lang_var = tk.StringVar(
            value=saved_prefs.get("source_lang", SOURCE_LANG_DEFAULT)
        )
        self.source_lang_combo = ttk.Combobox(
            src_lang_col,
            textvariable=self.source_lang_var,
            values=list(SOURCE_LANG_PRESETS),
            width=10,
        )
        self.source_lang_combo.pack(fill=tk.X, pady=(2, 0))
        self.source_lang_status_lbl = ttk.Label(
            src_lang_col,
            text="(auto = detectar automaticamente)",
            foreground=MUTED_TEXT_COLOR,
            wraplength=170,
            justify=tk.LEFT,
        )
        self.source_lang_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(src_lang_col, self.source_lang_status_lbl, min_wrap=100)

        # Workers paralelos (--parallel-workers)
        workers_col = ttk.Frame(tuning_row)
        workers_col.grid(row=0, column=1, sticky="nsew", padx=(4, 4))
        ttk.Label(
            workers_col,
            text="Workers Paralelos (1\u20138):",
        ).pack(anchor=tk.W)
        self.parallel_workers_var = tk.StringVar(
            value=str(saved_prefs.get("parallel_workers", PARALLEL_WORKERS_DEFAULT))
        )
        self.parallel_workers_spin = ttk.Spinbox(
            workers_col,
            from_=PARALLEL_WORKERS_MIN,
            to=PARALLEL_WORKERS_MAX,
            increment=1,
            textvariable=self.parallel_workers_var,
            width=6,
        )
        self.parallel_workers_spin.pack(fill=tk.X, pady=(2, 0))
        self.parallel_workers_status_lbl = ttk.Label(
            workers_col,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=170,
            justify=tk.LEFT,
        )
        self.parallel_workers_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(
            workers_col, self.parallel_workers_status_lbl, min_wrap=100
        )

        # Temperatura (--temperature)
        temp_col = ttk.Frame(tuning_row)
        temp_col.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
        ttk.Label(
            temp_col,
            text="Temperatura (0.0\u20132.0):",
        ).pack(anchor=tk.W)
        self.temperature_var = tk.StringVar(
            value=saved_prefs.get("temperature", TEMPERATURE_DEFAULT)
        )
        self.temperature_entry = ttk.Entry(
            temp_col,
            textvariable=self.temperature_var,
            width=8,
        )
        self.temperature_entry.pack(fill=tk.X, pady=(2, 0))
        self.temperature_status_lbl = ttk.Label(
            temp_col,
            text="",
            foreground=MUTED_TEXT_COLOR,
            wraplength=170,
            justify=tk.LEFT,
        )
        self.temperature_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(temp_col, self.temperature_status_lbl, min_wrap=100)

        # Elementos HTML (EPUB): --translate-tags e --exclude-translate-tags
        ttk.Separator(self.advanced_body_frame, orient=tk.HORIZONTAL).grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=(8, 6)
        )
        tags_section = ttk.Frame(self.advanced_body_frame)
        tags_section.grid(row=4, column=0, columnspan=2, sticky="ew")
        tags_section.columnconfigure(0, weight=1, uniform="advanced_tags")
        tags_section.columnconfigure(1, weight=1, uniform="advanced_tags")

        ttk.Label(
            tags_section,
            text="Elementos HTML (EPUB)",
            font=("Segoe UI", 9, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))

        include_tags_col = ttk.Frame(tags_section)
        include_tags_col.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        ttk.Label(
            include_tags_col,
            text="Incluir tags (--translate-tags):",
        ).pack(anchor=tk.W)
        self.translate_tags_var = tk.StringVar(
            value=saved_prefs.get("translate_tags", "")
        )
        self.translate_tags_entry = ttk.Entry(
            include_tags_col, textvariable=self.translate_tags_var, width=18
        )
        self.translate_tags_entry.pack(fill=tk.X, pady=(2, 0))
        self.translate_tags_status_lbl = ttk.Label(
            include_tags_col,
            text="Opcional; vazio mant\u00e9m a sele\u00e7\u00e3o autom\u00e1tica do plano.",
            foreground=MUTED_TEXT_COLOR,
            wraplength=240,
            justify=tk.LEFT,
        )
        self.translate_tags_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(
            include_tags_col, self.translate_tags_status_lbl, min_wrap=120
        )

        exclude_tags_col = ttk.Frame(tags_section)
        exclude_tags_col.grid(row=1, column=1, sticky="nsew", padx=(8, 0))
        ttk.Label(
            exclude_tags_col,
            text="Excluir tags (--exclude-translate-tags):",
        ).pack(anchor=tk.W)
        exclude_input_row = ttk.Frame(exclude_tags_col)
        exclude_input_row.pack(fill=tk.X, pady=(2, 0))
        self.exclude_translate_tags_var = tk.StringVar(
            value=saved_prefs.get("exclude_translate_tags", "")
        )
        self.exclude_translate_tags_entry = ttk.Entry(
            exclude_input_row, textvariable=self.exclude_translate_tags_var, width=12
        )
        self.exclude_translate_tags_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_exclude_tags_preset = ttk.Button(
            exclude_input_row,
            text=EXCLUDE_TRANSLATE_TAGS_PRESET,
            command=self._apply_exclude_tags_preset,
        )
        self.btn_exclude_tags_preset.pack(side=tk.LEFT, padx=(4, 0))
        self._exclude_tags_preset_tooltip = WidgetTooltip(
            self.btn_exclude_tags_preset,
            f"Preencher predefini\u00e7\u00e3o recomendada para EPUB ({EXCLUDE_TRANSLATE_TAGS_PRESET}): "
            "exclui blocos de c\u00f3digo e notas de rodap\u00e9 da tradu\u00e7\u00e3o "
            "(--exclude-translate-tags).",
        )
        self.exclude_translate_tags_status_lbl = ttk.Label(
            exclude_tags_col,
            text="Padr\u00e3o do CLI: sup,code (separadas por v\u00edrgula).",
            foreground=MUTED_TEXT_COLOR,
            wraplength=240,
            justify=tk.LEFT,
        )
        self.exclude_translate_tags_status_lbl.pack(anchor=tk.W, fill=tk.X, pady=(2, 0))
        self._bind_dynamic_wrap(
            exclude_tags_col, self.exclude_translate_tags_status_lbl, min_wrap=120
        )

        advanced_footer = ttk.Frame(self.advanced_body_frame)
        advanced_footer.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        self.btn_reset_advanced = ttk.Button(
            advanced_footer,
            text="Restaurar padr\u00f5es",
            command=self.reset_advanced_defaults,
        )
        self.btn_reset_advanced.pack(side=tk.RIGHT)

        # Recolhido por padrao para manter a interface limpa para usuarios casuais
        self.advanced_body_frame.grid_remove()

        self.api_base_var.trace_add("write", self._on_advanced_var_change)
        self.proxy_var.trace_add("write", self._on_advanced_var_change)
        self.provider_var.trace_add("write", self._on_advanced_var_change)
        self.translation_color_var.trace_add("write", self._on_advanced_var_change)
        self.translation_style_var.trace_add("write", self._on_advanced_var_change)
        self.source_lang_var.trace_add("write", self._on_advanced_var_change)
        self.parallel_workers_var.trace_add("write", self._on_advanced_var_change)
        self.temperature_var.trace_add("write", self._on_advanced_var_change)
        self.translate_tags_var.trace_add("write", self._on_advanced_var_change)
        self.exclude_translate_tags_var.trace_add("write", self._on_advanced_var_change)

        # Buttons Frame (fixo no rodape do painel superior em duas linhas fixas)
        btn_frame = ttk.Frame(self.upper_container)
        btn_frame.pack(fill=tk.X, pady=(6, 4))
        btn_frame.columnconfigure(0, weight=1)
        self.btn_frame = btn_frame

        action_buttons_row = ttk.Frame(btn_frame)
        action_buttons_row.grid(row=0, column=0, sticky="ew")
        self.action_buttons_row = action_buttons_row

        self.btn_run = tk.Button(
            action_buttons_row,
            text="\u25b6 INICIAR FILA DE TRADU\u00c7\u00c3O",
            command=self.start_queue,
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=6,
            relief=tk.FLAT,
            highlightthickness=2,
            highlightbackground=canvas_bg,
            highlightcolor="#0d631b",
        )
        self.btn_run.pack(side=tk.LEFT)

        self.btn_sample = tk.Button(
            action_buttons_row,
            text=f"Testar Amostra ({saved_prefs['test_num']})",
            command=self.start_sample_preview,
            bg=ACTION_BTN_SAMPLE_BG,
            fg=ACTION_BTN_SAMPLE_FG,
            font=("Segoe UI", 9, "bold"),
            padx=6,
            pady=5,
            relief=tk.SOLID,
            bd=1,
            highlightthickness=2,
            highlightbackground=canvas_bg,
            highlightcolor="#0d631b",
            cursor="hand2",
        )
        self.btn_sample.pack(side=tk.LEFT, padx=(4, 0))

        self.btn_plan_preview = tk.Button(
            action_buttons_row,
            text="Ver Plano",
            command=self.start_plan_preview,
            bg=ACTION_BTN_PLAN_BG,
            fg=ACTION_BTN_PLAN_FG,
            font=("Segoe UI", 9, "bold"),
            padx=6,
            pady=5,
            relief=tk.SOLID,
            bd=1,
            highlightthickness=2,
            highlightbackground=canvas_bg,
            highlightcolor="#0d631b",
            cursor="hand2",
        )
        self.btn_plan_preview.pack(side=tk.LEFT, padx=(4, 0))
        self._plan_preview_tooltip = WidgetTooltip(self.btn_plan_preview, "")

        self.btn_pause = tk.Button(
            action_buttons_row,
            text="\u23f8 Pausar",
            command=self.pause_queue,
            font=("Segoe UI", 9),
            padx=6,
            pady=6,
            relief=tk.FLAT,
            highlightthickness=2,
            highlightbackground=canvas_bg,
            highlightcolor="#0d631b",
        )
        self.btn_pause.pack(side=tk.LEFT, padx=(4, 0))

        self.btn_stop = tk.Button(
            action_buttons_row,
            text="\u23f9 Cancelar Fila",
            command=self.stop_translation,
            font=("Segoe UI", 9),
            padx=6,
            pady=6,
            relief=tk.FLAT,
            highlightthickness=2,
            highlightbackground=canvas_bg,
            highlightcolor="#0d631b",
        )
        self.btn_stop.pack(side=tk.LEFT, padx=(4, 0))

        self._set_action_button_state(
            self.btn_run,
            True,
            active_bg=ACTION_BTN_RUN_BG,
            active_fg=ACTION_BTN_RUN_FG,
        )
        self._set_action_button_state(
            self.btn_pause,
            False,
            active_bg=ACTION_BTN_PAUSE_BG,
            active_fg=ACTION_BTN_PAUSE_FG,
        )
        self._set_action_button_state(
            self.btn_stop,
            False,
            active_bg=ACTION_BTN_STOP_BG,
            active_fg=ACTION_BTN_STOP_FG,
        )

        status_frame = ttk.Frame(btn_frame)
        status_frame.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.status_frame = status_frame

        self.progress_lbl = ttk.Label(
            status_frame,
            text="",
            font=("Segoe UI", 9, "bold"),
            justify=tk.LEFT,
            wraplength=200,
        )
        self.progress_lbl.pack(anchor=tk.W, fill=tk.X)

        self.progress_bar = ttk.Progressbar(
            status_frame,
            orient=tk.HORIZONTAL,
            mode="determinate",
            maximum=100,
            value=0,
            style="Green.Horizontal.TProgressbar",
        )
        self.progress_bar.pack(fill=tk.X, pady=(3, 0))

        def _on_btn_frame_configure(event):
            avail = max(120, event.width - 8)
            if int(self.progress_lbl.cget("wraplength") or 0) != avail:
                self.progress_lbl.configure(wraplength=avail)

        btn_frame.bind("<Configure>", _on_btn_frame_configure, add="+")

        # Log Console Frame (painel inferior redimensionavel com altura minima)
        log_frame = ttk.LabelFrame(self.paned, text="Progresso / Terminal", padding="6")
        self.log_frame = log_frame

        log_header = ttk.Frame(log_frame)
        log_header.pack(fill=tk.X, pady=(0, 4))

        self.btn_clear_log = ttk.Button(
            log_header, text="Limpar", command=self.clear_log
        )
        self.btn_clear_log.pack(side=tk.RIGHT)
        self.btn_copy_log = ttk.Button(log_header, text="Copiar", command=self.copy_log)
        self.btn_copy_log.pack(side=tk.RIGHT, padx=(0, 6))
        self.btn_log_jump_bottom = ttk.Button(
            log_header, text="Ir ao fim", command=self.scroll_log_to_bottom
        )
        self.btn_log_jump_bottom.pack(side=tk.RIGHT, padx=(0, 6))
        self.log_autoscroll_var = tk.BooleanVar(value=True)
        self.chk_log_autoscroll = ttk.Checkbutton(
            log_header,
            text="Auto-rolar",
            variable=self.log_autoscroll_var,
            command=self._on_log_autoscroll_toggle,
        )
        self.chk_log_autoscroll.pack(side=tk.RIGHT, padx=(0, 8))

        log_body = ttk.Frame(log_frame)
        log_body.pack(fill=tk.BOTH, expand=True)

        self.log_text = tk.Text(
            log_body,
            wrap=tk.WORD,
            height=6,
            font=("Consolas", 9),
            bg="#1e1e1e",
            fg="#d4d4d4",
            state=tk.DISABLED,
        )
        scrollbar = ttk.Scrollbar(
            log_body, orient=tk.VERTICAL, command=self.log_text.yview
        )
        self.log_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.paned.add(self.upper_container, weight=3)
        self.paned.add(self.log_frame, weight=1)
        self.paned.bind("<Configure>", self._clamp_sash, add="+")
        self.paned.bind("<ButtonRelease-1>", self._clamp_sash, add="+")

        self.on_engine_change()
        self._update_advanced_status()
        self._sync_plan_preview_button_state()
        self._loading_prefs = False

    def _toggle_key_visibility(self):
        self._key_visible = not getattr(self, "_key_visible", False)
        self.key_entry.configure(show="" if self._key_visible else "*")
        if getattr(self, "btn_toggle_key", None) is not None:
            self.btn_toggle_key.configure(
                text="Ocultar" if self._key_visible else "Mostrar"
            )

    def _persist_active_key(self):
        provider = getattr(self, "_active_key_provider", None)
        if not provider or not hasattr(self, "_provider_keys"):
            return
        key_var = getattr(self, "key_var", None)
        if key_var is None or not hasattr(key_var, "get"):
            return
        val = str(key_var.get() or "").strip()
        prev = self._provider_keys.get(provider, "")
        if val == prev:
            return
        if val:
            self._provider_keys[provider] = val
        else:
            self._provider_keys.pop(provider, None)
        save_saved_keys(self._provider_keys)

    def _on_key_var_change(self, *_args):
        if getattr(self, "_loading_prefs", False) or getattr(
            self, "_swapping_key", False
        ):
            return
        self._persist_active_key()
        self._update_key_status()

    def _on_pref_var_change(self, *_args):
        TranslatorApp._save_prefs(self)

    def _update_key_status(self):
        lbl = getattr(self, "key_status_lbl", None)
        if lbl is None:
            return
        engine = self.engine_var.get() if hasattr(self, "engine_var") else ""
        api_format = engine_to_api_format(engine)
        if api_format is None:
            lbl.configure(
                text="N\u00e3o requer API Key para esta ferramenta",
                foreground=MUTED_TEXT_COLOR,
            )
            return
        explicit = (
            str(self.key_var.get() or "").strip() if hasattr(self, "key_var") else ""
        )
        if explicit:
            lbl.configure(
                text="Chave salva para este provedor",
                foreground="#1b6e2d",
            )
            return
        env_name = active_env_key_name(api_format)
        if env_name:
            lbl.configure(
                text=f"Vari\u00e1vel de ambiente ativa: {env_name} (campo opcional)",
                foreground="#1b6e2d",
            )
            return
        primary_env = PROVIDER_PRIMARY_ENV.get(api_format, "BBM_API_KEY")
        lbl.configure(
            text=f"Nenhuma chave configurada (digite ou defina {primary_env})",
            foreground=MUTED_TEXT_COLOR,
        )

    def on_engine_change(self, event=None):
        engine = self.engine_var.get()
        if not getattr(self, "_loading_prefs", False):
            self._persist_active_key()

        new_provider = engine_to_api_format(engine)
        self._active_key_provider = new_provider

        self._swapping_key = True
        try:
            if new_provider is None:
                self.key_var.set("")
            else:
                self.key_var.set(
                    getattr(self, "_provider_keys", {}).get(new_provider, "")
                )
        finally:
            self._swapping_key = False

        if new_provider is None:
            self._key_visible = False
            self.key_entry.configure(show="*", state=tk.DISABLED)
            if getattr(self, "btn_toggle_key", None) is not None:
                self.btn_toggle_key.configure(text="Mostrar", state=tk.DISABLED)
        else:
            self.key_entry.configure(state=tk.NORMAL)
            if getattr(self, "btn_toggle_key", None) is not None:
                self.btn_toggle_key.configure(state=tk.NORMAL)

        self._update_key_status()

        # Atualizar lista de modelos
        models = ENGINE_MODELS.get(engine, [])
        if models:
            self.model_combo.configure(state="normal", values=models)
            current_model = self.model_var.get().strip()
            belongs_to_other = any(
                current_model in mlist
                for eng, mlist in ENGINE_MODELS.items()
                if eng != engine
            )
            if not current_model or (
                current_model not in models
                and (not getattr(self, "_loading_prefs", False) or belongs_to_other)
            ):
                self.model_var.set(models[0])
        else:
            self.model_combo.configure(state=tk.DISABLED, values=[])
            self.model_var.set("")

        # Atualizar selecao de esforco de raciocinio
        if any(x in engine for x in ("Codex", "Antigravity", "OpenAI", "Claude")):
            self.effort_combo.configure(state="readonly")
            if not self.effort_var.get() or self.effort_var.get() == "(Padrão)":
                if any(x in engine for x in ("Codex", "Antigravity", "OpenAI")):
                    self.effort_var.set("medium")
        else:
            self.effort_combo.configure(state=tk.DISABLED)
            self.effort_var.set("(Padrão)")

        TranslatorApp._update_quality_controls_for_engine(self, engine)

        if not getattr(self, "_loading_prefs", False):
            TranslatorApp._save_prefs(self)

    def _is_busy(self):
        return bool(
            getattr(self, "queue_running", False)
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
            or getattr(self, "plan_preview_running", False)
            or getattr(self, "retranslate_running", False)
        )

    def _choose_glossary_file(self):
        if TranslatorApp._is_busy(self):
            return
        chosen = filedialog.askopenfilename(
            title="Escolher arquivo de gloss\u00e1rio",
            filetypes=[
                ("Gloss\u00e1rio (*.txt)", "*.txt"),
                ("Todos os Arquivos (*.*)", "*.*"),
            ],
            initialdir=self.last_dir,
        )
        if not chosen:
            return
        self.glossary_path_var.set(chosen)
        _, err = validate_glossary_file(chosen)
        if err:
            messagebox.showerror("Gloss\u00e1rio inv\u00e1lido", err)

    def _clear_glossary_file(self):
        if TranslatorApp._is_busy(self):
            return
        self.glossary_path_var.set("")

    def _edit_glossary_dialog(self):
        if TranslatorApp._is_busy(self):
            return
        current = (
            self.glossary_path_var.get().strip()
            if hasattr(self, "glossary_path_var")
            else ""
        )
        dlg = GlossaryEditorDialog(self, initial_path=current)
        self.wait_window(dlg)
        if dlg.result_path:
            self.glossary_path_var.set(dlg.result_path)
            self._update_glossary_status()

    def _choose_prompt_file(self):
        if TranslatorApp._is_busy(self):
            return
        chosen = filedialog.askopenfilename(
            title="Escolher arquivo de prompt personalizado",
            filetypes=[
                ("Prompts (*.json;*.txt;*.md)", "*.json;*.txt;*.md"),
                ("JSON (*.json)", "*.json"),
                ("Markdown (*.md)", "*.md"),
                ("Texto (*.txt)", "*.txt"),
                ("Todos os Arquivos (*.*)", "*.*"),
            ],
            initialdir=self.last_dir,
        )
        if not chosen:
            return
        self.prompt_var.set(chosen)
        _, err = validate_prompt_input(chosen)
        if err:
            messagebox.showerror("Prompt inv\u00e1lido", err)

    def _clear_prompt_file(self):
        if TranslatorApp._is_busy(self):
            return
        self.prompt_var.set(PROMPT_DEFAULT_LABEL)

    def _edit_prompt_dialog(self):
        if TranslatorApp._is_busy(self):
            return
        current = self.prompt_var.get() if hasattr(self, "prompt_var") else ""
        dlg = PromptEditorDialog(self, initial_prompt=current)
        self.wait_window(dlg)
        if dlg.result_prompt:
            self.prompt_var.set(dlg.result_prompt)

    def _on_glossary_var_change(self, *_args):
        self._update_glossary_status()
        TranslatorApp._save_prefs(self)

    def _on_prompt_var_change(self, *_args):
        self._update_prompt_status()
        TranslatorApp._save_prefs(self)

    def _on_sample_count_change(self, *_args):
        self._update_sample_button_label()
        TranslatorApp._save_prefs(self)

    def toggle_advanced_panel(self, expand=None):
        """Alterna (ou define) o estado expandido do painel Avancado."""
        target = (
            (not getattr(self, "_advanced_expanded", False))
            if expand is None
            else bool(expand)
        )
        self._advanced_expanded = target
        body = getattr(self, "advanced_body_frame", None)
        btn = getattr(self, "btn_toggle_advanced", None)
        if body is not None:
            if target:
                body.grid()
            else:
                body.grid_remove()
        if btn is not None:
            arrow = "\u25bc" if target else "\u25b6"
            btn.configure(
                text=f"{arrow} Avan\u00e7ado: Endpoint e Estilo Bil\u00edngue"
            )
        self._update_advanced_status()
        canvas = getattr(self, "upper_canvas", None)
        if canvas is not None:
            try:
                canvas.configure(scrollregion=canvas.bbox("all"))
            except Exception:
                pass

    def _select_translation_color_preset(self, hex_value):
        if getattr(self, "_controls_locked", False):
            return
        if hasattr(self, "translation_color_var"):
            self.translation_color_var.set(hex_value)

    def _clear_translation_color(self):
        if getattr(self, "_controls_locked", False):
            return
        if hasattr(self, "translation_color_var"):
            self.translation_color_var.set("")

    def _apply_exclude_tags_preset(self):
        if getattr(self, "_controls_locked", False):
            return
        if hasattr(self, "exclude_translate_tags_var"):
            self.exclude_translate_tags_var.set(EXCLUDE_TRANSLATE_TAGS_PRESET)

    def reset_advanced_defaults(self):
        if getattr(self, "_controls_locked", False):
            return
        prev_loading = getattr(self, "_loading_prefs", False)
        self._loading_prefs = True
        try:
            defaults = (
                ("api_base_var", DEFAULT_GUI_PREFS["api_base"]),
                ("proxy_var", DEFAULT_GUI_PREFS["proxy"]),
                ("provider_var", PROVIDER_DEFAULT_LABEL),
                ("translation_color_var", DEFAULT_GUI_PREFS["translation_color"]),
                ("translation_style_var", TRANSLATION_STYLE_DEFAULT_LABEL),
                ("source_lang_var", SOURCE_LANG_DEFAULT),
                ("parallel_workers_var", str(PARALLEL_WORKERS_DEFAULT)),
                ("temperature_var", TEMPERATURE_DEFAULT),
                ("translate_tags_var", DEFAULT_GUI_PREFS["translate_tags"]),
                (
                    "exclude_translate_tags_var",
                    DEFAULT_GUI_PREFS["exclude_translate_tags"],
                ),
            )
            for attr, val in defaults:
                var = getattr(self, attr, None)
                if var is not None and hasattr(var, "set"):
                    var.set(val)
        finally:
            self._loading_prefs = prev_loading
        self._update_advanced_status()
        TranslatorApp._save_prefs(self)

    def _queue_has_epub_items(self) -> bool:
        queue_items = getattr(self, "book_queue", None) or ()
        if not queue_items:
            return True
        for item in queue_items:
            path = item.get("path", "") if isinstance(item, dict) else str(item)
            if os.path.splitext(str(path))[1].lower() == ".epub":
                return True
        return False

    def _validate_advanced_for_run(self, engine=None):
        """Valida todas as op\u00e7\u00f5es avan\u00e7adas usando os valores brutos dos widgets."""

        def _raw_str(attr, default=""):
            var = getattr(self, attr, None)
            if var is None:
                return default
            val = var.get() if hasattr(var, "get") else var
            return str(val).strip() if val is not None else default

        resolved_engine = (
            engine
            if engine is not None
            else (self.engine_var.get() if hasattr(self, "engine_var") else "")
        )
        raw_style = _raw_str("translation_style_var", "")
        style_val = "" if raw_style == TRANSLATION_STYLE_DEFAULT_LABEL else raw_style
        source_lang_val = (
            _raw_str("source_lang_var", SOURCE_LANG_DEFAULT)
            if hasattr(self, "source_lang_var")
            else None
        )
        workers_val = (
            _raw_str("parallel_workers_var", "")
            if hasattr(self, "parallel_workers_var")
            else None
        )
        temp_val = (
            _raw_str("temperature_var", "") if hasattr(self, "temperature_var") else ""
        )
        batch_val = bool(
            self.batch_api_var.get() if hasattr(self, "batch_api_var") else False
        )
        ctx_val = (
            _raw_str("context_mode_var", "")
            if hasattr(self, "context_mode_var")
            else ""
        )
        epub_tags_applicable = TranslatorApp._queue_has_epub_items(self)
        raw_proxy = (
            self.proxy_var.get()
            if hasattr(self, "proxy_var") and hasattr(self.proxy_var, "get")
            else ""
        )
        advanced_errors = validate_advanced_inputs(
            api_base=_raw_str("api_base_var", ""),
            proxy=raw_proxy,
            translation_color=_raw_str("translation_color_var", ""),
            translation_style=style_val,
            parallel_workers=workers_val,
            temperature=temp_val,
            engine=resolved_engine,
            batch_api=batch_val,
            context_mode=ctx_val,
            source_lang=source_lang_val,
            translate_tags=(
                _raw_str("translate_tags_var", "") if epub_tags_applicable else ""
            ),
            exclude_translate_tags=(
                _raw_str("exclude_translate_tags_var", "")
                if epub_tags_applicable
                else ""
            ),
        )
        if advanced_errors:
            if hasattr(self, "toggle_advanced_panel"):
                self.toggle_advanced_panel(expand=True)
            messagebox.showerror(
                "Configura\u00e7\u00e3o inv\u00e1lida",
                "\n\n".join(advanced_errors),
            )
            return False
        return True

    def _on_advanced_var_change(self, *_args):
        self._update_advanced_status()
        TranslatorApp._save_prefs(self)

    def _update_advanced_status(self):
        api_base = (
            self.api_base_var.get().strip() if hasattr(self, "api_base_var") else ""
        )
        raw_proxy = self.proxy_var.get() if hasattr(self, "proxy_var") else ""
        raw_provider = (
            self.provider_var.get().strip() if hasattr(self, "provider_var") else ""
        )
        provider = "" if raw_provider == PROVIDER_DEFAULT_LABEL else raw_provider
        color = (
            self.translation_color_var.get().strip()
            if hasattr(self, "translation_color_var")
            else ""
        )
        raw_style = (
            self.translation_style_var.get().strip()
            if hasattr(self, "translation_style_var")
            else ""
        )
        style = "" if raw_style == TRANSLATION_STYLE_DEFAULT_LABEL else raw_style
        raw_source_lang = (
            self.source_lang_var.get().strip()
            if hasattr(self, "source_lang_var")
            else SOURCE_LANG_DEFAULT
        )
        raw_workers = (
            self.parallel_workers_var.get().strip()
            if hasattr(self, "parallel_workers_var")
            else str(PARALLEL_WORKERS_DEFAULT)
        )
        raw_temp = (
            self.temperature_var.get().strip()
            if hasattr(self, "temperature_var")
            else TEMPERATURE_DEFAULT
        )
        raw_translate_tags = (
            self.translate_tags_var.get().strip()
            if hasattr(self, "translate_tags_var")
            else ""
        )
        raw_exclude_tags = (
            self.exclude_translate_tags_var.get().strip()
            if hasattr(self, "exclude_translate_tags_var")
            else ""
        )

        engine = self.engine_var.get() if hasattr(self, "engine_var") else ""
        caps = engine_capabilities(engine)
        locked = bool(
            getattr(self, "_controls_locked", False) or TranslatorApp._is_busy(self)
        )
        batch_active = bool(
            caps["batch_api"]
            and hasattr(self, "batch_api_var")
            and self.batch_api_var.get()
        )
        resolved_ctx = (
            CONTEXT_MODE_OFF
            if batch_active
            else resolve_context_mode_for_engine(
                engine,
                (
                    self.context_mode_var.get()
                    if hasattr(self, "context_mode_var")
                    else CONTEXT_MODE_OFF
                ),
            )
        )
        workers_supported = (
            caps["parallel_workers"]
            and not batch_active
            and resolved_ctx != CONTEXT_MODE_SESSION
        )
        temp_supported = caps["temperature"]

        _, url_err = validate_api_base_url(api_base)
        proxy_val, proxy_err = validate_proxy_url(raw_proxy)
        _, color_err = validate_translation_color(color)
        _, style_err = validate_translation_style(style)
        source_lang, src_lang_err = validate_source_lang(raw_source_lang)
        workers_val, workers_err = validate_parallel_workers(raw_workers)
        temp_val, temp_err = validate_temperature(raw_temp)
        translate_tags_val, translate_tags_err = validate_html_tag_csv(
            raw_translate_tags
        )
        exclude_tags_val, exclude_tags_err = validate_html_tag_csv(raw_exclude_tags)

        url_lbl = getattr(self, "api_base_status_lbl", None)
        if url_lbl is not None:
            if url_err:
                url_lbl.configure(text=url_err, foreground="#c62828")
            elif api_base and is_local_api_base(api_base):
                url_lbl.configure(
                    text="Endpoint local detectado (API Key opcional).",
                    foreground="#1b6e2d",
                )
            elif api_base:
                url_lbl.configure(
                    text="Endpoint personalizado pronto (--api_base).",
                    foreground="#1b6e2d",
                )
            else:
                url_lbl.configure(
                    text="(ex.: http://localhost:11434/v1 ou https://openrouter.ai/api/v1)",
                    foreground=MUTED_TEXT_COLOR,
                )

        proxy_lbl = getattr(self, "proxy_status_lbl", None)
        if proxy_lbl is not None:
            if proxy_err:
                proxy_lbl.configure(text=proxy_err, foreground="#c62828")
            elif proxy_val:
                proxy_lbl.configure(
                    text="Proxy pronto (--proxy).",
                    foreground="#1b6e2d",
                )
            else:
                proxy_lbl.configure(
                    text="(opcional; ex.: http://127.0.0.1:7890 ou socks5h://127.0.0.1:1080)",
                    foreground=MUTED_TEXT_COLOR,
                )

        preview = getattr(self, "translation_color_preview", None)
        if preview is not None:
            if color and not color_err:
                try:
                    preview.configure(bg=color)
                except tk.TclError:
                    preview.configure(bg="#f0f0f0")
            else:
                preview.configure(bg="#f0f0f0")

        color_lbl = getattr(self, "translation_color_status_lbl", None)
        if color_lbl is not None:
            if color_err:
                color_lbl.configure(text=color_err, foreground="#c62828")
            elif color:
                color_lbl.configure(text=f"Cor ativa: {color}", foreground="#1b6e2d")
            else:
                color_lbl.configure(
                    text="(opcional; ex.: #1e6091 ou selecione uma amostra acima)",
                    foreground=MUTED_TEXT_COLOR,
                )

        style_lbl = getattr(self, "translation_style_status_lbl", None)
        if style_lbl is not None:
            if style_err:
                style_lbl.configure(text=style_err, foreground="#c62828")
            elif style and color and not color_err:
                style_lbl.configure(
                    text="CSS personalizado ativo (substitui --translation_color no CLI).",
                    foreground="#8a5a00",
                )
            elif style:
                style_lbl.configure(
                    text="Estilo CSS personalizado ativo (--translation_style).",
                    foreground="#1b6e2d",
                )
            else:
                style_lbl.configure(
                    text="(opcional; ex.: color: #5c6773; font-style: italic;)",
                    foreground=MUTED_TEXT_COLOR,
                )

        src_lang_combo = getattr(self, "source_lang_combo", None)
        if src_lang_combo is not None:
            src_lang_combo.configure(
                state=(
                    tk.NORMAL
                    if (not caps["is_antigravity"] and not locked)
                    else tk.DISABLED
                )
            )
        src_lang_lbl = getattr(self, "source_lang_status_lbl", None)
        if src_lang_lbl is not None:
            if caps["is_antigravity"]:
                src_lang_lbl.configure(
                    text="Indispon\u00edvel no Antigravity CLI.",
                    foreground=MUTED_TEXT_COLOR,
                )
            elif src_lang_err:
                src_lang_lbl.configure(
                    text=src_lang_err,
                    foreground="#c62828",
                )
            elif source_lang and source_lang != SOURCE_LANG_DEFAULT:
                src_lang_lbl.configure(
                    text=f"Origem fixa: {source_lang} (--source_lang).",
                    foreground="#1b6e2d",
                )
            else:
                src_lang_lbl.configure(
                    text="(auto = detectar automaticamente)",
                    foreground=MUTED_TEXT_COLOR,
                )

        workers_spin = getattr(self, "parallel_workers_spin", None)
        if workers_spin is not None:
            workers_spin.configure(
                state=tk.NORMAL if (workers_supported and not locked) else tk.DISABLED
            )
        workers_lbl = getattr(self, "parallel_workers_status_lbl", None)
        if workers_lbl is not None:
            if not caps["parallel_workers"]:
                if "Codex" in engine:
                    workers_hint = "Indispon\u00edvel no Codex CLI (thread \u00fanica)."
                else:
                    workers_hint = "Dispon\u00edvel em OpenAI, Gemini e Claude."
                workers_lbl.configure(text=workers_hint, foreground=MUTED_TEXT_COLOR)
            elif batch_active:
                workers_lbl.configure(
                    text="Desativado com Batch API (--batch-api).",
                    foreground=MUTED_TEXT_COLOR,
                )
            elif resolved_ctx == CONTEXT_MODE_SESSION:
                workers_lbl.configure(
                    text="Desativado no modo de contexto Sess\u00e3o.",
                    foreground=MUTED_TEXT_COLOR,
                )
            elif workers_err:
                workers_lbl.configure(text=workers_err, foreground="#c62828")
            elif workers_val != PARALLEL_WORKERS_DEFAULT:
                workers_lbl.configure(
                    text=f"Concorr\u00eancia ativa: {workers_val} worker(s).",
                    foreground="#1b6e2d",
                )
            else:
                workers_lbl.configure(
                    text=f"(1\u2013{PARALLEL_WORKERS_MAX}; padr\u00e3o: {PARALLEL_WORKERS_DEFAULT})",
                    foreground=MUTED_TEXT_COLOR,
                )

        temp_entry = getattr(self, "temperature_entry", None)
        if temp_entry is not None:
            temp_entry.configure(
                state=tk.NORMAL if (temp_supported and not locked) else tk.DISABLED
            )
        temp_lbl = getattr(self, "temperature_status_lbl", None)
        if temp_lbl is not None:
            if not temp_supported:
                if "Codex" in engine:
                    temp_hint = "Indispon\u00edvel no Codex CLI."
                else:
                    temp_hint = "Dispon\u00edvel em OpenAI, Gemini e Claude."
                temp_lbl.configure(text=temp_hint, foreground=MUTED_TEXT_COLOR)
            elif temp_err:
                temp_lbl.configure(text=temp_err, foreground="#c62828")
            elif temp_val:
                temp_lbl.configure(
                    text=f"Temperatura ativa: {temp_val} (--temperature).",
                    foreground="#1b6e2d",
                )
            else:
                temp_lbl.configure(
                    text="(vazio = padr\u00e3o do modelo)",
                    foreground=MUTED_TEXT_COLOR,
                )

        epub_tags_applicable = TranslatorApp._queue_has_epub_items(self)
        tags_widget_state = (
            tk.NORMAL if (epub_tags_applicable and not locked) else tk.DISABLED
        )
        for attr in (
            "translate_tags_entry",
            "exclude_translate_tags_entry",
            "btn_exclude_tags_preset",
        ):
            widget = getattr(self, attr, None)
            if widget is not None:
                widget.configure(state=tags_widget_state)

        translate_tags_lbl = getattr(self, "translate_tags_status_lbl", None)
        if translate_tags_lbl is not None:
            if not epub_tags_applicable:
                translate_tags_lbl.configure(
                    text="Aplic\u00e1vel apenas a livros EPUB.",
                    foreground=MUTED_TEXT_COLOR,
                )
            elif translate_tags_err:
                translate_tags_lbl.configure(
                    text=translate_tags_err, foreground="#c62828"
                )
            elif translate_tags_val:
                translate_tags_lbl.configure(
                    text=(
                        f"Ativo: {translate_tags_val} "
                        "(substitui a sele\u00e7\u00e3o autom\u00e1tica do plano)."
                    ),
                    foreground="#8a5a00",
                )
            else:
                translate_tags_lbl.configure(
                    text="Opcional; vazio mant\u00e9m a sele\u00e7\u00e3o autom\u00e1tica do plano.",
                    foreground=MUTED_TEXT_COLOR,
                )

        exclude_tags_lbl = getattr(self, "exclude_translate_tags_status_lbl", None)
        if exclude_tags_lbl is not None:
            if not epub_tags_applicable:
                exclude_tags_lbl.configure(
                    text="Aplic\u00e1vel apenas a livros EPUB.",
                    foreground=MUTED_TEXT_COLOR,
                )
            elif exclude_tags_err:
                exclude_tags_lbl.configure(text=exclude_tags_err, foreground="#c62828")
            elif exclude_tags_val:
                exclude_tags_lbl.configure(
                    text=f"Excluindo: {exclude_tags_val} (--exclude-translate-tags).",
                    foreground="#1b6e2d",
                )
            else:
                exclude_tags_lbl.configure(
                    text="Padr\u00e3o do CLI: sup,code (separadas por v\u00edrgula).",
                    foreground=MUTED_TEXT_COLOR,
                )

        summary_lbl = getattr(self, "advanced_summary_lbl", None)
        if summary_lbl is not None:
            active_src_lang_err = src_lang_err if not caps["is_antigravity"] else None
            active_workers_err = workers_err if workers_supported else None
            active_temp_err = temp_err if temp_supported else None
            active_translate_tags_err = (
                translate_tags_err if epub_tags_applicable else None
            )
            active_exclude_tags_err = exclude_tags_err if epub_tags_applicable else None
            has_error = bool(
                url_err
                or proxy_err
                or color_err
                or style_err
                or active_src_lang_err
                or active_workers_err
                or active_temp_err
                or active_translate_tags_err
                or active_exclude_tags_err
            )
            if has_error:
                summary_lbl.configure(
                    text="\u26a0 Configura\u00e7\u00e3o avan\u00e7ada inv\u00e1lida",
                    foreground="#c62828",
                )
            else:
                parts = []
                if api_base:
                    parts.append("Endpoint")
                if proxy_val:
                    parts.append("Proxy")
                if provider:
                    parts.append(f"Provedor: {provider}")
                if style:
                    parts.append("CSS")
                elif color:
                    parts.append(f"Cor {color}")
                if (
                    source_lang
                    and source_lang != SOURCE_LANG_DEFAULT
                    and not caps["is_antigravity"]
                ):
                    parts.append(f"Origem: {source_lang}")
                if (
                    workers_supported
                    and workers_val is not None
                    and workers_val != PARALLEL_WORKERS_DEFAULT
                ):
                    parts.append(f"Workers: {workers_val}")
                if temp_supported and temp_val:
                    parts.append(f"Temp: {temp_val}")
                if epub_tags_applicable and translate_tags_val:
                    parts.append(f"Tags: {translate_tags_val}")
                if epub_tags_applicable and exclude_tags_val:
                    parts.append(f"Excluir: {exclude_tags_val}")
                if parts:
                    summary_lbl.configure(
                        text="Ativo: " + " \u2022 ".join(parts),
                        foreground="#1b6e2d",
                    )
                else:
                    summary_lbl.configure(
                        text="Opcional (Ollama, OpenRouter, cores bil\u00edngues)",
                        foreground=MUTED_TEXT_COLOR,
                    )

    def _update_sample_button_label(self):
        btn = getattr(self, "btn_sample", None)
        if btn is None:
            return
        raw = (
            self.sample_count_var.get()
            if hasattr(self, "sample_count_var")
            else SAMPLE_PARAGRAPHS_DEFAULT
        )
        count = clamp_test_num(raw)
        btn.configure(text=f"Testar Amostra ({count})")

    def _update_glossary_status(self):
        lbl = getattr(self, "glossary_status_lbl", None)
        if lbl is None:
            return
        engine = self.engine_var.get() if hasattr(self, "engine_var") else ""
        caps = engine_capabilities(engine)
        path = (
            self.glossary_path_var.get().strip()
            if hasattr(self, "glossary_path_var")
            else ""
        )
        if not caps["glossary"]:
            lbl.configure(
                text="Dispon\u00edvel em OpenAI e Codex CLI",
                foreground=MUTED_TEXT_COLOR,
            )
            return
        if not path:
            lbl.configure(
                text="Opcional: arquivo 'termo -> tradu\u00e7\u00e3o'",
                foreground=MUTED_TEXT_COLOR,
            )
            return
        glossary, err = validate_glossary_file(path)
        if err:
            lbl.configure(text="Gloss\u00e1rio inv\u00e1lido", foreground="#b00020")
            return
        count = len(glossary) if glossary is not None else 0
        suffix = "termo v\u00e1lido" if count == 1 else "termos v\u00e1lidos"
        lbl.configure(text=f"{count} {suffix}", foreground="#1b6e2d")

    def _update_prompt_status(self):
        lbl = getattr(self, "prompt_status_lbl", None)
        if lbl is None:
            return
        engine = self.engine_var.get() if hasattr(self, "engine_var") else ""
        caps = engine_capabilities(engine)
        val = self.prompt_var.get().strip() if hasattr(self, "prompt_var") else ""
        if not caps["prompt"]:
            lbl.configure(
                text="Indispon\u00edvel neste motor", foreground=MUTED_TEXT_COLOR
            )
            return
        if not val or val == PROMPT_DEFAULT_LABEL:
            lbl.configure(
                text="Usando prompt padr\u00e3o do tradutor",
                foreground=MUTED_TEXT_COLOR,
            )
            return
        parsed, err = validate_prompt_input(val)
        if err:
            lbl.configure(
                text="Prompt inv\u00e1lido (requer {text})", foreground="#b00020"
            )
            return
        user_tpl = (parsed or {}).get("user", "")
        if "{language}" in user_tpl:
            msg = "Placeholders {text} e {language} v\u00e1lidos"
        else:
            msg = "Placeholder {text} v\u00e1lido"
        lbl.configure(text=msg, foreground="#1b6e2d")

    def _on_batch_api_toggle(self):
        TranslatorApp._save_prefs(self)
        TranslatorApp._update_quality_controls_for_engine(self)

    def _on_context_combo_selected(self, _event=None):
        if getattr(self, "_syncing_context_var", False):
            return
        label = (
            self.context_mode_label_var.get()
            if hasattr(self, "context_mode_label_var")
            else ""
        )
        canonical = normalize_context_mode(label)
        self._syncing_context_var = True
        try:
            if hasattr(self, "context_mode_var"):
                self.context_mode_var.set(canonical)
            if hasattr(self, "context_mode_label_var"):
                self.context_mode_label_var.set(context_mode_label(canonical))
        finally:
            self._syncing_context_var = False
        TranslatorApp._update_advanced_status(self)
        TranslatorApp._save_prefs(self)

    def _on_context_mode_var_change(self, *_args):
        if getattr(self, "_syncing_context_var", False):
            return
        raw = self.context_mode_var.get() if hasattr(self, "context_mode_var") else ""
        canonical = normalize_context_mode(raw)
        self._syncing_context_var = True
        try:
            if raw != canonical and hasattr(self, "context_mode_var"):
                self.context_mode_var.set(canonical)
            if hasattr(self, "context_mode_label_var"):
                self.context_mode_label_var.set(context_mode_label(canonical))
        finally:
            self._syncing_context_var = False
        TranslatorApp._update_advanced_status(self)
        TranslatorApp._save_prefs(self)

    def _chapter_filter_key(self, book_path):
        return os.path.normpath(str(book_path or "").strip()) if book_path else ""

    def _apply_chapter_filter_for_book(
        self, book_path, only_csv, exclude_csv, selected_count=0, total_count=0
    ):
        key = TranslatorApp._chapter_filter_key(self, book_path)
        filters = getattr(self, "_chapter_filters", None)
        if filters is None:
            filters = {}
            self._chapter_filters = filters
        if key:
            if only_csv or exclude_csv:
                filters[key] = {
                    "only": only_csv,
                    "exclude": exclude_csv,
                    "selected": int(selected_count or 0),
                    "total": int(total_count or 0),
                }
            else:
                filters.pop(key, None)
        if hasattr(self, "only_filelist_var"):
            self.only_filelist_var.set(only_csv)
        if hasattr(self, "exclude_filelist_var"):
            self.exclude_filelist_var.set(exclude_csv)
        TranslatorApp._sync_chapter_picker_state(self)

    def _resolve_chapter_filter_for_run(self, book_path, run_config=None):
        """Resolve (only_filelist, exclude_filelist) escopado ao livro EPUB em execucao."""
        if not is_epub_path(book_path):
            return None, None
        key = TranslatorApp._chapter_filter_key(self, book_path)
        filters = getattr(self, "_chapter_filters", None) or {}
        if key in filters:
            entry = filters[key]
            return entry.get("only") or None, entry.get("exclude") or None
        active_book = getattr(self, "_active_chapter_book", None)
        # Se ha filtros escopados ou o livro ativo e outro EPUB, nunca vazar
        # nomes internos de um livro para outro livro da fila.
        if active_book and active_book != key:
            return None, None
        if filters and key not in filters:
            return None, None
        if run_config is not None:
            return (
                run_config.only_filelist or None,
                run_config.exclude_filelist or None,
            )
        only_val = (
            self.only_filelist_var.get().strip()
            if hasattr(self, "only_filelist_var")
            else ""
        )
        exclude_val = (
            self.exclude_filelist_var.get().strip()
            if hasattr(self, "exclude_filelist_var")
            else ""
        )
        return only_val or None, exclude_val or None

    def _clear_chapter_filter(self):
        target_key = getattr(self, "_active_chapter_book", None)
        if target_key and hasattr(self, "_chapter_filters"):
            self._chapter_filters.pop(target_key, None)
        if hasattr(self, "only_filelist_var"):
            self.only_filelist_var.set("")
        if hasattr(self, "exclude_filelist_var"):
            self.exclude_filelist_var.set("")
        TranslatorApp._sync_chapter_picker_state(self)

    def _sync_chapter_picker_state(self):
        btn = getattr(self, "btn_epub_chapters", None)
        btn_clear = getattr(self, "btn_epub_chapters_clear", None)
        badge = getattr(self, "chapter_filter_badge_lbl", None)
        tooltip = getattr(self, "_chapter_picker_tooltip", None)
        if btn is None and badge is None and tooltip is None:
            return

        busy = bool(
            getattr(self, "_controls_locked", False)
            or TranslatorApp._is_busy(self)
            or getattr(self, "chapter_picker_loading", False)
        )
        queue_items = getattr(self, "book_queue", ())
        listbox = getattr(self, "queue_listbox", None)
        raw_sel = (
            listbox.curselection()
            if listbox is not None and hasattr(listbox, "curselection")
            else ()
        )
        target, reason = resolve_plan_preview_target(queue_items, raw_sel)
        target_key = (
            TranslatorApp._chapter_filter_key(self, target["path"])
            if target is not None
            else None
        )
        prev_book = getattr(self, "_active_chapter_book", None)
        filters = getattr(self, "_chapter_filters", None) or {}

        if target_key != prev_book:
            self._active_chapter_book = target_key
            if target_key and target_key in filters:
                entry = filters[target_key]
                if hasattr(self, "only_filelist_var"):
                    self.only_filelist_var.set(entry.get("only", ""))
                if hasattr(self, "exclude_filelist_var"):
                    self.exclude_filelist_var.set(entry.get("exclude", ""))
            else:
                if hasattr(self, "only_filelist_var"):
                    self.only_filelist_var.set("")
                if hasattr(self, "exclude_filelist_var"):
                    self.exclude_filelist_var.set("")

        entry = filters.get(target_key) if target_key else None
        has_filter = bool(entry and (entry.get("only") or entry.get("exclude")))

        if btn is not None:
            btn.configure(
                state=tk.NORMAL if (target is not None and not busy) else tk.DISABLED
            )
        if btn_clear is not None:
            btn_clear.configure(
                state=tk.NORMAL if (has_filter and not busy) else tk.DISABLED
            )
        if badge is not None:
            if target is None:
                badge.configure(text="Todos os cap\u00edtulos", foreground="#555555")
            elif has_filter:
                badge.configure(
                    text=format_chapter_filter_badge(
                        entry.get("selected", 0), entry.get("total", 0)
                    ),
                    foreground="#005cba",
                )
            else:
                badge.configure(text="Todos os cap\u00edtulos", foreground="#555555")
        if tooltip is not None:
            if busy:
                tooltip.set_text("Aguarde o processo atual terminar.")
            elif target is not None:
                tooltip.set_text(
                    "Selecionar cap\u00edtulos para traduzir em "
                    f"{os.path.basename(target['path'])}"
                )
            else:
                tooltip.set_text(
                    reason
                    or "Adicione um arquivo EPUB \u00e0 fila para selecionar cap\u00edtulos."
                )

    def _open_chapter_picker_dialog(self, book_path, chapters):
        only_val = (
            self.only_filelist_var.get().strip()
            if hasattr(self, "only_filelist_var")
            else ""
        )
        exclude_val = (
            self.exclude_filelist_var.get().strip()
            if hasattr(self, "exclude_filelist_var")
            else ""
        )
        dlg = EpubChapterPickerDialog(
            self,
            book_path,
            chapters=chapters,
            only_filelist=only_val,
            exclude_filelist=exclude_val,
        )
        self._chapter_picker_dialog = dlg
        self.wait_window(dlg)
        if dlg.result is not None:
            only_csv, exclude_csv, selected_count, total_count = dlg.result
            TranslatorApp._apply_chapter_filter_for_book(
                self,
                book_path,
                only_csv,
                exclude_csv,
                selected_count=selected_count,
                total_count=total_count,
            )

    def _finish_chapter_picker_load(self, book_path, chapters, err, status_msg=""):
        self.chapter_picker_loading = False
        if getattr(self, "_closing", False):
            return
        winfo_exists = getattr(self, "winfo_exists", None)
        if callable(winfo_exists):
            try:
                if not winfo_exists():
                    return
            except Exception:
                return

        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None and status_msg:
            try:
                current_text = (
                    progress_lbl.cget("text")
                    if hasattr(progress_lbl, "cget")
                    else status_msg
                )
                if current_text == status_msg:
                    progress_lbl.configure(text="")
            except Exception:
                pass

        TranslatorApp._sync_chapter_picker_state(self)

        if err is not None:
            messagebox.showerror(
                "Cap\u00edtulos (EPUB)",
                f"N\u00e3o foi poss\u00edvel ler os cap\u00edtulos do EPUB:\n{err}",
            )
            return

        TranslatorApp._open_chapter_picker_dialog(self, book_path, chapters)

    def open_chapter_picker(self):
        if (
            getattr(self, "_controls_locked", False)
            or TranslatorApp._is_busy(self)
            or getattr(self, "chapter_picker_loading", False)
            or getattr(self, "_closing", False)
        ):
            return
        listbox = getattr(self, "queue_listbox", None)
        raw_sel = (
            listbox.curselection()
            if listbox is not None and hasattr(listbox, "curselection")
            else ()
        )
        target, reason = resolve_plan_preview_target(
            getattr(self, "book_queue", ()), raw_sel
        )
        if target is None:
            messagebox.showinfo("Cap\u00edtulos (EPUB)", reason)
            return
        book_path = target["path"]

        if inspect_epub_chapters is _DEFAULT_INSPECT_EPUB_CHAPTERS:
            cached_chapters = get_cached_epub_chapters(book_path)
            if cached_chapters is not None:
                TranslatorApp._open_chapter_picker_dialog(
                    self, book_path, cached_chapters
                )
                return

        self.chapter_picker_loading = True
        TranslatorApp._sync_chapter_picker_state(self)
        status_msg = f"Lendo cap\u00edtulos do EPUB: {os.path.basename(book_path)}..."
        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None:
            try:
                progress_lbl.configure(text=status_msg)
            except Exception:
                pass

        inspect_fn = inspect_epub_chapters

        def work():
            chapters = None
            err = None
            try:
                chapters = inspect_fn(book_path)
            except Exception as exc:
                err = exc

            if getattr(self, "_closing", False):
                return
            try:
                self.after(
                    0,
                    lambda c=chapters, e=err: TranslatorApp._finish_chapter_picker_load(
                        self, book_path, c, e, status_msg=status_msg
                    ),
                )
            except RuntimeError:
                log_q = getattr(self, "log_queue", None)
                if log_q is not None:
                    log_q.put(
                        (
                            "chapter_picker_loaded",
                            book_path,
                            chapters,
                            err,
                            status_msg,
                        )
                    )
                else:
                    self.chapter_picker_loading = False
            except Exception:
                self.chapter_picker_loading = False

        threading.Thread(target=work, daemon=True).start()

    def _update_quality_controls_for_engine(self, engine=None):
        if engine is None:
            engine = self.engine_var.get() if hasattr(self, "engine_var") else ""
        caps = engine_capabilities(engine)
        locked = TranslatorApp._is_busy(self)

        glossary_state = tk.NORMAL if (caps["glossary"] and not locked) else tk.DISABLED
        for attr in (
            "glossary_entry",
            "btn_glossary_browse",
            "btn_glossary_edit",
            "btn_glossary_clear",
            "glossary_auto_chk",
        ):
            widget = getattr(self, attr, None)
            if widget is not None:
                widget.configure(state=glossary_state)

        prompt_state = tk.NORMAL if (caps["prompt"] and not locked) else tk.DISABLED
        for attr in (
            "prompt_combo",
            "btn_prompt_browse",
            "btn_prompt_edit",
            "btn_prompt_clear",
        ):
            widget = getattr(self, attr, None)
            if widget is not None:
                widget.configure(state=prompt_state)

        batch_chk = getattr(self, "batch_api_chk", None)
        if batch_chk is not None:
            batch_chk.configure(
                state=tk.NORMAL if (caps["batch_api"] and not locked) else tk.DISABLED
            )

        batch_active = bool(
            caps["batch_api"]
            and hasattr(self, "batch_api_var")
            and self.batch_api_var.get()
        )
        context_combo = getattr(self, "context_mode_combo", None)
        if context_combo is not None:
            allowed_modes = available_context_modes(engine)
            context_combo.configure(
                values=[CONTEXT_MODE_LABELS[m] for m in allowed_modes]
            )
            current_ctx = (
                normalize_context_mode(self.context_mode_var.get())
                if hasattr(self, "context_mode_var")
                else CONTEXT_MODE_OFF
            )
            if current_ctx not in allowed_modes:
                self._syncing_context_var = True
                try:
                    if hasattr(self, "context_mode_var"):
                        self.context_mode_var.set(CONTEXT_MODE_OFF)
                    if hasattr(self, "context_mode_label_var"):
                        self.context_mode_label_var.set(
                            context_mode_label(CONTEXT_MODE_OFF)
                        )
                finally:
                    self._syncing_context_var = False
            elif hasattr(self, "context_mode_label_var"):
                self._syncing_context_var = True
                try:
                    self.context_mode_label_var.set(context_mode_label(current_ctx))
                finally:
                    self._syncing_context_var = False
            ctx_enabled = caps["context"] and not batch_active and not locked
            context_combo.configure(state="readonly" if ctx_enabled else tk.DISABLED)

        sample_spin = getattr(self, "sample_count_spin", None)
        if sample_spin is not None:
            sample_spin.configure(
                state=(
                    tk.NORMAL
                    if (caps["sample_preview"] and not locked)
                    else tk.DISABLED
                )
            )

        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_sample", None),
            caps["sample_preview"] and not locked,
            active_bg=ACTION_BTN_SAMPLE_BG,
            active_fg=ACTION_BTN_SAMPLE_FG,
        )

        btn_retranslate = getattr(self, "btn_retranslate_epub", None)
        if btn_retranslate is not None:
            btn_retranslate.configure(
                state=(
                    tk.NORMAL
                    if (caps["retranslate_epub"] and not locked)
                    else tk.DISABLED
                )
            )
        retranslate_tooltip = getattr(self, "_retranslate_tooltip", None)
        if retranslate_tooltip is not None:
            if not caps["retranslate_epub"]:
                retranslate_tooltip.set_text(
                    "A retradu\u00e7\u00e3o seletiva (--retranslate) n\u00e3o est\u00e1 dispon\u00edvel para o Antigravity CLI."
                )
            elif locked:
                retranslate_tooltip.set_text("Aguarde o processo atual terminar.")
            else:
                retranslate_tooltip.set_text(
                    "Retraduzir um par\u00e1grafo ou trecho espec\u00edfico em um EPUB bil\u00edngue (--retranslate)."
                )

        compat_lbl = getattr(self, "quality_compat_lbl", None)
        if compat_lbl is not None:
            if caps["is_antigravity"]:
                compat_lbl.configure(
                    text="Antigravity CLI n\u00e3o suporta gloss\u00e1rio, prompt personalizado, contexto, pr\u00e9via de amostra nem retradu\u00e7\u00e3o de EPUB."
                )
            elif caps["is_google"]:
                compat_lbl.configure(
                    text="Google Tradutor n\u00e3o suporta gloss\u00e1rio, prompt personalizado nem contexto."
                )
            elif caps["batch_api"]:
                if batch_active:
                    compat_lbl.configure(
                        text="Claude Batch API (-50%) desativa o contexto (--use_context); gloss\u00e1rio dispon\u00edvel em OpenAI e Codex."
                    )
                else:
                    compat_lbl.configure(
                        text="Claude suporta prompt personalizado, contexto e Anthropic Batch API (50% de desconto); gloss\u00e1rio dispon\u00edvel em OpenAI e Codex."
                    )
            elif not caps["glossary"]:
                compat_lbl.configure(
                    text="Este motor suporta prompt personalizado e contexto (janela anterior); gloss\u00e1rio dispon\u00edvel em OpenAI e Codex."
                )
            else:
                compat_lbl.configure(
                    text="Gloss\u00e1rio, prompt personalizado e contexto dispon\u00edveis para este motor."
                )

        TranslatorApp._update_glossary_status(self)
        TranslatorApp._update_prompt_status(self)
        TranslatorApp._update_sample_button_label(self)
        TranslatorApp._update_advanced_status(self)
        TranslatorApp._sync_chapter_picker_state(self)

    def _set_action_button_state(self, btn, enabled, *, active_bg, active_fg):
        if btn is None:
            return
        if enabled:
            btn.configure(
                state=tk.NORMAL,
                bg=active_bg,
                fg=active_fg,
                cursor="hand2",
            )
        else:
            btn.configure(
                state=tk.DISABLED,
                bg=ACTION_BTN_DISABLED_BG,
                fg=ACTION_BTN_DISABLED_FG,
                disabledforeground=ACTION_BTN_DISABLED_FG,
                cursor="arrow",
            )

    def _sync_plan_preview_button_state(self):
        btn = getattr(self, "btn_plan_preview", None)
        tooltip = getattr(self, "_plan_preview_tooltip", None)
        if btn is None and tooltip is None:
            return
        busy = bool(
            getattr(self, "_controls_locked", False) or TranslatorApp._is_busy(self)
        )
        if busy:
            if btn is not None:
                TranslatorApp._set_action_button_state(
                    self,
                    btn,
                    False,
                    active_bg=ACTION_BTN_PLAN_BG,
                    active_fg=ACTION_BTN_PLAN_FG,
                )
            if tooltip is not None:
                tooltip.set_text("Aguarde o processo atual terminar.")
            return

        queue_items = getattr(self, "book_queue", ())
        listbox = getattr(self, "queue_listbox", None)
        raw_sel = (
            listbox.curselection()
            if listbox is not None and hasattr(listbox, "curselection")
            else ()
        )
        target, reason = resolve_plan_preview_target(queue_items, raw_sel)
        enabled = target is not None
        if btn is not None:
            TranslatorApp._set_action_button_state(
                self,
                btn,
                enabled,
                active_bg=ACTION_BTN_PLAN_BG,
                active_fg=ACTION_BTN_PLAN_FG,
            )
        if tooltip is not None:
            if enabled:
                tooltip.set_text(
                    "Visualizar plano sem custo (--plan-dry-run): "
                    f"{os.path.basename(target['path'])}"
                )
            else:
                tooltip.set_text(reason)

    def _sync_queue_toolbar_state(self):
        TranslatorApp._sync_plan_preview_button_state(self)
        TranslatorApp._sync_chapter_picker_state(self)
        if not getattr(self, "_queue_action_buttons", None):
            return
        locked = bool(
            getattr(self, "_controls_locked", False) or TranslatorApp._is_busy(self)
        )
        if locked:
            for btn in self._queue_action_buttons:
                btn.configure(state=tk.DISABLED)
            return

        if getattr(self, "btn_add_files", None) is None:
            for btn in self._queue_action_buttons:
                btn.configure(state=tk.NORMAL)
            return

        queue_items = getattr(self, "book_queue", ())
        total = len(queue_items)
        listbox = getattr(self, "queue_listbox", None)
        raw_sel = (
            listbox.curselection()
            if listbox is not None and hasattr(listbox, "curselection")
            else ()
        )
        sel = tuple(i for i in raw_sel if 0 <= i < total)
        single_idx = sel[0] if len(sel) == 1 else None
        is_single_pdf = single_idx is not None and pej.is_pdf(
            queue_items[single_idx].get("path", "")
        )

        self.btn_add_files.configure(state=tk.NORMAL)
        self.btn_remove_selected.configure(
            state=tk.NORMAL if len(sel) >= 1 else tk.DISABLED
        )
        self.btn_clear_queue.configure(state=tk.NORMAL if total > 0 else tk.DISABLED)
        self.btn_pdf_epub.configure(state=tk.NORMAL if is_single_pdf else tk.DISABLED)
        self.btn_move_up.configure(
            state=(
                tk.NORMAL
                if (single_idx is not None and single_idx > 0)
                else tk.DISABLED
            )
        )
        self.btn_move_down.configure(
            state=(
                tk.NORMAL
                if (single_idx is not None and single_idx < total - 1)
                else tk.DISABLED
            )
        )

    def _sync_completed_toolbar_state(self):
        if not getattr(self, "_completed_action_buttons", None):
            return
        items = getattr(self, "completed_books", ())
        total = len(items)
        listbox = getattr(self, "completed_listbox", None)
        raw_sel = (
            listbox.curselection()
            if listbox is not None and hasattr(listbox, "curselection")
            else ()
        )
        sel = tuple(i for i in raw_sel if 0 <= i < total)
        has_sel = len(sel) >= 1
        uploading = bool(getattr(self, "gdrive_uploading", False))

        self.btn_open_completed_folder.configure(
            state=tk.NORMAL if has_sel else tk.DISABLED
        )
        self.btn_open_completed_file.configure(
            state=tk.NORMAL if has_sel else tk.DISABLED
        )
        self.btn_gdrive_upload.configure(
            state=tk.NORMAL if (has_sel and not uploading) else tk.DISABLED
        )
        self.btn_deliver_completed.configure(
            state=tk.NORMAL if has_sel else tk.DISABLED
        )
        self.btn_remove_completed.configure(state=tk.NORMAL if has_sel else tk.DISABLED)
        self.btn_clear_completed.configure(
            state=tk.NORMAL if total > 0 else tk.DISABLED
        )

    def _on_queue_item_activate(self, _event=None):
        if TranslatorApp._is_busy(self):
            return "break"
        sel = self.queue_listbox.curselection()
        if len(sel) != 1:
            return "break"
        idx = sel[0]
        if not (0 <= idx < len(self.book_queue)):
            return "break"
        if not pej.is_pdf(self.book_queue[idx].get("path", "")):
            return "break"
        self.open_pdf_epub_dialog()
        return "break"

    def _set_controls_locked(self, locked):
        self._controls_locked = bool(locked)
        state = tk.DISABLED if locked else tk.NORMAL
        if getattr(self, "_queue_action_buttons", None):
            TranslatorApp._sync_queue_toolbar_state(self)
        engine_combo = getattr(self, "engine_combo", None)
        if engine_combo is not None:
            engine_combo.configure(state=tk.DISABLED if locked else "readonly")
        for attr in (
            "lang_entry",
            "deliver_entry",
            "btn_deliver_dir",
            "gdrive_folder_entry",
            "api_base_entry",
            "proxy_entry",
            "provider_combo",
            "translation_color_entry",
            "btn_translation_color_clear",
            "translation_style_combo",
            "btn_reset_advanced",
        ):
            widget = getattr(self, attr, None)
            if widget is not None:
                widget.configure(state=state)
        for btn in getattr(self, "_color_swatch_buttons", ()):
            btn.configure(state=state)
        for chk in getattr(self, "_option_checkbuttons", ()):
            chk.configure(state=state)
        if locked:
            for attr in (
                "key_entry",
                "btn_toggle_key",
                "model_combo",
                "effort_combo",
                "glossary_entry",
                "btn_glossary_browse",
                "btn_glossary_edit",
                "btn_glossary_clear",
                "glossary_auto_chk",
                "prompt_combo",
                "btn_prompt_browse",
                "btn_prompt_edit",
                "btn_prompt_clear",
                "batch_api_chk",
                "sample_count_spin",
                "context_mode_combo",
                "btn_epub_chapters",
                "btn_epub_chapters_clear",
                "btn_retranslate_epub",
                "source_lang_combo",
                "parallel_workers_spin",
                "temperature_entry",
                "translate_tags_entry",
                "exclude_translate_tags_entry",
                "btn_exclude_tags_preset",
            ):
                widget = getattr(self, attr, None)
                if widget is not None:
                    widget.configure(state=tk.DISABLED)
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_sample", None),
                False,
                active_bg=ACTION_BTN_SAMPLE_BG,
                active_fg=ACTION_BTN_SAMPLE_FG,
            )
            TranslatorApp._sync_plan_preview_button_state(self)
            TranslatorApp._sync_chapter_picker_state(self)
        else:
            on_engine_change = getattr(self, "on_engine_change", None)
            if callable(on_engine_change):
                on_engine_change()
            else:
                btn_retranslate = getattr(self, "btn_retranslate_epub", None)
                if btn_retranslate is not None:
                    engine = (
                        self.engine_var.get() if hasattr(self, "engine_var") else ""
                    )
                    btn_retranslate.configure(
                        state=(
                            tk.NORMAL
                            if engine_capabilities(engine)["retranslate_epub"]
                            else tk.DISABLED
                        )
                    )
            TranslatorApp._sync_plan_preview_button_state(self)
            TranslatorApp._sync_chapter_picker_state(self)

    def _set_progress_bar(self, *, mode="determinate", value=0, running=False):
        bar = getattr(self, "progress_bar", None)
        if bar is None:
            return
        if mode == "indeterminate":
            bar.configure(mode="indeterminate")
            if running:
                bar.start(12)
            else:
                bar.stop()
        else:
            bar.stop()
            clamped = max(0, min(100, value))
            bar.configure(mode="determinate", maximum=100, value=clamped)

    def _build_run_config(self) -> RunConfig:
        def _get_str(attr, default=""):
            var = getattr(self, attr, None)
            if var is None:
                return default
            val = var.get() if hasattr(var, "get") else var
            return str(val).strip() if val is not None else default

        def _get_bool(attr, default=False):
            var = getattr(self, attr, None)
            if var is None:
                return default
            val = var.get() if hasattr(var, "get") else var
            return bool(val)

        engine_var = getattr(self, "engine_var", None)
        engine = (
            engine_var.get()
            if engine_var is not None and hasattr(engine_var, "get")
            else str(engine_var or "")
        )
        raw_prompt = _get_str("prompt_var", "")
        if raw_prompt == PROMPT_DEFAULT_LABEL:
            raw_prompt = ""
        raw_provider = _get_str("provider_var", "")
        if raw_provider == PROVIDER_DEFAULT_LABEL:
            raw_provider = ""
        raw_style = _get_str("translation_style_var", "")
        if raw_style == TRANSLATION_STYLE_DEFAULT_LABEL:
            raw_style = ""

        def _get_opt_int(attr):
            raw = _get_str(attr, "")
            if not raw:
                return None
            try:
                return int(raw)
            except ValueError:
                return None

        return RunConfig(
            engine=engine,
            lang=_get_str("lang_var", "pt-br") or "pt-br",
            api_key=_get_str("key_var", ""),
            model=_get_str("model_var", ""),
            effort=_get_str("effort_var", ""),
            deliver_dir=_get_str("deliver_dir", ""),
            single_mode=_get_bool("single_var", False),
            resume_wanted=_get_bool("resume_var", False),
            continue_on_error=_get_bool("continue_on_error_var", True),
            cleanup=_get_bool("cleanup_var", False),
            gdrive_upload=_get_bool("gdrive_var", False),
            gdrive_folder_id=TranslatorApp._get_gdrive_folder_id(self),
            glossary_path=_get_str("glossary_path_var", ""),
            glossary_auto=_get_bool("glossary_auto_var", False),
            prompt_arg=raw_prompt,
            test_num=clamp_test_num(_get_str("sample_count_var", "")),
            batch_api=_get_bool("batch_api_var", False),
            only_filelist=_get_str("only_filelist_var", ""),
            exclude_filelist=_get_str("exclude_filelist_var", ""),
            translate_tags=_get_str("translate_tags_var", ""),
            exclude_translate_tags=_get_str("exclude_translate_tags_var", ""),
            context_mode=normalize_context_mode(_get_str("context_mode_var", "")),
            accumulated_num=_get_opt_int("accumulated_num_var"),
            max_batch_units=_get_opt_int("max_batch_units_var"),
            api_base=_get_str("api_base_var", ""),
            proxy=_get_str("proxy_var", ""),
            provider=raw_provider,
            translation_color=_get_str("translation_color_var", ""),
            translation_style=raw_style,
            source_lang=normalize_source_lang(
                _get_str("source_lang_var", SOURCE_LANG_DEFAULT)
            ),
            parallel_workers=clamp_parallel_workers(
                _get_str("parallel_workers_var", str(PARALLEL_WORKERS_DEFAULT))
            ),
            temperature=_get_str("temperature_var", TEMPERATURE_DEFAULT),
        )

    # ------------------------------------------------------------------
    # Gerenciamento da fila
    # ------------------------------------------------------------------
    def add_files(self):
        if TranslatorApp._is_busy(self):
            return
        types = [
            (
                "Livros e Documentos (*.epub;*.pdf;*.txt;*.md;*.srt)",
                "*.epub;*.pdf;*.txt;*.md;*.srt",
            ),
            ("ePub (*.epub)", "*.epub"),
            ("PDF (*.pdf)", "*.pdf"),
            ("Texto / Markdown (*.txt;*.md)", "*.txt;*.md"),
            ("Legendas (*.srt)", "*.srt"),
            ("Todos os Arquivos (*.*)", "*.*"),
        ]
        chosen = filedialog.askopenfilenames(
            title="Escolha um ou mais livros para traduzir em sequ\u00eancia",
            filetypes=types,
            initialdir=self.last_dir,
        )
        if not chosen:
            return
        first_chosen_dir = os.path.dirname(chosen[0])
        if os.path.isdir(first_chosen_dir):
            self.last_dir = first_chosen_dir
            save_last_dir(self.last_dir)
        existing = {item["path"] for item in self.book_queue}
        for path in chosen:
            if path in existing:
                continue
            self.book_queue.append(
                {"path": path, "status": STATUS_PENDENTE, "percent": None}
            )
            existing.add(path)
        save_queue_state(self.book_queue)
        self._refresh_queue_view()

    def _sync_pause_state(self):
        has_paused = any(
            item.get("status") == STATUS_PAUSADO for item in self.book_queue
        )
        if not has_paused:
            self.paused = False

    def remove_selected(self):
        if self.queue_running or getattr(self, "queue_checking", False):
            return
        selected = set(self.queue_listbox.curselection())
        if not selected:
            return
        selected_items = [
            item for i, item in enumerate(self.book_queue) if i in selected
        ]
        if not selected_items:
            return
        has_paused = any(
            item.get("status") == STATUS_PAUSADO for item in selected_items
        )
        has_pdf_settings = any(
            pdf_epub_item_settings(item) is not None for item in selected_items
        )
        if has_paused or has_pdf_settings:
            count = len(selected_items)
            if has_paused and has_pdf_settings:
                detail = (
                    "O progresso pausado e as configura\u00e7\u00f5es de PDF "
                    "ser\u00e3o descartados."
                )
            elif has_paused:
                detail = "O progresso pausado ser\u00e1 descartado."
            else:
                detail = "As configura\u00e7\u00f5es de PDF ser\u00e3o descartadas."
            if count == 1:
                prompt = f"Deseja remover 1 livro selecionado da fila? {detail}"
            else:
                prompt = f"Deseja remover {count} livros selecionados da fila? {detail}"
            if not messagebox.askyesno("Confirmar", prompt, default=messagebox.NO):
                return
            if self.queue_running or getattr(self, "queue_checking", False):
                return
        removed_keys = {
            TranslatorApp._chapter_filter_key(self, item.get("path", ""))
            for item in selected_items
        }
        if hasattr(self, "_chapter_filters"):
            for key in removed_keys:
                self._chapter_filters.pop(key, None)
        self.book_queue = [
            item for i, item in enumerate(self.book_queue) if i not in selected
        ]
        self.queue_listbox.selection_clear(0, tk.END)
        TranslatorApp._sync_pause_state(self)
        save_queue_state(self.book_queue)
        self._refresh_queue_view()
        update_label = getattr(self, "_update_run_button_label", None)
        if callable(update_label):
            update_label()

    def _get_gdrive_folder_id(self):
        var = getattr(self, "gdrive_folder_id_var", None)
        if var is not None and hasattr(var, "get"):
            val = str(var.get() or "").strip()
            if val:
                return val
        return get_gdrive_folder_id()

    def _current_prefs(self):
        def _str_val(attr, default):
            var = getattr(self, attr, None)
            if var is not None and hasattr(var, "get"):
                return str(var.get() or "").strip()
            return default

        prompt_val = _str_val("prompt_var", "")
        if prompt_val == PROMPT_DEFAULT_LABEL:
            prompt_val = ""
        provider_val = _str_val("provider_var", "")
        if provider_val == PROVIDER_DEFAULT_LABEL:
            provider_val = ""
        style_val = _str_val("translation_style_var", "")
        if style_val == TRANSLATION_STYLE_DEFAULT_LABEL:
            style_val = ""
        return {
            "engine": _str_val("engine_var", DEFAULT_GUI_PREFS["engine"]),
            "model": _str_val("model_var", DEFAULT_GUI_PREFS["model"]),
            "effort": _str_val("effort_var", DEFAULT_GUI_PREFS["effort"]),
            "lang": _str_val("lang_var", DEFAULT_GUI_PREFS["lang"])
            or DEFAULT_GUI_PREFS["lang"],
            "deliver_dir": _str_val("deliver_dir", DEFAULT_GUI_PREFS["deliver_dir"]),
            "single_var": bool(self.single_var.get()),
            "resume_var": bool(self.resume_var.get()),
            "continue_on_error_var": bool(self.continue_on_error_var.get()),
            "cleanup_var": bool(self.cleanup_var.get()),
            "gdrive_var": bool(self.gdrive_var.get()),
            "gdrive_folder_id": _str_val("gdrive_folder_id_var", ""),
            "glossary_path": _str_val("glossary_path_var", ""),
            "glossary_auto": bool(
                self.glossary_auto_var.get()
                if hasattr(self, "glossary_auto_var")
                else False
            ),
            "prompt_arg": prompt_val,
            "test_num": clamp_test_num(
                _str_val("sample_count_var", str(SAMPLE_PARAGRAPHS_DEFAULT))
            ),
            "batch_api": bool(
                self.batch_api_var.get() if hasattr(self, "batch_api_var") else False
            ),
            "api_base": _str_val("api_base_var", ""),
            "proxy": _str_val("proxy_var", ""),
            "provider": provider_val,
            "translation_color": _str_val("translation_color_var", ""),
            "translation_style": style_val,
            "context_mode": normalize_context_mode(
                _str_val("context_mode_var", DEFAULT_GUI_PREFS["context_mode"])
            ),
            "source_lang": normalize_source_lang(
                _str_val("source_lang_var", DEFAULT_GUI_PREFS["source_lang"])
            ),
            "parallel_workers": clamp_parallel_workers(
                _str_val("parallel_workers_var", str(PARALLEL_WORKERS_DEFAULT))
            ),
            "temperature": _str_val("temperature_var", TEMPERATURE_DEFAULT),
            "translate_tags": _str_val("translate_tags_var", ""),
            "exclude_translate_tags": _str_val("exclude_translate_tags_var", ""),
        }

    def _save_prefs(self):
        if getattr(self, "_loading_prefs", False):
            return
        if not all(
            hasattr(self, attr)
            for attr in (
                "single_var",
                "resume_var",
                "continue_on_error_var",
                "cleanup_var",
                "gdrive_var",
            )
        ):
            return
        save_prefs(TranslatorApp._current_prefs(self))

    def _on_gdrive_folder_id_change(self, *_args):
        TranslatorApp._save_prefs(self)

    def _on_cleanup_toggle(self):
        if self.cleanup_var.get() and not getattr(
            self, "_cleanup_warning_shown", False
        ):
            self._cleanup_warning_shown = True
            messagebox.showwarning(
                "Aviso — Exclus\u00e3o Permanente",
                "Aten\u00e7\u00e3o: ao concluir a tradu\u00e7\u00e3o, o livro original e os arquivos "
                "tempor\u00e1rios ser\u00e3o apagados permanentemente do disco via os.remove "
                "(sem enviar para a Lixeira).",
            )
        TranslatorApp._save_prefs(self)

    def clear_queue(self):
        if (
            self.queue_running
            or getattr(self, "queue_checking", False)
            or not self.book_queue
        ):
            return
        total = len(self.book_queue)
        if total == 1:
            prompt = (
                "Deseja limpar 1 livro da fila? "
                "O progresso pausado e as configura\u00e7\u00f5es de PDF ser\u00e3o descartados."
            )
        else:
            prompt = (
                f"Deseja limpar todos os {total} livros da fila? "
                "O progresso pausado e as configura\u00e7\u00f5es de PDF ser\u00e3o descartados."
            )
        if not messagebox.askyesno("Confirmar", prompt, default=messagebox.NO):
            return
        self.book_queue = []
        if hasattr(self, "_chapter_filters"):
            self._chapter_filters.clear()
        self._active_chapter_book = None
        if hasattr(self, "only_filelist_var"):
            self.only_filelist_var.set("")
        if hasattr(self, "exclude_filelist_var"):
            self.exclude_filelist_var.set("")
        TranslatorApp._sync_pause_state(self)
        save_queue_state(self.book_queue)
        self._refresh_queue_view()
        self._update_run_button_label()

    def move_up(self):
        if self.queue_running or getattr(self, "queue_checking", False):
            return
        sel = self.queue_listbox.curselection()
        if len(sel) != 1 or sel[0] == 0:
            return
        i = sel[0]
        self.book_queue[i - 1], self.book_queue[i] = (
            self.book_queue[i],
            self.book_queue[i - 1],
        )
        save_queue_state(self.book_queue)
        self._refresh_queue_view()
        self.queue_listbox.selection_clear(0, tk.END)
        self.queue_listbox.selection_set(i - 1)
        self.queue_listbox.activate(i - 1)
        self.queue_listbox.see(i - 1)
        TranslatorApp._sync_queue_toolbar_state(self)

    def move_down(self):
        if self.queue_running or getattr(self, "queue_checking", False):
            return
        sel = self.queue_listbox.curselection()
        if len(sel) != 1 or sel[0] >= len(self.book_queue) - 1:
            return
        i = sel[0]
        self.book_queue[i + 1], self.book_queue[i] = (
            self.book_queue[i],
            self.book_queue[i + 1],
        )
        save_queue_state(self.book_queue)
        self._refresh_queue_view()
        self.queue_listbox.selection_clear(0, tk.END)
        self.queue_listbox.selection_set(i + 1)
        self.queue_listbox.activate(i + 1)
        self.queue_listbox.see(i + 1)
        TranslatorApp._sync_queue_toolbar_state(self)

    def _update_queue_row(self, idx):
        listbox = getattr(self, "queue_listbox", None)
        if listbox is None or not (0 <= idx < len(self.book_queue)):
            return
        if listbox.size() != len(self.book_queue):
            self._refresh_queue_view()
            return
        was_selected = listbox.selection_includes(idx)
        prev_yview = listbox.yview()
        item = self.book_queue[idx]
        text = format_queue_item(item)
        listbox.delete(idx)
        listbox.insert(idx, text)
        if hasattr(listbox, "itemconfig"):
            if item.get("status") == STATUS_ERRO:
                listbox.itemconfig(idx, fg="#ba1a1a")
            elif item.get("status") == STATUS_CANCELADO:
                listbox.itemconfig(idx, fg="#5f5e5e")
        if was_selected:
            listbox.selection_set(idx)
        if prev_yview:
            listbox.yview_moveto(prev_yview[0])

    def _refresh_queue_view(self):
        prev_selection = (
            self.queue_listbox.curselection()
            if hasattr(self.queue_listbox, "curselection")
            else ()
        )
        prev_yview = (
            self.queue_listbox.yview() if hasattr(self.queue_listbox, "yview") else None
        )
        self.queue_listbox.delete(0, tk.END)
        for item in self.book_queue:
            self.queue_listbox.insert(tk.END, format_queue_item(item))
            if hasattr(self.queue_listbox, "itemconfig") and hasattr(
                self.queue_listbox, "size"
            ):
                idx = self.queue_listbox.size() - 1
                if item.get("status") == STATUS_ERRO:
                    self.queue_listbox.itemconfig(idx, fg="#ba1a1a")
                elif item.get("status") == STATUS_CANCELADO:
                    self.queue_listbox.itemconfig(idx, fg="#5f5e5e")
        total = len(self.book_queue)
        if hasattr(self.queue_listbox, "selection_set"):
            for idx in prev_selection:
                if 0 <= idx < total:
                    self.queue_listbox.selection_set(idx)
        if prev_yview and hasattr(self.queue_listbox, "yview_moveto"):
            self.queue_listbox.yview_moveto(prev_yview[0])
        if total == 0:
            self.queue_summary_lbl.configure(text="Fila vazia.")
        else:
            self.queue_summary_lbl.configure(text=f"{total} livro(s) na fila.")
        try:
            self.notebook.tab(
                self.tab_queue,
                text=f" \U0001f4d6 Fila de Tradu\u00e7\u00e3o ({total}) ",
            )
        except Exception:
            pass
        TranslatorApp._sync_queue_toolbar_state(self)
        TranslatorApp._update_advanced_status(self)

    def _update_run_button_label(self):
        has_paused = any(
            item.get("status") == STATUS_PAUSADO for item in self.book_queue
        )
        if self.paused or has_paused:
            self.btn_run.configure(text="\u23f5 CONTINUAR FILA")
        else:
            self.btn_run.configure(text="\u25b6 INICIAR FILA DE TRADU\u00c7\u00c3O")

    def _refresh_completed_view(self):
        self.completed_listbox.delete(0, tk.END)
        for item in self.completed_books:
            name = item.get("name") or os.path.basename(item.get("path", ""))
            date = item.get("completed_at", "")
            suffix = f"  [{date}]" if date else ""
            self.completed_listbox.insert(tk.END, f"\u2714  {name}{suffix}")
        total = len(self.completed_books)
        if total == 0:
            self.completed_summary_lbl.configure(
                text="Nenhum livro conclu\u00eddo ainda."
            )
        else:
            self.completed_summary_lbl.configure(
                text=f"{total} livro(s) traduzido(s) com sucesso."
            )
        try:
            self.notebook.tab(
                self.tab_completed, text=f" \u2705 Livros Conclu\u00eddos ({total}) "
            )
        except Exception:
            pass
        TranslatorApp._sync_completed_toolbar_state(self)

    def open_completed_folder(self):
        sel = self.completed_listbox.curselection()
        if not sel:
            messagebox.showinfo(
                "Aviso", "Selecione um livro na lista de conclu\u00eddos."
            )
            return
        item = self.completed_books[sel[0]]
        path = item.get("path")
        if path and os.path.exists(path):
            norm = os.path.normpath(path)
            subprocess.run(["explorer", f"/select,{norm}"], check=False)
        elif path and os.path.isdir(os.path.dirname(path)):
            subprocess.run(
                ["explorer", os.path.normpath(os.path.dirname(path))], check=False
            )
        else:
            messagebox.showerror(
                "Erro", f"Arquivo n\u00e3o encontrado no disco:\n{path}"
            )

    def upload_selected_completed_to_gdrive(self):
        if getattr(self, "gdrive_uploading", False):
            return
        sel = self.completed_listbox.curselection()
        if not sel:
            messagebox.showinfo(
                "Aviso",
                "Selecione um livro na lista de concluídos para enviar ao Google Drive.",
            )
            return
        folder_id = TranslatorApp._get_gdrive_folder_id(self)
        if not folder_id:
            msg = (
                "Configure o ID da pasta em 'Pasta Google Drive (ID):' nas op\u00e7\u00f5es "
                f"ou defina a vari\u00e1vel de ambiente {GDRIVE_FOLDER_ID_ENV} "
                "antes de enviar arquivos para o Google Drive."
            )
            self.log(f"\n[AVISO GDRIVE] {msg}\n")
            messagebox.showwarning("Google Drive n\u00e3o configurado", msg)
            return
        idx = int(sel[0])
        if 0 <= idx < len(self.completed_books):
            item = self.completed_books[idx]
            path = item.get("path") or item.get("translated_path")
            if path and os.path.isfile(path):
                log_queue = getattr(self, "log_queue", None)
                if log_queue is None:
                    ok = upload_to_gdrive(
                        path, folder_id=folder_id, log_callback=self.log
                    )
                    TranslatorApp._on_gdrive_upload_done(self, path, ok)
                    return

                self.gdrive_uploading = True
                if getattr(self, "_completed_action_buttons", None):
                    TranslatorApp._sync_completed_toolbar_state(self)
                else:
                    btn = getattr(self, "btn_gdrive_upload", None)
                    if btn is not None:
                        btn.configure(state=tk.DISABLED)
                summary_lbl = getattr(self, "completed_summary_lbl", None)
                if summary_lbl is not None:
                    summary_lbl.configure(
                        text=f"Enviando '{os.path.basename(path)}' para o Google Drive..."
                    )

                def work():
                    ok = False
                    try:
                        ok = upload_to_gdrive(
                            path, folder_id=folder_id, log_callback=self.log
                        )
                    finally:
                        log_queue.put(("gdrive_upload_done", path, ok))

                threading.Thread(target=work, daemon=True).start()
            else:
                messagebox.showerror(
                    "Erro", "Arquivo traduzido não encontrado no disco."
                )

    def _on_gdrive_upload_done(self, path, ok):
        self.gdrive_uploading = False
        if getattr(self, "_completed_action_buttons", None):
            TranslatorApp._sync_completed_toolbar_state(self)
        else:
            btn = getattr(self, "btn_gdrive_upload", None)
            if btn is not None:
                btn.configure(state=tk.NORMAL)
        refresh = getattr(self, "_refresh_completed_view", None)
        if callable(refresh):
            refresh()
        if ok:
            messagebox.showinfo(
                "Sucesso",
                f"Livro enviado com sucesso para o Google Drive!\n{os.path.basename(path)}",
            )
        else:
            messagebox.showwarning(
                "Aviso",
                "O upload não pôde ser concluído. Verifique o console de progresso.",
            )

    def open_completed_file(self):
        sel = self.completed_listbox.curselection()
        if not sel:
            messagebox.showinfo(
                "Aviso", "Selecione um livro na lista de conclu\u00eddos."
            )
            return
        item = self.completed_books[sel[0]]
        path = item.get("path")
        if path and os.path.exists(path):
            try:
                os.startfile(os.path.normpath(path))
            except Exception as err:
                messagebox.showerror(
                    "Erro", f"N\u00e3o foi poss\u00edvel abrir o arquivo:\n{err}"
                )
        else:
            messagebox.showerror(
                "Erro", f"Arquivo n\u00e3o encontrado no disco:\n{path}"
            )

    def remove_completed_selected(self):
        sel = self.completed_listbox.curselection()
        if not sel:
            return
        i = sel[0]
        if 0 <= i < len(self.completed_books):
            self.completed_books.pop(i)
            save_completed_state(self.completed_books)
            self._refresh_completed_view()

    def clear_completed(self):
        if not self.completed_books:
            return
        if messagebox.askyesno(
            "Confirmar",
            "Deseja limpar o hist\u00f3rico de livros conclu\u00eddos?\n(Os arquivos traduzidos no disco N\u00c3O ser\u00e3o apagados)",
            default=messagebox.NO,
        ):
            self.completed_books = []
            save_completed_state(self.completed_books)
            self._refresh_completed_view()

    def on_close(self):
        gdrive_uploading = bool(getattr(self, "gdrive_uploading", False))
        gdrive_note = (
            "\n\nUm envio para o Google Drive tamb\u00e9m est\u00e1 em andamento "
            "e ser\u00e1 interrompido."
            if gdrive_uploading
            else ""
        )
        if self.queue_running:
            if not messagebox.askyesno(
                "Fechar aplicativo",
                "A fila de tradu\u00e7\u00e3o ainda est\u00e1 em andamento.\n\n"
                "Deseja pausar o progresso atual e fechar o aplicativo?\n"
                "(Seus livros pendentes e pausados continuar\u00e3o salvos ao reabrir)"
                f"{gdrive_note}",
                default=messagebox.NO,
            ):
                return
            self.pause_requested = True
            proc = getattr(self, "running_proc", None)
            if proc and proc.poll() is None:
                progress_lbl = getattr(self, "progress_lbl", None)
                if progress_lbl is not None:
                    try:
                        progress_lbl.configure(text="Pausando e salvando progresso...")
                    except Exception:
                        pass
                update_idle = getattr(self, "update_idletasks", None)
                if callable(update_idle):
                    try:
                        update_idle()
                    except Exception:
                        pass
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
                wait_fn = getattr(proc, "wait", None)
                if callable(wait_fn):
                    try:
                        wait_fn(timeout=CLOSE_WAIT_TIMEOUT_S)
                    except subprocess.TimeoutExpired:
                        try:
                            proc.terminate()
                        except Exception:
                            pass
                    except Exception:
                        pass
        elif getattr(self, "sample_running", False):
            if not messagebox.askyesno(
                "Fechar aplicativo",
                "Uma amostra ainda est\u00e1 em andamento.\n\n"
                "Deseja interromper a amostra e fechar o aplicativo?"
                f"{gdrive_note}",
                default=messagebox.NO,
            ):
                return
            self.stop_requested = True
            TranslatorApp.cancel_sample(self)
            self.stop_requested = True
        elif getattr(self, "plan_preview_running", False):
            if not messagebox.askyesno(
                "Fechar aplicativo",
                "Uma pr\u00e9via do plano ainda est\u00e1 em andamento.\n\n"
                "Deseja interromper a pr\u00e9via do plano e fechar o aplicativo?"
                f"{gdrive_note}",
                default=messagebox.NO,
            ):
                return
            self.stop_requested = True
            proc = getattr(self, "running_proc", None)
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
        elif getattr(self, "retranslate_running", False):
            if not messagebox.askyesno(
                "Fechar aplicativo",
                "Uma retradu\u00e7\u00e3o de EPUB ainda est\u00e1 em andamento.\n\n"
                "Deseja interromper a retradu\u00e7\u00e3o e fechar o aplicativo?"
                f"{gdrive_note}",
                default=messagebox.NO,
            ):
                return
            self.stop_requested = True
            proc = getattr(self, "running_proc", None)
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
        elif getattr(self, "queue_checking", False):
            if not messagebox.askyesno(
                "Fechar aplicativo",
                "A verifica\u00e7\u00e3o de requisitos do PDF ainda est\u00e1 em andamento.\n\n"
                "Deseja interromper a verifica\u00e7\u00e3o e fechar o aplicativo?"
                f"{gdrive_note}",
                default=messagebox.NO,
            ):
                return
        elif gdrive_uploading:
            if not messagebox.askyesno(
                "Fechar aplicativo",
                "Um envio para o Google Drive ainda est\u00e1 em andamento.\n\n"
                "Deseja interromper o envio e fechar o aplicativo?",
                default=messagebox.NO,
            ):
                return
        self._closing = True
        save_queue_state(self.book_queue)
        save_completed_state(self.completed_books)
        TranslatorApp._save_prefs(self)
        if hasattr(self, "_provider_keys"):
            TranslatorApp._persist_active_key(self)
        self.destroy()

    def destroy(self):
        self._closing = True
        after_id = getattr(self, "_drain_after_id", None)
        if after_id is not None:
            self._drain_after_id = None
            try:
                self.after_cancel(after_id)
            except Exception:
                pass
        super().destroy()

    def log(self, text):
        # Thread-safe: widgets Tk so podem ser alterados na thread principal
        self.log_queue.put(("log", text))

    def _set_item_status(
        self, target, status, percent=None, *, note=_UNSET, clear_temp_flags=False
    ):
        self.log_queue.put(("status", target, status, percent, note, clear_temp_flags))

    def _set_item_percent(self, target, percent):
        self.log_queue.put(("percent", target, percent))

    def _drain_log_queue(self):
        log_chunks = []
        try:
            while True:
                item = self.log_queue.get_nowait()
                if item is None:
                    continue
                kind = item[0]
                if kind == "log":
                    log_chunks.append(item[1])
                elif kind == "book_completed":
                    _, book_path, trans_path = item
                    now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
                    entry = {
                        "name": os.path.basename(trans_path or book_path),
                        "path": trans_path or book_path,
                        "original_name": os.path.basename(book_path),
                        "completed_at": now_str,
                    }
                    self.completed_books.append(entry)
                    self.book_queue = [
                        b for b in self.book_queue if b["path"] != book_path
                    ]
                    save_completed_state(self.completed_books)
                    save_queue_state(self.book_queue)
                    self._refresh_queue_view()
                    self._refresh_completed_view()
                elif kind == "status":
                    _, target, status, percent = item[:4]
                    note = item[4] if len(item) > 4 else _UNSET
                    clear_temp_flags = bool(item[5]) if len(item) > 5 else False

                    def _apply_status(
                        entry,
                        status=status,
                        percent=percent,
                        note=note,
                        clear_temp_flags=clear_temp_flags,
                    ):
                        entry["status"] = status
                        if percent is not None:
                            entry["percent"] = percent
                        if note is None:
                            entry.pop("note", None)
                        elif note is not _UNSET:
                            entry["note"] = note
                        if clear_temp_flags:
                            entry.pop("_new_bundle", None)
                            entry.pop("_keep_edited", None)

                    updated = False
                    if isinstance(target, int):
                        if 0 <= target < len(self.book_queue):
                            _apply_status(self.book_queue[target])
                            updated = True
                    elif isinstance(target, str):
                        for b in self.book_queue:
                            if b["path"] == target:
                                _apply_status(b)
                                updated = True
                                break
                    if updated:
                        save_queue_state(self.book_queue)
                        self._refresh_queue_view()
                        self._update_run_button_label()
                        if (
                            status == STATUS_TRADUZINDO
                            and percent is not None
                            and not getattr(self, "stop_requested", False)
                            and not getattr(self, "pause_requested", False)
                        ):
                            TranslatorApp._set_progress_bar(
                                self, mode="determinate", value=percent, running=False
                            )
                elif kind == "percent":
                    _, target, percent = item
                    updated_idx = None
                    if isinstance(target, int):
                        if 0 <= target < len(self.book_queue):
                            self.book_queue[target]["percent"] = percent
                            updated_idx = target
                    elif isinstance(target, str):
                        for idx, b in enumerate(self.book_queue):
                            if b["path"] == target:
                                b["percent"] = percent
                                updated_idx = idx
                                break
                    if updated_idx is not None:
                        TranslatorApp._update_queue_row(self, updated_idx)
                        if not getattr(self, "stop_requested", False) and not getattr(
                            self, "pause_requested", False
                        ):
                            TranslatorApp._set_progress_bar(
                                self, mode="determinate", value=percent, running=False
                            )
                            progress_lbl = getattr(self, "progress_lbl", None)
                            if progress_lbl is not None:
                                book_name = os.path.basename(
                                    self.book_queue[updated_idx]["path"]
                                )
                                progress_lbl.configure(
                                    text=f"Processando: {book_name} \u2014 {percent}% ({len(self.book_queue)} na fila)"
                                )
                elif kind == "translated_path":
                    _, target, trans_path = item
                    if isinstance(target, int) and 0 <= target < len(self.book_queue):
                        self.book_queue[target]["translated_path"] = trans_path
                        self._refresh_queue_view()
                    elif isinstance(target, str):
                        for b in self.book_queue:
                            if b["path"] == target:
                                b["translated_path"] = trans_path
                                self._refresh_queue_view()
                                break
                elif kind == "source_edited":
                    self._ask_edited_source(item[1])
                elif kind == "gdrive_upload_done":
                    TranslatorApp._on_gdrive_upload_done(self, item[1], item[2])
                elif kind == "pdf_preflight_done":
                    dlg = item[1]
                    token = item[3] if len(item) > 3 else None
                    if token is not None and token != getattr(
                        dlg, "_preflight_token", token
                    ):
                        continue
                    dlg._on_preflight_done(item[2])
                elif kind == "queue_preflight_done":
                    TranslatorApp._on_queue_preflight_done(self, item[1])
                elif kind == "sample_done":
                    token = item[3] if len(item) > 3 else None
                    if token is not None and token != getattr(
                        self, "_sample_token", token
                    ):
                        continue
                    TranslatorApp._finish_sample_ui(self)
                    self._show_sample_result(item[1], item[2])
                elif kind == "translation_sample_done":
                    TranslatorApp._finish_sample_ui(self)
                    self._show_translation_sample_result(item[1], item[2], item[3])
                elif kind == "sample_canceled":
                    TranslatorApp._finish_sample_ui(self)
                elif kind == "plan_preview_done":
                    TranslatorApp._finish_plan_preview_ui(self)
                    self._show_plan_preview_result(item[1], item[2])
                elif kind == "plan_preview_canceled":
                    TranslatorApp._finish_plan_preview_ui(self)
                elif kind == "plan_preview_error":
                    TranslatorApp._finish_plan_preview_ui(self)
                    TranslatorApp._show_sample_error(
                        self, item[1], item[2], level="error"
                    )
                elif kind == "chapter_picker_loaded":
                    TranslatorApp._finish_chapter_picker_load(
                        self, item[1], item[2], item[3], status_msg=item[4]
                    )
                elif kind == "retranslate_chapters_loaded":
                    _, dlg, token, epub_path, chapters, err_msg = item
                    dlg._on_chapters_loaded(token, epub_path, chapters, err_msg)
                elif kind == "retranslate_done":
                    TranslatorApp._finish_retranslate_ui(self)
                    target_epub = item[1]
                    messagebox.showinfo(
                        "Retradu\u00e7\u00e3o conclu\u00edda",
                        "O trecho selecionado foi retraduzido com sucesso.\n\n"
                        f"Arquivo atualizado:\n{target_epub}",
                    )
                elif kind == "retranslate_canceled":
                    TranslatorApp._finish_retranslate_ui(self)
                elif kind == "retranslate_error":
                    TranslatorApp._finish_retranslate_ui(self)
                    TranslatorApp._show_sample_error(
                        self, item[1], item[2], level="error"
                    )
                elif kind == "sample_error":
                    token = item[4] if len(item) > 4 else None
                    if token is not None and token != getattr(
                        self, "_sample_token", token
                    ):
                        continue
                    TranslatorApp._finish_sample_ui(self)
                    level = item[3] if len(item) > 3 else "error"
                    TranslatorApp._show_sample_error(
                        self, item[1], item[2], level=level
                    )
                elif kind == "progress_label":
                    token = item[2] if len(item) > 2 else None
                    if token is not None and token != getattr(
                        self, "_sample_token", token
                    ):
                        continue
                    self.progress_lbl.configure(text=item[1])
                elif kind == "queue_done":
                    paused = item[1]
                    summary = item[2] if len(item) > 2 else None
                    TranslatorApp._on_queue_finished(self, paused, summary=summary)
        except queue.Empty:
            pass
        finally:
            if log_chunks:
                self._append_log_text("".join(log_chunks))
        if self.winfo_exists():
            self._drain_after_id = self.after(150, self._drain_log_queue)

    def _on_queue_finished(self, paused, summary=None):
        self.queue_running = False
        self.paused = paused
        self._active_run_config = None
        save_queue_state(self.book_queue)
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_run", None),
            True,
            active_bg=ACTION_BTN_RUN_BG,
            active_fg=ACTION_BTN_RUN_FG,
        )
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_pause", None),
            False,
            active_bg=ACTION_BTN_PAUSE_BG,
            active_fg=ACTION_BTN_PAUSE_FG,
        )
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_stop", None),
            False,
            active_bg=ACTION_BTN_STOP_BG,
            active_fg=ACTION_BTN_STOP_FG,
        )
        TranslatorApp._set_controls_locked(self, False)
        update_label = getattr(self, "_update_run_button_label", None)
        if callable(update_label):
            update_label()
        completed = int((summary or {}).get("completed", 0) or 0)
        failed = int((summary or {}).get("failed", 0) or 0)
        canceled = int((summary or {}).get("canceled", 0) or 0)
        final_value = (
            100
            if (not paused and completed > 0 and failed == 0 and canceled == 0)
            else 0
        )
        TranslatorApp._set_progress_bar(
            self, mode="determinate", value=final_value, running=False
        )
        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None:
            if paused:
                progress_lbl.configure(text="Fila pausada.")
            else:
                progress_lbl.configure(text=format_queue_summary(summary))

    # ------------------------------------------------------------------
    # Execucao da fila
    # ------------------------------------------------------------------
    def _runnable_queue_items(self):
        statuses = runnable_statuses(getattr(self, "paused", False))
        return [item for item in self.book_queue if item.get("status") in statuses]

    def start_queue(self):
        if TranslatorApp._is_busy(self):
            return
        if not self.book_queue:
            messagebox.showerror(
                "Aviso", "Adicione pelo menos um livro \u00e0 fila antes de continuar."
            )
            return

        for item in self.book_queue:
            if not os.path.exists(item["path"]):
                messagebox.showerror(
                    "Aviso", f"Arquivo n\u00e3o encontrado: {item['path']}"
                )
                return

        runnable = TranslatorApp._runnable_queue_items(self)
        engine = self.engine_var.get()
        # A chave de IA so e exigida se algum item vai para um provedor: converter
        # PDF sem traduzir nao precisa de chave.
        needs_translation = any(
            pdf_epub_item_settings(i) is None
            or pdf_epub_item_settings(i).mode == pej.MODE_TRANSLATE
            for i in runnable
        )
        api_base_val = (
            self.api_base_var.get().strip() if hasattr(self, "api_base_var") else ""
        )
        raw_provider_val = (
            self.provider_var.get().strip() if hasattr(self, "provider_var") else ""
        )
        provider_val = (
            "" if raw_provider_val == PROVIDER_DEFAULT_LABEL else raw_provider_val
        )

        if needs_translation:
            if not TranslatorApp._validate_advanced_for_run(self, engine=engine):
                return

        api_format = engine_to_api_format(engine)
        if needs_translation and api_format is not None:
            explicit_key = self.key_var.get().strip()
            env_key_name = active_env_key_name(api_format)
            key_optional = is_local_api_base(api_base_val) or bool(provider_val)
            if not explicit_key and not env_key_name and not key_optional:
                env_names = ", ".join(FORMAT_ENV_KEYS.get(api_format, ()))
                messagebox.showerror(
                    "Aviso",
                    "Por favor, insira a API Key exigida por esta ferramenta "
                    f"(ou defina uma vari\u00e1vel de ambiente: {env_names}).",
                )
                return
            if explicit_key and hasattr(self, "_provider_keys"):
                self._active_key_provider = api_format
                TranslatorApp._persist_active_key(self)
        if needs_translation:
            glossary_val = (
                self.glossary_path_var.get().strip()
                if hasattr(self, "glossary_path_var")
                else ""
            )
            prompt_val = (
                self.prompt_var.get().strip() if hasattr(self, "prompt_var") else ""
            )
            quality_errors = validate_quality_inputs(
                engine, glossary_path=glossary_val, prompt_value=prompt_val
            )
            if quality_errors:
                messagebox.showerror(
                    "Configura\u00e7\u00e3o inv\u00e1lida",
                    "\n\n".join(quality_errors),
                )
                return
        gdrive_var = getattr(self, "gdrive_var", None)
        gdrive_enabled = bool(
            gdrive_var.get()
            if gdrive_var is not None and hasattr(gdrive_var, "get")
            else gdrive_var
        )
        has_gdrive_eligible = any(pdf_epub_item_settings(i) is None for i in runnable)
        if (
            gdrive_enabled
            and has_gdrive_eligible
            and not TranslatorApp._get_gdrive_folder_id(self)
        ):
            proceed = messagebox.askyesno(
                "Pasta do Google Drive n\u00e3o informada",
                "A op\u00e7\u00e3o 'Salvar automaticamente no Google Drive' est\u00e1 marcada, "
                "mas nenhum ID de pasta foi informado nas op\u00e7\u00f5es ou na vari\u00e1vel "
                f"de ambiente {GDRIVE_FOLDER_ID_ENV}.\n\n"
                "Deseja continuar a tradu\u00e7\u00e3o sem enviar para o Google Drive?",
                default=messagebox.NO,
            )
            if not proceed:
                return
        parsers = TranslatorApp._collect_pdf_epub_parsers(self, runnable)
        if parsers is None:
            return
        if parsers:
            self.queue_checking = True
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_run", None),
                False,
                active_bg=ACTION_BTN_RUN_BG,
                active_fg=ACTION_BTN_RUN_FG,
            )
            TranslatorApp._set_controls_locked(self, True)
            TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
            if getattr(self, "progress_lbl", None) is not None:
                self.progress_lbl.configure(text="Verificando requisitos do PDF...")

            def check_preflight():
                failed_report = None
                for parser in sorted(parsers):
                    report = run_pdf_preflight(VENV_PYTHON, parser)
                    if not report.ok:
                        failed_report = report
                        break
                self.log_queue.put(("queue_preflight_done", failed_report))

            threading.Thread(target=check_preflight, daemon=True).start()
            return

        TranslatorApp._begin_queue_execution(self)

    def _on_queue_preflight_done(self, failed_report):
        self.queue_checking = False
        if failed_report is not None:
            self._datalab_ok = set()
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_run", None),
                True,
                active_bg=ACTION_BTN_RUN_BG,
                active_fg=ACTION_BTN_RUN_FG,
            )
            TranslatorApp._set_controls_locked(self, False)
            TranslatorApp._set_progress_bar(
                self, mode="determinate", value=0, running=False
            )
            if getattr(self, "progress_lbl", None) is not None:
                self.progress_lbl.configure(text="")
            messagebox.showwarning("Requisitos do PDF", failed_report.text())
            return
        TranslatorApp._begin_queue_execution(self)

    def _begin_queue_execution(self):
        if not self.paused:
            for item in TranslatorApp._runnable_queue_items(self):
                if item["status"] in (STATUS_CANCELADO, STATUS_ERRO):
                    item["status"] = STATUS_PENDENTE
                    item["percent"] = None
                    item.pop("note", None)
            self.clear_log()

        self._refresh_queue_view()
        save_queue_state(self.book_queue)

        run_config = TranslatorApp._build_run_config(self)
        self._active_run_config = run_config
        work_items = [
            dict(item)
            for item in self.book_queue
            if item.get("status") in (STATUS_PENDENTE, STATUS_PAUSADO)
        ]

        self.stop_requested = False
        self.pause_requested = False
        self.paused = False
        self.queue_running = True
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_run", None),
            False,
            active_bg=ACTION_BTN_RUN_BG,
            active_fg=ACTION_BTN_RUN_FG,
        )
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_pause", None),
            True,
            active_bg=ACTION_BTN_PAUSE_BG,
            active_fg=ACTION_BTN_PAUSE_FG,
        )
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_stop", None),
            True,
            active_bg=ACTION_BTN_STOP_BG,
            active_fg=ACTION_BTN_STOP_FG,
        )
        TranslatorApp._set_controls_locked(self, True)
        TranslatorApp._set_progress_bar(
            self, mode="determinate", value=0, running=False
        )

        def _start_worker():
            sig = inspect.signature(self._run_queue)
            params = list(sig.parameters.values())
            has_varargs = any(
                p.kind == inspect.Parameter.VAR_POSITIONAL for p in params
            )
            if has_varargs or len(params) >= 2:
                self._run_queue(run_config, work_items)
            elif len(params) == 1:
                self._run_queue(run_config)
            else:
                self._run_queue()

        thread = threading.Thread(target=_start_worker, daemon=True)
        thread.start()

    def _run_queue(self, run_config=None, work_items=None):
        if run_config is None:
            run_config = TranslatorApp._build_run_config(self)
        if work_items is None:
            work_items = [
                dict(item)
                for item in self.book_queue
                if item.get("status") in (STATUS_PENDENTE, STATUS_PAUSADO)
            ]
        engine = run_config.engine
        lang = run_config.lang
        api_key = run_config.api_key
        ended_in_pause = False
        completed_count = 0
        failed_count = 0
        canceled_count = 0

        if self.stop_requested or self.pause_requested:
            ended_in_pause = self.pause_requested
        else:
            for idx, target_item in enumerate(work_items):
                if self.stop_requested or self.pause_requested:
                    ended_in_pause = self.pause_requested
                    break

                book_path = target_item["path"]
                self.last_stop_status = None
                self.last_error_note = None
                total_remaining = len(work_items) - idx
                self.log_queue.put(
                    (
                        "progress_label",
                        f"Processando: {os.path.basename(book_path)} ({total_remaining} na fila)",
                    )
                )
                self._set_item_status(
                    book_path,
                    STATUS_TRADUZINDO,
                    percent=0,
                    note=None,
                    clear_temp_flags=True,
                )
                self.log(
                    f"\n======================== {os.path.basename(book_path)} ({total_remaining} na fila) ========================\n"
                )

                pdf_settings = pdf_epub_item_settings(target_item)
                if pdf_settings is not None:
                    ok, saved_book = self._run_pdf_epub_book(
                        target_item, pdf_settings, engine, lang, api_key, run_config
                    )
                elif "Antigravity" in engine:
                    ok = self._run_antigravity_book(book_path, lang, run_config)
                    saved_book = None
                else:
                    ok, saved_book = self._run_cli_book(
                        book_path, engine, lang, api_key, book_path, run_config
                    )

                if self.pause_requested:
                    self._set_item_status(book_path, STATUS_PAUSADO)
                    self.log(
                        "\n[PAUSADO] Progresso salvo. Use 'Continuar Fila' para retomar deste ponto.\n"
                    )
                    ended_in_pause = True
                    break
                elif self.stop_requested:
                    canceled_count += 1
                    self._set_item_status(
                        book_path,
                        STATUS_CANCELADO,
                        note="Cancelado pelo usu\u00e1rio",
                    )
                    break
                elif getattr(self, "last_stop_status", None):
                    # O motor parou por causa do provedor ou de um trecho que nao
                    # voltou inteiro. Nao e sucesso nem erro final: o checkpoint
                    # fica (nada e apagado) e o item aguarda "Continuar fila"
                    # depois que o usuario reconectar ou ajustar o provedor.
                    note = STOP_NOTES[self.last_stop_status]
                    self._set_item_status(book_path, STATUS_PAUSADO, note=note)
                    self.log(
                        f"\n[{note.upper()}] Progresso e checkpoint preservados; nenhum arquivo foi apagado.\n"
                    )
                    ended_in_pause = True
                    break
                elif ok and pdf_settings is not None:
                    # PDF -> EPUB: o PDF, o bundle e o source.md nunca sao apagados e
                    # nada sobe sozinho para a nuvem. A entrega em pasta e opcional.
                    trans_book = None
                    if saved_book:
                        clean_saved = saved_book.strip().strip("'\"")
                        if not os.path.isabs(clean_saved):
                            clean_saved = os.path.join(
                                os.path.dirname(book_path), clean_saved
                            )
                        if _is_valid_epub(clean_saved):
                            trans_book = os.path.abspath(clean_saved)
                    if not trans_book:
                        expected_epub = (
                            pej.converted_epub_path(book_path, pdf_settings.pages)
                            if pdf_settings.mode == pej.MODE_CONVERT
                            else pej.bilingual_epub_path(book_path, pdf_settings.pages)
                        )
                        if _is_valid_epub(expected_epub):
                            trans_book = os.path.abspath(expected_epub)
                        else:
                            candidate = find_translated_book(
                                book_path, pages=pdf_settings.pages
                            )
                            if _is_valid_epub(candidate):
                                trans_book = candidate
                    if trans_book:
                        completed_count += 1
                        deliver_sig = inspect.signature(self._deliver_if_asked)
                        if len(deliver_sig.parameters) >= 2:
                            self._deliver_if_asked(
                                trans_book, deliver_dir=run_config.deliver_dir
                            )
                        else:
                            self._deliver_if_asked(trans_book)
                        self.log_queue.put(("book_completed", book_path, trans_book))
                    else:
                        failed_count += 1
                        self._set_item_status(
                            book_path,
                            STATUS_ERRO,
                            note="Nenhum EPUB gerado ap\u00f3s convers\u00e3o",
                        )
                        self.log(
                            "\n[ERRO] O processo terminou, mas nenhum EPUB foi encontrado; nada foi marcado como concluido.\n"
                        )
                elif ok:
                    completed_count += 1
                    trans_book = find_translated_book(book_path, saved_book)
                    if run_config.cleanup and saved_book:
                        if trans_book:
                            self.log(
                                "\n[LIMPEZA] Removendo livro original e arquivos tempor\u00e1rios...\n"
                            )
                            cleanup_translation_artifacts(
                                book_path, trans_book, log_callback=self.log
                            )
                        else:
                            self.log(
                                "\n[AVISO LIMPEZA] Livro traduzido n\u00e3o localizado no disco. Por seguran\u00e7a, o livro original foi mantido.\n"
                            )
                    if run_config.gdrive_upload and trans_book:
                        folder_id = (
                            run_config.gdrive_folder_id or get_gdrive_folder_id()
                        )
                        if not folder_id:
                            self.log(
                                "\n[AVISO GDRIVE] Upload autom\u00e1tico ignorado: informe o ID em "
                                f"'Pasta Google Drive (ID):' nas op\u00e7\u00f5es ou defina {GDRIVE_FOLDER_ID_ENV} "
                                "para ativar o envio.\n"
                            )
                        else:
                            upload_to_gdrive(
                                trans_book, folder_id=folder_id, log_callback=self.log
                            )
                    self.log_queue.put(("book_completed", book_path, trans_book))
                else:
                    note = (
                        getattr(self, "last_error_note", None)
                        or "Falha no processamento (ver log)"
                    )
                    failed_count += 1
                    self._set_item_status(book_path, STATUS_ERRO, note=note)
                    if not run_config.continue_on_error:
                        self.log(
                            "\n[FILA INTERROMPIDA] Um livro falhou e 'Continuar mesmo se falhar' est\u00e1 desmarcado.\n"
                        )
                        break

        summary = {
            "completed": completed_count,
            "failed": failed_count,
            "canceled": canceled_count,
        }
        if ended_in_pause:
            self.log_queue.put(("queue_done", True, summary))
        else:
            self.log(
                "\n======================== Fila finalizada ========================\n"
            )
            summary_text = format_queue_summary(summary)
            if summary_text:
                self.log(f"{summary_text}\n")
            self.log_queue.put(("queue_done", False, summary))

    # ------------------------------------------------------------------
    # PDF -> EPUB
    # ------------------------------------------------------------------
    def _deliver_if_asked(self, book, deliver_dir=None):
        if deliver_dir is not None:
            folder = str(deliver_dir).strip()
        else:
            active_cfg = getattr(self, "_active_run_config", None)
            if active_cfg is not None:
                folder = active_cfg.deliver_dir
            else:
                raw_folder = getattr(self, "deliver_dir", None)
                folder = (
                    raw_folder.get().strip()
                    if raw_folder is not None and hasattr(raw_folder, "get")
                    else ""
                )
        if not folder:
            return
        try:
            dest = pej.deliver_copy(book, folder, overwrite=False)
            self.log(f"[ENTREGA] Copia segura salva em: {dest}\n")
        except FileExistsError as err:
            self.log(
                f"[ENTREGA] Ja existe um arquivo em {err}; nao foi sobrescrito. "
                f"Use 'Entregar em pasta...' na aba de concluidos para decidir.\n"
            )
        except OSError as err:
            self.log(f"[ENTREGA] Nao foi possivel copiar: {err}\n")

    def _run_pdf_epub_book(
        self, item, settings, engine, lang, api_key, run_config=None
    ):
        """Executa um PDF da fila no modo escolhido. Retorna (ok, caminho do livro)."""
        book_path = item["path"]
        env = pej.child_environment(os.environ, settings)
        hooks = {"edited": False}

        def hook(line):
            if pej.is_source_edited_line(line):
                hooks["edited"] = True

        if settings.mode == pej.MODE_TRANSLATE:
            if run_config is not None:
                model = run_config.model or None
                effort = run_config.effort or None
                glossary_path = run_config.glossary_path or None
                glossary_auto = run_config.glossary_auto
                prompt_arg = run_config.prompt_arg or None
                batch_api = run_config.batch_api
                api_base = run_config.api_base or None
                proxy = run_config.proxy or None
                provider = run_config.provider or None
                translation_color = run_config.translation_color or None
                translation_style = run_config.translation_style or None
                source_lang = run_config.source_lang or None
                temperature = run_config.temperature or None
            else:
                model = self.model_var.get().strip() or None
                effort = self.effort_var.get().strip() or None
                glossary_path = (
                    self.glossary_path_var.get().strip()
                    if hasattr(self, "glossary_path_var")
                    else None
                )
                glossary_auto = (
                    bool(self.glossary_auto_var.get())
                    if hasattr(self, "glossary_auto_var")
                    else False
                )
                prompt_arg = (
                    self.prompt_var.get().strip()
                    if hasattr(self, "prompt_var")
                    else None
                )
                batch_api = (
                    bool(self.batch_api_var.get())
                    if hasattr(self, "batch_api_var")
                    else False
                )
                api_base = (
                    self.api_base_var.get().strip() or None
                    if hasattr(self, "api_base_var")
                    else None
                )
                proxy = (
                    self.proxy_var.get().strip() or None
                    if hasattr(self, "proxy_var")
                    else None
                )
                provider = (
                    self.provider_var.get().strip() or None
                    if hasattr(self, "provider_var")
                    else None
                )
                translation_color = (
                    self.translation_color_var.get().strip() or None
                    if hasattr(self, "translation_color_var")
                    else None
                )
                translation_style = (
                    self.translation_style_var.get().strip() or None
                    if hasattr(self, "translation_style_var")
                    else None
                )
                source_lang = (
                    self.source_lang_var.get().strip() or None
                    if hasattr(self, "source_lang_var")
                    else None
                )
                temperature = (
                    self.temperature_var.get().strip() or None
                    if hasattr(self, "temperature_var")
                    else None
                )
            cmd = build_pdf_epub_translate_command(
                VENV_PYTHON,
                book_path,
                engine,
                lang,
                settings,
                api_key=api_key,
                model=model,
                effort=effort,
                glossary_path=glossary_path,
                glossary_auto=glossary_auto,
                prompt_arg=prompt_arg,
                batch_api=batch_api,
                api_base=api_base,
                proxy=proxy,
                provider=provider,
                translation_color=translation_color,
                translation_style=translation_style,
                source_lang=source_lang,
                temperature=temperature,
            )
        else:
            cmd = pej.build_pdf_epub_command(
                VENV_PYTHON,
                book_path,
                settings,
                new_bundle=bool(item.get("_new_bundle")),
                keep_edited_source=bool(item.get("_keep_edited")),
                datalab_confirmed=book_path in getattr(self, "_datalab_ok", set()),
            )
        self.log(f"Iniciando comando:\n{' '.join(pej.redact_command(cmd))}\n\n")
        ok, saved = self._run_process(cmd, book_path, env=env, line_hook=hook)
        item.pop("_new_bundle", None)
        item.pop("_keep_edited", None)
        if hooks["edited"] and not ok:
            self.log_queue.put(("source_edited", book_path))
            self.last_stop_status = "edited"
        return ok, saved

    def _active_pdf_epub_dialog(self):
        dlg = getattr(self, "_pdf_epub_dialog", None)
        if dlg is None:
            return None
        try:
            if dlg.winfo_exists():
                return dlg
        except Exception:
            pass
        self._pdf_epub_dialog = None
        return None

    def _finish_sample_ui(self):
        self.sample_running = False
        self.stop_requested = False
        self._sample_cancel_event = None
        self._sample_preflight_proc = None
        dlg = TranslatorApp._active_pdf_epub_dialog(self)
        if dlg is not None:
            dlg.set_busy(False)
        if (
            not getattr(self, "queue_running", False)
            and not getattr(self, "queue_checking", False)
            and not getattr(self, "plan_preview_running", False)
            and not getattr(self, "retranslate_running", False)
        ):
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_run", None),
                True,
                active_bg=ACTION_BTN_RUN_BG,
                active_fg=ACTION_BTN_RUN_FG,
            )
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_stop", None),
                False,
                active_bg=ACTION_BTN_STOP_BG,
                active_fg=ACTION_BTN_STOP_FG,
            )
            TranslatorApp._set_controls_locked(self, False)
            TranslatorApp._set_progress_bar(
                self, mode="determinate", value=0, running=False
            )
            progress_lbl = getattr(self, "progress_lbl", None)
            if progress_lbl is not None:
                progress_lbl.configure(text="")

    def _show_sample_error(self, title, message, level="error"):
        parent = TranslatorApp._active_pdf_epub_dialog(self) or self
        if level == "warning":
            messagebox.showwarning(title, message, parent=parent)
        else:
            messagebox.showerror(title, message, parent=parent)

    def cancel_sample(self):
        """Cancela a amostra de PDF em andamento e encerra seu subprocesso."""
        if not getattr(self, "sample_running", False):
            return False
        cancel_event = getattr(self, "_sample_cancel_event", None)
        if cancel_event is not None:
            cancel_event.set()
        self._sample_token = getattr(self, "_sample_token", 0) + 1
        _terminate_process(getattr(self, "_sample_preflight_proc", None))
        _terminate_process(getattr(self, "running_proc", None))
        if hasattr(self, "log"):
            self.log("\n[AMOSTRA] Amostra cancelada pelo usuario.\n")
        TranslatorApp._finish_sample_ui(self)
        return True

    def _show_translation_sample_result(self, output_path, test_num, source_path):
        self._sample_preview_dialog = SamplePreviewDialog(
            self, output_path, test_num, source_path=source_path
        )

    def _finish_plan_preview_ui(self):
        self.plan_preview_running = False
        self.stop_requested = False
        if (
            not getattr(self, "queue_running", False)
            and not getattr(self, "queue_checking", False)
            and not getattr(self, "sample_running", False)
            and not getattr(self, "retranslate_running", False)
        ):
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_run", None),
                True,
                active_bg=ACTION_BTN_RUN_BG,
                active_fg=ACTION_BTN_RUN_FG,
            )
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_stop", None),
                False,
                active_bg=ACTION_BTN_STOP_BG,
                active_fg=ACTION_BTN_STOP_FG,
            )
            TranslatorApp._set_controls_locked(self, False)
            TranslatorApp._set_progress_bar(
                self, mode="determinate", value=0, running=False
            )
            progress_lbl = getattr(self, "progress_lbl", None)
            if progress_lbl is not None:
                progress_lbl.configure(text="")
        TranslatorApp._sync_plan_preview_button_state(self)

    def _show_plan_preview_result(self, book_path, summary):
        self._plan_preview_dialog = PlanPreviewDialog(self, book_path, summary)

    def start_plan_preview(self):
        """Executa --plan-dry-run sem custo para o EPUB selecionado ou primeiro da fila."""
        if TranslatorApp._is_busy(self):
            messagebox.showinfo("Aviso", "Aguarde o processo atual terminar.")
            return

        sel = (
            self.queue_listbox.curselection() if hasattr(self, "queue_listbox") else ()
        )
        target_item, reason = resolve_plan_preview_target(
            getattr(self, "book_queue", ()), sel
        )
        if target_item is None:
            messagebox.showinfo(
                "Pr\u00e9via do Plano",
                reason
                or "A pr\u00e9via do plano (--plan-dry-run) aplica-se apenas a arquivos EPUB.",
            )
            return

        book_path = target_item["path"]
        if not os.path.exists(book_path):
            messagebox.showerror("Aviso", f"Arquivo n\u00e3o encontrado: {book_path}")
            return

        run_config = TranslatorApp._build_run_config(self)
        if not TranslatorApp._validate_advanced_for_run(self, engine=run_config.engine):
            return
        self.plan_preview_running = True
        self.stop_requested = False
        self.pause_requested = False
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_run", None),
            False,
            active_bg=ACTION_BTN_RUN_BG,
            active_fg=ACTION_BTN_RUN_FG,
        )
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_stop", None),
            True,
            active_bg=ACTION_BTN_STOP_BG,
            active_fg=ACTION_BTN_STOP_FG,
        )
        TranslatorApp._set_controls_locked(self, True)
        TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None:
            progress_lbl.configure(
                text=f"Analisando plano (custo zero): {os.path.basename(book_path)}"
            )

        def work():
            finished_queued = False
            proc = None
            try:
                cmd = build_plan_dry_run_command(
                    VENV_PYTHON,
                    book_path,
                    engine=run_config.engine,
                    lang=run_config.lang,
                    model=run_config.model or None,
                    prompt_arg=run_config.prompt_arg or None,
                    batch_api=run_config.batch_api,
                    optimize_batches=True,
                    only_filelist=run_config.only_filelist or None,
                    exclude_filelist=run_config.exclude_filelist or None,
                    translate_tags=run_config.translate_tags or None,
                    exclude_translate_tags=run_config.exclude_translate_tags or None,
                    context_mode=run_config.context_mode or None,
                    source_lang=run_config.source_lang or None,
                    accumulated_num=run_config.accumulated_num,
                    max_batch_units=run_config.max_batch_units,
                )
                self.log(
                    f"\n[PR\u00c9VIA DO PLANO] {' '.join(pej.redact_command(cmd))}\n\n"
                )
                if getattr(self, "stop_requested", False):
                    self.log_queue.put(("plan_preview_canceled",))
                    finished_queued = True
                    return
                env = os.environ.copy()
                env["PYTHONUTF8"] = "1"
                env["PYTHONIOENCODING"] = "utf-8"
                env["PYTHONUNBUFFERED"] = "1"
                env["COLUMNS"] = "200"
                env["NO_COLOR"] = "1"
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                proc = subprocess.Popen(
                    cmd,
                    cwd=BASE_DIR,
                    env=env,
                    creationflags=flags,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                self.running_proc = proc
                if getattr(self, "stop_requested", False) and proc.poll() is None:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                try:
                    output, _ = proc.communicate(timeout=180)
                except subprocess.TimeoutExpired:
                    if proc.poll() is None:
                        try:
                            proc.terminate()
                        except Exception:
                            pass
                    try:
                        partial_output, _ = proc.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        try:
                            proc.kill()
                        except Exception:
                            pass
                        try:
                            partial_output, _ = proc.communicate(timeout=5)
                        except Exception:
                            partial_output = ""
                    except Exception:
                        partial_output = ""
                    if partial_output:
                        self.log(
                            partial_output
                            + ("\n" if not partial_output.endswith("\n") else "")
                        )
                    if getattr(self, "stop_requested", False):
                        self.log_queue.put(("plan_preview_canceled",))
                        finished_queued = True
                    else:
                        msg = "Tempo limite excedido (180s) ao gerar a pr\u00e9via do plano."
                        self.log(f"\n[PR\u00c9VIA DO PLANO] {msg}\n")
                        self.log_queue.put(
                            ("plan_preview_error", "Pr\u00e9via do Plano", msg)
                        )
                        finished_queued = True
                    return
                output = output or ""
                if output:
                    self.log(output + ("\n" if not output.endswith("\n") else ""))
                if getattr(self, "stop_requested", False):
                    self.log_queue.put(("plan_preview_canceled",))
                    finished_queued = True
                elif proc.returncode == 0:
                    summary = parse_plan_dry_run_output(output)
                    self.log_queue.put(("plan_preview_done", book_path, summary))
                    finished_queued = True
                else:
                    err_lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
                    detail = (
                        err_lines[-1]
                        if err_lines
                        else f"C\u00f3digo de sa\u00edda: {proc.returncode}"
                    )
                    self.log_queue.put(
                        (
                            "plan_preview_error",
                            "Pr\u00e9via do Plano",
                            f"N\u00e3o foi poss\u00edvel gerar a pr\u00e9via do plano:\n{detail}",
                        )
                    )
                    finished_queued = True
            except Exception as err:
                if getattr(self, "stop_requested", False):
                    self.log_queue.put(("plan_preview_canceled",))
                    finished_queued = True
                else:
                    msg = f"Falha ao executar a pr\u00e9via do plano: {err}"
                    self.log(f"\n[PR\u00c9VIA DO PLANO] {msg}\n")
                    self.log_queue.put(
                        ("plan_preview_error", "Pr\u00e9via do Plano", msg)
                    )
                    finished_queued = True
            finally:
                if proc is not None and getattr(self, "running_proc", None) is proc:
                    self.running_proc = None
                if not finished_queued:
                    if getattr(self, "stop_requested", False):
                        self.log_queue.put(("plan_preview_canceled",))
                    else:
                        self.log_queue.put(
                            (
                                "plan_preview_error",
                                "Pr\u00e9via do Plano",
                                "Pr\u00e9via do plano interrompida inesperadamente.",
                            )
                        )

        threading.Thread(target=work, daemon=True).start()

    def _finish_retranslate_ui(self):
        self.retranslate_running = False
        self.stop_requested = False
        if (
            not getattr(self, "queue_running", False)
            and not getattr(self, "queue_checking", False)
            and not getattr(self, "sample_running", False)
            and not getattr(self, "plan_preview_running", False)
        ):
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_run", None),
                True,
                active_bg=ACTION_BTN_RUN_BG,
                active_fg=ACTION_BTN_RUN_FG,
            )
            TranslatorApp._set_action_button_state(
                self,
                getattr(self, "btn_stop", None),
                False,
                active_bg=ACTION_BTN_STOP_BG,
                active_fg=ACTION_BTN_STOP_FG,
            )
            TranslatorApp._set_controls_locked(self, False)
            TranslatorApp._set_progress_bar(
                self, mode="determinate", value=0, running=False
            )
            progress_lbl = getattr(self, "progress_lbl", None)
            if progress_lbl is not None:
                progress_lbl.configure(text="")
        TranslatorApp._sync_plan_preview_button_state(self)

    def _suggest_retranslate_paths(self):
        initial_source = ""
        initial_translated = ""
        listbox = getattr(self, "queue_listbox", None)
        raw_sel = (
            listbox.curselection()
            if listbox is not None and hasattr(listbox, "curselection")
            else ()
        )
        target, _ = resolve_plan_preview_target(
            getattr(self, "book_queue", ()), raw_sel
        )
        if target is not None and is_epub_path(target.get("path", "")):
            initial_source = target["path"]
            suggested = find_translated_book(initial_source)
            if (
                suggested
                and is_epub_path(suggested)
                and os.path.normcase(os.path.abspath(suggested))
                != os.path.normcase(os.path.abspath(initial_source))
            ):
                initial_translated = suggested
        if not initial_translated:
            comp_lb = getattr(self, "completed_listbox", None)
            comp_sel = (
                comp_lb.curselection()
                if comp_lb is not None and hasattr(comp_lb, "curselection")
                else ()
            )
            completed = getattr(self, "completed_books", ())
            if comp_sel:
                idx = int(comp_sel[0])
                if 0 <= idx < len(completed):
                    cand = completed[idx].get("path", "")
                    if is_epub_path(cand) and os.path.isfile(cand):
                        initial_translated = cand
        return initial_source, initial_translated

    def open_retranslate_dialog(self):
        """Abre o dialogo guiado para retraducao seletiva de EPUB (--retranslate)."""
        if TranslatorApp._is_busy(self):
            messagebox.showinfo("Aviso", "Aguarde o processo atual terminar.")
            return
        initial_source, initial_translated = TranslatorApp._suggest_retranslate_paths(
            self
        )
        dlg = RetranslateDialog(
            self,
            initial_source=initial_source,
            initial_translated=initial_translated,
        )
        self._retranslate_dialog = dlg
        self.wait_window(dlg)
        if dlg.result:
            TranslatorApp.start_retranslate(
                self,
                source_epub=dlg.result["source_epub"],
                translated_epub=dlg.result["translated_epub"],
                chapter_file=dlg.result.get("chapter_file", ""),
                start_str=dlg.result["start_str"],
                end_str=dlg.result.get("end_str", ""),
            )

    def start_retranslate(
        self,
        source_epub,
        translated_epub,
        chapter_file="",
        start_str="",
        end_str="",
    ):
        """Executa make_book.py --retranslate em thread de fundo com streaming de log."""
        if TranslatorApp._is_busy(self):
            messagebox.showinfo("Aviso", "Aguarde o processo atual terminar.")
            return

        input_errors = validate_retranslate_inputs(
            source_epub, translated_epub, start_str, end_str
        )
        if input_errors:
            messagebox.showerror(
                "Retradu\u00e7\u00e3o inv\u00e1lida", "\n".join(input_errors)
            )
            return

        run_config = TranslatorApp._build_run_config(self)
        if not engine_capabilities(run_config.engine)["retranslate_epub"]:
            messagebox.showerror(
                "Retradu\u00e7\u00e3o de EPUB",
                "A retradu\u00e7\u00e3o seletiva (--retranslate) n\u00e3o est\u00e1 "
                "dispon\u00edvel para o Antigravity CLI. Selecione outro motor.",
            )
            return

        if not TranslatorApp._validate_advanced_for_run(self, engine=run_config.engine):
            return

        quality_errors = validate_quality_inputs(
            run_config.engine,
            glossary_path=run_config.glossary_path,
            prompt_value=run_config.prompt_arg,
        )
        if quality_errors:
            messagebox.showerror(
                "Configura\u00e7\u00e3o inv\u00e1lida",
                "\n\n".join(quality_errors),
            )
            return

        api_format = engine_to_api_format(run_config.engine)
        if api_format is not None:
            explicit_key = run_config.api_key
            env_key_name = active_env_key_name(api_format)
            key_optional = is_local_api_base(run_config.api_base) or bool(
                run_config.provider
            )
            if not explicit_key and not env_key_name and not key_optional:
                primary_env = PROVIDER_PRIMARY_ENV.get(api_format, "BBM_API_KEY")
                messagebox.showerror(
                    "Chave de API necess\u00e1ria",
                    f"Informe a chave de API para {run_config.engine} "
                    f"ou defina a vari\u00e1vel de ambiente {primary_env}.",
                )
                return

        self.retranslate_running = True
        self.stop_requested = False
        self.pause_requested = False
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_run", None),
            False,
            active_bg=ACTION_BTN_RUN_BG,
            active_fg=ACTION_BTN_RUN_FG,
        )
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_stop", None),
            True,
            active_bg=ACTION_BTN_STOP_BG,
            active_fg=ACTION_BTN_STOP_FG,
        )
        TranslatorApp._set_controls_locked(self, True)
        TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None:
            progress_lbl.configure(
                text=f"Retraduzindo trecho: {os.path.basename(translated_epub)}"
            )

        def work():
            finished_queued = False
            try:
                cmd = build_retranslate_command(
                    VENV_PYTHON,
                    source_epub,
                    translated_epub,
                    chapter_file=chapter_file,
                    start_str=start_str,
                    end_str=end_str,
                    engine=run_config.engine,
                    lang=run_config.lang,
                    api_key=run_config.api_key or None,
                    model=run_config.model or None,
                    effort=run_config.effort or None,
                    glossary_path=run_config.glossary_path or None,
                    glossary_auto=run_config.glossary_auto,
                    prompt_arg=run_config.prompt_arg or None,
                    api_base=run_config.api_base or None,
                    proxy=run_config.proxy or None,
                    provider=run_config.provider or None,
                    translation_color=run_config.translation_color or None,
                    translation_style=run_config.translation_style or None,
                    context_mode=run_config.context_mode or None,
                    batch_api=run_config.batch_api,
                    test_mode=False,
                    resume_wanted=run_config.resume_wanted,
                )
                self.log(
                    f"\n[RETRADU\u00c7\u00c3O EPUB] {' '.join(pej.redact_command(cmd))}\n\n"
                )
                if getattr(self, "stop_requested", False):
                    self.log_queue.put(("retranslate_canceled",))
                    finished_queued = True
                    return
                self.last_stop_status = None
                ok, saved_path = self._run_process(cmd, None)
                if getattr(self, "stop_requested", False):
                    self.log_queue.put(("retranslate_canceled",))
                    finished_queued = True
                elif ok:
                    self.log_queue.put(
                        ("retranslate_done", saved_path or translated_epub)
                    )
                    finished_queued = True
                else:
                    detail = getattr(self, "last_error_note", None) or (
                        "N\u00e3o foi poss\u00edvel concluir a retradu\u00e7\u00e3o. "
                        "Verifique o log para detalhes."
                    )
                    self.log_queue.put(
                        (
                            "retranslate_error",
                            "Erro na Retradu\u00e7\u00e3o",
                            detail,
                        )
                    )
                    finished_queued = True
            except Exception as err:
                if getattr(self, "stop_requested", False):
                    self.log_queue.put(("retranslate_canceled",))
                    finished_queued = True
                else:
                    msg = f"Falha ao executar retradu\u00e7\u00e3o: {err}"
                    self.log(f"\n[RETRADU\u00c7\u00c3O EPUB] {msg}\n")
                    self.log_queue.put(
                        ("retranslate_error", "Erro na Retradu\u00e7\u00e3o", msg)
                    )
                    finished_queued = True
            finally:
                if not finished_queued:
                    if getattr(self, "stop_requested", False):
                        self.log_queue.put(("retranslate_canceled",))
                    else:
                        self.log_queue.put(
                            (
                                "retranslate_error",
                                "Erro na Retradu\u00e7\u00e3o",
                                "Retradu\u00e7\u00e3o interrompida inesperadamente.",
                            )
                        )

        threading.Thread(target=work, daemon=True).start()

    def start_sample_preview(self):
        """Executa uma amostra isolada (--test --test_num N) do livro selecionado na fila."""
        if TranslatorApp._is_busy(self):
            messagebox.showinfo("Aviso", "Aguarde o processo atual terminar.")
            return
        if not self.book_queue:
            messagebox.showerror(
                "Aviso",
                "Adicione pelo menos um livro \u00e0 fila antes de testar uma amostra.",
            )
            return

        sel = (
            self.queue_listbox.curselection() if hasattr(self, "queue_listbox") else ()
        )
        if sel:
            target_item = self.book_queue[int(sel[0])]
        elif len(self.book_queue) == 1:
            target_item = self.book_queue[0]
        else:
            messagebox.showinfo(
                "Aviso", "Selecione um livro na fila para testar a amostra."
            )
            return

        book_path = target_item["path"]
        if not os.path.exists(book_path):
            messagebox.showerror("Aviso", f"Arquivo n\u00e3o encontrado: {book_path}")
            return

        run_config = TranslatorApp._build_run_config(self)
        caps = engine_capabilities(run_config.engine)
        if not caps["sample_preview"]:
            messagebox.showerror(
                "Aviso",
                "Pr\u00e9via de amostra n\u00e3o est\u00e1 dispon\u00edvel para o Antigravity CLI.",
            )
            return

        if not TranslatorApp._validate_advanced_for_run(self, engine=run_config.engine):
            return

        api_format = engine_to_api_format(run_config.engine)
        if api_format is not None:
            explicit_key = run_config.api_key
            env_key_name = active_env_key_name(api_format)
            key_optional = is_local_api_base(run_config.api_base) or bool(
                run_config.provider
            )
            if not explicit_key and not env_key_name and not key_optional:
                env_names = ", ".join(FORMAT_ENV_KEYS.get(api_format, ()))
                messagebox.showerror(
                    "Aviso",
                    "Por favor, insira a API Key exigida por esta ferramenta "
                    f"(ou defina uma vari\u00e1vel de ambiente: {env_names}).",
                )
                return
            if explicit_key and hasattr(self, "_provider_keys"):
                self._active_key_provider = api_format
                TranslatorApp._persist_active_key(self)

        quality_errors = validate_quality_inputs(
            run_config.engine,
            glossary_path=run_config.glossary_path,
            prompt_value=run_config.prompt_arg,
        )
        if quality_errors:
            messagebox.showerror(
                "Configura\u00e7\u00e3o inv\u00e1lida",
                "\n\n".join(quality_errors),
            )
            return

        test_num = clamp_test_num(run_config.test_num)
        self.sample_running = True
        self.stop_requested = False
        self.pause_requested = False
        self.last_stop_status = None
        btn_run = getattr(self, "btn_run", None)
        TranslatorApp._set_action_button_state(
            self,
            btn_run,
            False,
            active_bg=ACTION_BTN_RUN_BG,
            active_fg=ACTION_BTN_RUN_FG,
        )
        TranslatorApp._set_action_button_state(
            self,
            getattr(self, "btn_stop", None),
            True,
            active_bg=ACTION_BTN_STOP_BG,
            active_fg=ACTION_BTN_STOP_FG,
        )
        TranslatorApp._set_controls_locked(self, True)
        TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None:
            progress_lbl.configure(
                text=f"Executando amostra ({test_num} par\u00e1grafos): {os.path.basename(book_path)}"
            )

        sample_only, sample_exclude = TranslatorApp._resolve_chapter_filter_for_run(
            self, book_path, run_config=run_config
        )

        def work():
            finished_queued = False
            try:
                cmd = build_translate_command(
                    VENV_PYTHON,
                    book_path,
                    run_config.engine,
                    run_config.lang,
                    api_key=run_config.api_key,
                    test_mode=True,
                    single_mode=run_config.single_mode,
                    has_checkpoint=False,
                    resume_wanted=False,
                    model=run_config.model or None,
                    effort=run_config.effort or None,
                    optimize_batches=False,
                    test_num=test_num,
                    glossary_path=run_config.glossary_path or None,
                    glossary_auto=run_config.glossary_auto,
                    prompt_arg=run_config.prompt_arg or None,
                    batch_api=False,
                    api_base=run_config.api_base or None,
                    proxy=run_config.proxy or None,
                    provider=run_config.provider or None,
                    translation_color=run_config.translation_color or None,
                    translation_style=run_config.translation_style or None,
                    only_filelist=sample_only,
                    exclude_filelist=sample_exclude,
                    translate_tags=(
                        run_config.translate_tags or None
                        if os.path.splitext(book_path)[1].lower() == ".epub"
                        else None
                    ),
                    exclude_translate_tags=(
                        run_config.exclude_translate_tags or None
                        if os.path.splitext(book_path)[1].lower() == ".epub"
                        else None
                    ),
                    context_mode=run_config.context_mode or None,
                    source_lang=run_config.source_lang or None,
                    temperature=run_config.temperature or None,
                )
                self.log(
                    f"\n[AMOSTRA {test_num} PAR\u00c1GRAFOS] {' '.join(pej.redact_command(cmd))}\n\n"
                )
                if getattr(self, "stop_requested", False):
                    self.log_queue.put(("sample_canceled",))
                    finished_queued = True
                    return
                ok, saved_book = self._run_process(cmd, None)
                if getattr(self, "stop_requested", False):
                    self.log_queue.put(("sample_canceled",))
                    finished_queued = True
                elif ok:
                    output_path = find_translated_book(book_path, saved_book) or (
                        saved_book or ""
                    )
                    self.log_queue.put(
                        ("translation_sample_done", output_path, test_num, book_path)
                    )
                    finished_queued = True
                else:
                    msg = (
                        getattr(self, "last_error_note", None)
                        or "N\u00e3o foi poss\u00edvel gerar a amostra; veja o log acima."
                    )
                    self.log_queue.put(("sample_error", "Amostra", msg, "error"))
                    finished_queued = True
            except Exception as err:
                msg = f"Falha ao executar a amostra: {err}"
                self.log(f"\n[AMOSTRA] {msg}\n")
                self.log_queue.put(("sample_error", "Amostra", msg, "error"))
                finished_queued = True
            finally:
                if not finished_queued:
                    self.log_queue.put(
                        (
                            "sample_error",
                            "Amostra",
                            "Amostra interrompida inesperadamente.",
                            "error",
                        )
                    )

        threading.Thread(target=work, daemon=True).start()

    def run_sample(self, book_path, settings):
        """Amostra local de ate 2 paginas, fora da fila e sem tocar no livro final."""
        if TranslatorApp._is_busy(self):
            parent = TranslatorApp._active_pdf_epub_dialog(self) or self
            messagebox.showinfo(
                "Aviso", "Aguarde o processo atual terminar.", parent=parent
            )
            return
        token = getattr(self, "_sample_token", 0) + 1
        self._sample_token = token
        cancel_event = threading.Event()
        self._sample_cancel_event = cancel_event
        self._sample_preflight_proc = None
        self.sample_running = True
        dlg = TranslatorApp._active_pdf_epub_dialog(self)
        if dlg is not None:
            dlg.set_busy(True, "Executando amostra do PDF...")
        TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None:
            progress_lbl.configure(text="Preparando amostra do PDF...")

        def set_preflight_proc(proc):
            if getattr(self, "_sample_token", token) == token:
                self._sample_preflight_proc = proc

        def work():
            finished_queued = False
            try:
                if cancel_event.is_set():
                    finished_queued = True
                    return
                page_count = pej.pdf_page_count(book_path)
                if cancel_event.is_set():
                    finished_queued = True
                    return
                sample = pej.PdfEpubSettings(
                    mode=pej.MODE_SAMPLE,
                    parser=pej.PARSER_DOCLING,
                    pages=settings.pages or pej.default_sample_pages(page_count),
                    ocr=settings.ocr,
                    ocr_lang=settings.ocr_lang,
                )
                problems = pej.validate_settings(sample, page_count=page_count)
                if problems:
                    self.log_queue.put(
                        ("sample_error", "Amostra", "\n".join(problems), "error", token)
                    )
                    finished_queued = True
                    return
                self.log_queue.put(
                    ("progress_label", "Verificando requisitos do PDF...", token)
                )
                report = _invoke_pdf_preflight(
                    VENV_PYTHON,
                    pej.PARSER_DOCLING,
                    cancel_event=cancel_event,
                    on_process=set_preflight_proc,
                )
                if cancel_event.is_set() or report is None:
                    finished_queued = True
                    return
                if not report.ok:
                    self.log_queue.put(
                        (
                            "sample_error",
                            "Requisitos do PDF",
                            report.text(),
                            "warning",
                            token,
                        )
                    )
                    finished_queued = True
                    return
                self.log_queue.put(
                    (
                        "progress_label",
                        f"Executando amostra: {os.path.basename(book_path)}",
                        token,
                    )
                )
                found = {}

                def hook(line):
                    parsed = pej.parse_sample_line(line)
                    if parsed:
                        found[parsed[0]] = parsed[1]

                cmd = pej.build_pdf_epub_command(VENV_PYTHON, book_path, sample)
                self.log(f"\n[AMOSTRA] {' '.join(pej.redact_command(cmd))}\n")
                ok, _ = self._run_process(
                    cmd,
                    book_path,
                    env=pej.child_environment(os.environ, sample),
                    line_hook=hook,
                )
                if cancel_event.is_set():
                    finished_queued = True
                    return
                if ok and found.get("source"):
                    self.log_queue.put(
                        (
                            "sample_done",
                            found["source"],
                            found.get("summary") or {},
                            token,
                        )
                    )
                    finished_queued = True
                else:
                    msg = "Nao foi possivel gerar a amostra; veja o log acima."
                    self.log(f"\n[AMOSTRA] {msg}\n")
                    self.log_queue.put(("sample_error", "Amostra", msg, "error", token))
                    finished_queued = True
            except Exception as err:
                if cancel_event.is_set():
                    finished_queued = True
                    return
                msg = f"Falha ao executar a amostra: {err}"
                self.log(f"\n[AMOSTRA] {msg}\n")
                self.log_queue.put(("sample_error", "Amostra", msg, "error", token))
                finished_queued = True
            finally:
                if not finished_queued and not cancel_event.is_set():
                    self.log_queue.put(
                        (
                            "sample_error",
                            "Amostra",
                            "Amostra interrompida inesperadamente.",
                            "error",
                            token,
                        )
                    )

        threading.Thread(target=work, daemon=True).start()

    def open_pdf_epub_dialog(self):
        existing = TranslatorApp._active_pdf_epub_dialog(self)
        if existing is not None:
            existing.lift()
            existing.focus_force()
            return
        sel = self.queue_listbox.curselection()
        if len(sel) != 1:
            messagebox.showinfo("Aviso", "Selecione um unico PDF da fila.")
            return
        item = self.book_queue[sel[0]]
        if not pej.is_pdf(item["path"]):
            messagebox.showinfo(
                "Aviso", "'Transformar em EPUB' vale so para arquivos PDF."
            )
            return
        if (
            self.queue_running
            or getattr(self, "queue_checking", False)
            or getattr(self, "sample_running", False)
        ):
            return
        self._pdf_epub_dialog = PdfEpubDialog(self, item)

    def _choose_deliver_dir(self):
        folder = filedialog.askdirectory(
            title="Pasta de entrega", initialdir=self.last_dir
        )
        if folder:
            self.deliver_dir.set(folder)

    def _ask_edited_source(self, book_path):
        """source.md editado: continuar com ele ou gerar um bundle novo, separado."""
        item = next((b for b in self.book_queue if b["path"] == book_path), None)
        if item is None:
            return
        answer = messagebox.askyesnocancel(
            "source.md editado",
            "O source.md deste livro foi editado e a nova extracao o sobrescreveria.\n\n"
            "Sim = continuar com a versao editada\n"
            "Nao = gerar um bundle novo, separado (o antigo fica intacto)\n"
            "Cancelar = nao fazer nada agora",
        )
        if answer is True:
            item["_keep_edited"] = True
        elif answer is False:
            item["_new_bundle"] = True
        else:
            return
        self.log("[INFO] Escolha registrada; use 'Continuar fila' para seguir.\n")

    def _show_sample_result(self, source_path, summary):
        lines = [
            f"Paginas: {summary.get('pages')}",
            f"Titulos: {summary.get('headings', 0)}  Figuras: {summary.get('images', 0)}  "
            f"Tabelas: {summary.get('tables', 0)}  Formulas: {summary.get('formulas', 0)}",
            f"Caracteres de texto: {summary.get('characters', 0)}",
        ]
        for title in summary.get("heading_titles") or []:
            lines.append(f"  {title}")
        for alert in summary.get("alerts") or []:
            lines.append(f"ALERTA: {alert}")
        lines.append(
            "\nA amostra e local e separada do livro final; nada foi traduzido ou enviado."
        )
        self.log("\n[AMOSTRA] " + "\n".join(lines) + f"\nsource.md: {source_path}\n")
        lines.append("Abrir o source.md da amostra?")
        parent = TranslatorApp._active_pdf_epub_dialog(self) or self
        if messagebox.askyesno("Amostra pronta", "\n".join(lines), parent=parent):
            try:
                os.startfile(os.path.normpath(source_path))
            except Exception as err:
                messagebox.showerror(
                    "Erro",
                    f"Nao foi possivel abrir o arquivo:\n{err}",
                    parent=parent,
                )

    def deliver_selected_completed(self):
        sel = self.completed_listbox.curselection()
        if not sel:
            messagebox.showinfo("Aviso", "Selecione um livro na lista de concluidos.")
            return
        path = self.completed_books[sel[0]].get("path")
        if not path or not os.path.isfile(path):
            messagebox.showerror("Erro", f"Arquivo nao encontrado no disco:\n{path}")
            return
        folder = filedialog.askdirectory(
            title="Pasta de entrega", initialdir=self.last_dir
        )
        if not folder:
            return
        _, conflict = pej.safe_copy_target(path, folder)
        overwrite = False
        if conflict:
            if not messagebox.askyesno(
                "Arquivo ja existe",
                "Ja existe um arquivo com esse nome na pasta. Substituir?",
                default=messagebox.NO,
            ):
                return
            overwrite = True
        try:
            dest = pej.deliver_copy(path, folder, overwrite=overwrite)
            messagebox.showinfo("Entrega", f"Copia salva em:\n{dest}")
        except OSError as err:
            messagebox.showerror("Erro", f"Nao foi possivel copiar: {err}")

    def _collect_pdf_epub_parsers(self, items=None):
        """Valida e coleta confirmacoes interativas na thread principal.

        Retorna o conjunto de parsers que exigem pre-checagem, ou None se algo
        falhar ou o usuario cancelar.
        """
        self._datalab_ok = set()
        if items is None:
            items = TranslatorApp._runnable_queue_items(self)
        confirmed_datalab = set()
        engine = self.engine_var.get()
        parsers = set()
        for item in items:
            settings = pdf_epub_item_settings(item)
            if settings is None:
                continue
            name = os.path.basename(item["path"])
            if settings.mode == pej.MODE_SAMPLE:
                messagebox.showerror(
                    "Aviso",
                    f"'{name}' esta em modo de amostra: use o botao de teste ou escolha converter.",
                )
                return None
            if settings.mode == pej.MODE_TRANSLATE and "Antigravity" in engine:
                messagebox.showerror(
                    "Aviso",
                    f"'{name}': a rota PDF -> EPUB bilingue nao funciona com o Antigravity.",
                )
                return None
            confirmed = False
            if settings.parser == pej.PARSER_DATALAB:
                if not messagebox.askyesno(
                    "Enviar ao Datalab?",
                    pej.datalab_confirmation_text(item["path"], settings),
                ):
                    return None
                confirmed = True
                confirmed_datalab.add(item["path"])
            problems = pej.validate_settings(settings, datalab_confirmed=confirmed)
            if problems:
                messagebox.showerror("Aviso", f"{name}:\n" + "\n".join(problems))
                return None
            if settings.mode == pej.MODE_TRANSLATE:
                remote = True  # todo provedor da lista recebe os trechos (ate o Google Tradutor)
                if not messagebox.askyesno(
                    "Confirmar traducao",
                    pej.translate_confirmation_text(
                        self.lang_var.get().strip(),
                        engine,
                        self.model_var.get().strip(),
                        remote,
                    ),
                ):
                    return None
            parsers.add(settings.parser)
        self._datalab_ok = confirmed_datalab
        return parsers

    def _run_antigravity_book(self, book_path, lang, run_config=None):
        prompt = f"Por favor, use a skill bbm-plan para traduzir o livro '{book_path}' para o idioma '{lang}'."
        self.log("Iniciando sessao do Antigravity CLI com a skill bbm-plan...\n")
        self.log(
            "[INFO] Pausar nao esta disponivel para o motor Antigravity (sessao interativa do agente).\n"
        )
        self.last_error_note = None
        try:
            cmd = ["agy"]
            if run_config is not None:
                model = run_config.model
                effort = run_config.effort
            else:
                model = self.model_var.get().strip()
                effort = self.effort_var.get().strip()
            if model:
                cmd.extend(["--model", model])
            if effort and effort != "(Padrão)":
                cmd.extend(["--effort", effort])
            cmd.extend(["--prompt-interactive", prompt])
            proc = subprocess.Popen(cmd, cwd=BASE_DIR)
            self.running_proc = proc
            proc.wait()
            self.running_proc = None
            if proc.returncode != 0 and not getattr(self, "stop_requested", False):
                self.last_error_note = (
                    f"Antigravity falhou (c\u00f3digo {proc.returncode})"
                )
            return proc.returncode == 0
        except Exception as e:
            self.last_error_note = _format_error_note(
                f"Falha ao abrir Antigravity CLI: {e}"
            )
            self.log(f"\n[ERRO] Falha ao abrir Antigravity CLI: {e}\n")
            self.running_proc = None
            return False

    def _run_cli_book(
        self, book_path, engine, lang, api_key, index_or_path, run_config=None
    ):
        chk_file = checkpoint_path_for(book_path)
        has_checkpoint = os.path.exists(chk_file)
        if run_config is not None:
            resume_wanted = run_config.resume_wanted
            single_mode = run_config.single_mode
            model = run_config.model or None
            effort = run_config.effort or None
            glossary_path = run_config.glossary_path or None
            glossary_auto = run_config.glossary_auto
            prompt_arg = run_config.prompt_arg or None
            batch_api = run_config.batch_api
            api_base = run_config.api_base or None
            proxy = run_config.proxy or None
            provider = run_config.provider or None
            translation_color = run_config.translation_color or None
            translation_style = run_config.translation_style or None
            context_mode = run_config.context_mode or None
            source_lang = run_config.source_lang or None
            parallel_workers = run_config.parallel_workers
            temperature = run_config.temperature or None
            translate_tags = run_config.translate_tags or None
            exclude_translate_tags = run_config.exclude_translate_tags or None
        else:
            resume_wanted = self.resume_var.get()
            single_mode = self.single_var.get()
            model = self.model_var.get().strip() or None
            effort = self.effort_var.get().strip() or None
            glossary_path = (
                self.glossary_path_var.get().strip()
                if hasattr(self, "glossary_path_var")
                else None
            )
            glossary_auto = (
                bool(self.glossary_auto_var.get())
                if hasattr(self, "glossary_auto_var")
                else False
            )
            prompt_arg = (
                self.prompt_var.get().strip() if hasattr(self, "prompt_var") else None
            )
            batch_api = (
                bool(self.batch_api_var.get())
                if hasattr(self, "batch_api_var")
                else False
            )
            api_base = (
                self.api_base_var.get().strip() or None
                if hasattr(self, "api_base_var")
                else None
            )
            proxy = (
                self.proxy_var.get().strip() or None
                if hasattr(self, "proxy_var")
                else None
            )
            provider = (
                self.provider_var.get().strip() or None
                if hasattr(self, "provider_var")
                else None
            )
            translation_color = (
                self.translation_color_var.get().strip() or None
                if hasattr(self, "translation_color_var")
                else None
            )
            translation_style = (
                self.translation_style_var.get().strip() or None
                if hasattr(self, "translation_style_var")
                else None
            )
            context_mode = (
                normalize_context_mode(self.context_mode_var.get())
                if hasattr(self, "context_mode_var")
                else None
            ) or None
            source_lang = (
                self.source_lang_var.get().strip() or None
                if hasattr(self, "source_lang_var")
                else None
            )
            parallel_workers = (
                clamp_parallel_workers(self.parallel_workers_var.get())
                if hasattr(self, "parallel_workers_var")
                else None
            )
            temperature = (
                self.temperature_var.get().strip() or None
                if hasattr(self, "temperature_var")
                else None
            )
            translate_tags = (
                self.translate_tags_var.get().strip() or None
                if hasattr(self, "translate_tags_var")
                else None
            )
            exclude_translate_tags = (
                self.exclude_translate_tags_var.get().strip() or None
                if hasattr(self, "exclude_translate_tags_var")
                else None
            )

        only_filelist, exclude_filelist = TranslatorApp._resolve_chapter_filter_for_run(
            self, book_path, run_config=run_config
        )

        if has_checkpoint and resume_wanted:
            self.log(
                "[INFO] Checkpoint encontrado! Continuando tradu\u00e7\u00e3o de onde parou (--resume)...\n"
            )
        elif has_checkpoint and not resume_wanted:
            try:
                shutil.copy2(chk_file, f"{chk_file}.bak")
                self.log(
                    f"[SEGURAN\u00c7A] C\u00f3pia de seguran\u00e7a do checkpoint anterior salva em {os.path.basename(chk_file)}.bak\n"
                )
            except Exception:
                pass

        cmd = build_translate_command(
            VENV_PYTHON,
            book_path,
            engine,
            lang,
            api_key=api_key,
            test_mode=False,
            single_mode=single_mode,
            has_checkpoint=has_checkpoint,
            resume_wanted=resume_wanted,
            model=model,
            effort=effort,
            glossary_path=glossary_path,
            glossary_auto=glossary_auto,
            prompt_arg=prompt_arg,
            batch_api=batch_api,
            api_base=api_base,
            proxy=proxy,
            provider=provider,
            translation_color=translation_color,
            translation_style=translation_style,
            only_filelist=only_filelist,
            exclude_filelist=exclude_filelist,
            translate_tags=(
                translate_tags
                if os.path.splitext(book_path)[1].lower() == ".epub"
                else None
            ),
            exclude_translate_tags=(
                exclude_translate_tags
                if os.path.splitext(book_path)[1].lower() == ".epub"
                else None
            ),
            context_mode=context_mode,
            source_lang=source_lang,
            parallel_workers=parallel_workers,
            temperature=temperature,
        )

        self.log(f"Iniciando comando:\n{' '.join(pej.redact_command(cmd))}\n\n")
        return self._run_process(cmd, index_or_path)

    def _run_process(self, cmd, index_or_path, env=None, line_hook=None):
        env = (env if env is not None else os.environ).copy()
        # Evita UnicodeEncodeError (cp1252) no Windows quando a saida e redirecionada
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        # CREATE_NEW_PROCESS_GROUP e necessario para poder enviar
        # CTRL_BREAK_EVENT (pausa graciosa) sem afetar este processo pai.
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(
            subprocess, "CREATE_NO_WINDOW", 0
        )
        captured_saved_book = None
        proc = None
        self.last_error_note = None
        try:
            proc = subprocess.Popen(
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
            self.running_proc = proc
            if getattr(self, "stop_requested", False) and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
            for line in proc.stdout:
                self.log(line)
                percent = parse_progress_percent(line)
                if percent is not None:
                    self._set_item_percent(index_or_path, percent)
                stop = parse_stop_status(line)
                if stop:
                    self.last_stop_status = stop
                if "Bilingual book saved:" in line:
                    try:
                        captured_saved_book = line.split("Bilingual book saved:", 1)[
                            1
                        ].strip()
                    except Exception:
                        pass
                converted = pej.parse_saved_line(line)
                if converted:
                    captured_saved_book = converted
                if line_hook:
                    line_hook(line)
            proc.wait()
            ret = proc.returncode
            if self.pause_requested:
                self.log(
                    "\n[PAUSA] Processo interrompido graciosamente para salvar o checkpoint.\n"
                )
            elif getattr(self, "last_stop_status", None):
                self.log(
                    f"\n[{STOP_NOTES[self.last_stop_status].upper()}] O processo parou antes de terminar o livro.\n"
                )
            elif ret == 0:
                self.log(
                    "\n[SUCESSO] Tradu\u00e7\u00e3o conclu\u00edda com \u00eaxito!\n"
                )
            else:
                if not getattr(self, "stop_requested", False):
                    self.last_error_note = f"Processo falhou (c\u00f3digo {ret})"
                self.log(f"\n[FINALIZADO] Processo terminou com c\u00f3digo: {ret}\n")
            return (
                ret == 0 and not getattr(self, "last_stop_status", None)
            ), captured_saved_book
        except Exception as e:
            self.last_error_note = _format_error_note(f"Erro ao executar: {e}")
            self.log(f"\n[ERRO]: {e}\n")
            return False, None
        finally:
            if proc is not None and getattr(self, "running_proc", None) is proc:
                self.running_proc = None

    def pause_queue(self):
        if not self.queue_running or self.pause_requested:
            return
        self.pause_requested = True
        btn_pause = getattr(self, "btn_pause", None)
        if btn_pause is not None:
            if isinstance(btn_pause, tk.Widget):
                TranslatorApp._set_action_button_state(
                    self,
                    btn_pause,
                    False,
                    active_bg=ACTION_BTN_PAUSE_BG,
                    active_fg=ACTION_BTN_PAUSE_FG,
                )
            else:
                btn_pause.configure(state=tk.DISABLED)
        progress_lbl = getattr(self, "progress_lbl", None)
        if progress_lbl is not None:
            progress_lbl.configure(text="Pausando fila...")
        TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
        self.log(
            "\n[PAUSA SOLICITADA] Aguardando o livro atual salvar o progresso...\n"
        )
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
        if getattr(self, "stop_requested", False):
            return
        if getattr(self, "plan_preview_running", False) and not getattr(
            self, "queue_running", False
        ):
            self.stop_requested = True
            self.pause_requested = False
            btn_stop = getattr(self, "btn_stop", None)
            if btn_stop is not None:
                if isinstance(btn_stop, tk.Widget):
                    TranslatorApp._set_action_button_state(
                        self,
                        btn_stop,
                        False,
                        active_bg=ACTION_BTN_STOP_BG,
                        active_fg=ACTION_BTN_STOP_FG,
                    )
                else:
                    btn_stop.configure(state=tk.DISABLED)
            if getattr(self, "progress_lbl", None) is not None:
                self.progress_lbl.configure(text="Cancelando pr\u00e9via do plano...")
            TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
            proc = getattr(self, "running_proc", None)
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
            self.log(
                "\n[CANCELADO] Pr\u00e9via do plano interrompida pelo usu\u00e1rio.\n"
            )
            return
        if getattr(self, "retranslate_running", False) and not getattr(
            self, "queue_running", False
        ):
            self.stop_requested = True
            self.pause_requested = False
            btn_stop = getattr(self, "btn_stop", None)
            if btn_stop is not None:
                if isinstance(btn_stop, tk.Widget):
                    TranslatorApp._set_action_button_state(
                        self,
                        btn_stop,
                        False,
                        active_bg=ACTION_BTN_STOP_BG,
                        active_fg=ACTION_BTN_STOP_FG,
                    )
                else:
                    btn_stop.configure(state=tk.DISABLED)
            if getattr(self, "progress_lbl", None) is not None:
                self.progress_lbl.configure(text="Cancelando retradu\u00e7\u00e3o...")
            TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
            proc = getattr(self, "running_proc", None)
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
            self.log(
                "\n[CANCELADO] Retradu\u00e7\u00e3o de EPUB interrompida pelo usu\u00e1rio.\n"
            )
            return
        if getattr(self, "sample_running", False) and not getattr(
            self, "queue_running", False
        ):
            self.stop_requested = True
            self.pause_requested = False
            btn_stop = getattr(self, "btn_stop", None)
            if btn_stop is not None:
                if isinstance(btn_stop, tk.Widget):
                    TranslatorApp._set_action_button_state(
                        self,
                        btn_stop,
                        False,
                        active_bg=ACTION_BTN_STOP_BG,
                        active_fg=ACTION_BTN_STOP_FG,
                    )
                else:
                    btn_stop.configure(state=tk.DISABLED)
            if getattr(self, "progress_lbl", None) is not None:
                self.progress_lbl.configure(text="Cancelando amostra...")
            TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
            proc = getattr(self, "running_proc", None)
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
            self.log("\n[CANCELADO] Amostra interrompida pelo usu\u00e1rio.\n")
            return
        if not getattr(self, "queue_running", False):
            return
        if not messagebox.askyesno(
            "Cancelar fila",
            "Cancelar a fila interrompe o livro atual sem salvar checkpoint.\n\n"
            "Se quiser continuar depois do ponto atual, use 'Pausar'.\n\n"
            "Deseja cancelar a fila agora?",
            default=messagebox.NO,
        ):
            return
        if not getattr(self, "queue_running", False) or getattr(
            self, "stop_requested", False
        ):
            return
        self.stop_requested = True
        self.pause_requested = False
        btn_stop = getattr(self, "btn_stop", None)
        if btn_stop is not None:
            if isinstance(btn_stop, tk.Widget):
                TranslatorApp._set_action_button_state(
                    self,
                    btn_stop,
                    False,
                    active_bg=ACTION_BTN_STOP_BG,
                    active_fg=ACTION_BTN_STOP_FG,
                )
            else:
                btn_stop.configure(state=tk.DISABLED)
        btn_pause = getattr(self, "btn_pause", None)
        if btn_pause is not None:
            if isinstance(btn_pause, tk.Widget):
                TranslatorApp._set_action_button_state(
                    self,
                    btn_pause,
                    False,
                    active_bg=ACTION_BTN_PAUSE_BG,
                    active_fg=ACTION_BTN_PAUSE_FG,
                )
            else:
                btn_pause.configure(state=tk.DISABLED)
        if getattr(self, "progress_lbl", None) is not None:
            self.progress_lbl.configure(text="Cancelando fila...")
        TranslatorApp._set_progress_bar(self, mode="indeterminate", running=True)
        proc = getattr(self, "running_proc", None)
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        self.log(
            "\n[CANCELADO] Fila interrompida pelo usu\u00e1rio; livros restantes n\u00e3o ser\u00e3o traduzidos.\n"
        )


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
            messagebox.showerror(
                "Erro ao abrir o tradutor", f"{err}\n\nDetalhes salvos em {ERROR_LOG}"
            )
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
