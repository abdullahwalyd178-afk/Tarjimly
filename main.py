"""
Tarjimly — Windows desktop screen-translation utility.

What it does
------------
- Ctrl+Alt+T: drag-select any region of the screen, read the text in it
  with local Tesseract OCR (English + Arabic), translate it to the other
  language and show the result in a popup.
- Ctrl+Alt+S: translate the text you have selected with the mouse
  (it simulates Ctrl+C, reads the clipboard and translates it).

Translation uses Google Translate through the free `deep-translator`
library — no API key, but it needs an internet connection.
OCR runs fully offline with a local Tesseract install.

Requirements: Python 3.10+, see requirements.txt.
Tested on: Windows 10/11.
"""

import ctypes
import os
import queue
import re
import shutil
import sys
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext

# Third-party dependencies (see requirements.txt)
import keyboard  # global hotkeys
import pytesseract  # Tesseract OCR wrapper
from deep_translator import GoogleTranslator
from PIL import Image, ImageGrab

APP_NAME = "Tarjimly"
OCR_LANGS = "eng+ara"  # English + Arabic language data for Tesseract

# ---------------------------------------------------------------------------
# Tesseract location
# ---------------------------------------------------------------------------
# Order of lookup: TESSERACT_CMD env var -> PATH -> default Windows path.
DEFAULT_WINDOWS_TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def find_tesseract() -> str | None:
    """Return the tesseract executable path, or None if not found."""
    env_path = os.environ.get("TESSERACT_CMD")
    if env_path and os.path.isfile(env_path):
        return env_path
    on_path = shutil.which("tesseract")
    if on_path:
        return on_path
    if os.path.isfile(DEFAULT_WINDOWS_TESSERACT):
        return DEFAULT_WINDOWS_TESSERACT
    return None


def check_tesseract() -> tuple[bool, str]:
    """Check that Tesseract is usable. Returns (ok, message)."""
    path = find_tesseract()
    if not path:
        return False, (
            "Tesseract OCR is not installed or not on PATH.\n\n"
            "Install it from:\n"
            "https://github.com/UB-Mannheim/tesseract/wiki\n"
            "(or run Install-And-Run.bat, it tries to install it for you)\n\n"
            "After installing, restart Tarjimly."
        )
    pytesseract.pytesseract.tesseract_cmd = path
    try:
        version = pytesseract.get_tesseract_version()
    except Exception as exc:  # Tesseract exists but fails to run
        return False, f"Tesseract was found at {path} but failed to run:\n{exc}"
    # Make sure the Arabic language data file is present.
    try:
        langs = pytesseract.get_languages(config="")
    except Exception:
        langs = []
    missing = [lang for lang in ("eng", "ara") if lang not in langs]
    if missing:
        return False, (
            f"Tesseract {version} is installed, but language data is missing: "
            f"{', '.join(missing)}.\n\n"
            "Download the missing .traineddata file(s) from:\n"
            "https://github.com/tesseract-ocr/tessdata\n"
            "and copy them into the tessdata folder next to tesseract.exe."
        )
    return True, f"Tesseract {version} ready (eng + ara)."


# ---------------------------------------------------------------------------
# Language detection + translation
# ---------------------------------------------------------------------------
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
LATIN_RE = re.compile(r"[A-Za-z]")


def detect_language(text: str) -> str:
    """Return 'ar' if the text is mainly Arabic, otherwise 'en'."""
    arabic = len(ARABIC_RE.findall(text))
    latin = len(LATIN_RE.findall(text))
    return "ar" if arabic > latin else "en"


# deep-translator / Google Translate rejects very long requests (about
# 5000 characters). Stay safely under that by splitting long texts.
MAX_TRANSLATE_CHARS = 4500
_SENTENCE_END_RE = re.compile(r"(?<=[.!?؟\n])\s+")


def split_text_for_translation(text: str,
                               limit: int = MAX_TRANSLATE_CHARS) -> list[str]:
    """Split `text` into chunks of at most `limit` characters.

    Splitting prefers sentence boundaries, so a sentence is never cut
    in the middle unless it is longer than `limit` on its own.
    """
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    current = ""
    for sentence in _SENTENCE_END_RE.split(text):
        if not sentence:
            continue
        if len(current) + len(sentence) + 1 <= limit:
            current = f"{current} {sentence}".strip() if current else sentence
        else:
            if current:
                chunks.append(current)
            if len(sentence) > limit:
                for i in range(0, len(sentence), limit):
                    chunks.append(sentence[i:i + limit])
                current = ""
            else:
                current = sentence
    if current:
        chunks.append(current)
    return chunks


def translate_text(text: str) -> tuple[str, str, str]:
    """Translate text to the other language.

    Long texts are split into chunks first (the translation service
    rejects requests of about 5000 characters or more) and the
    translated chunks are joined back together.

    Returns (source_lang, target_lang, translated_text).
    Raises an exception if the translation service fails.
    """
    source = detect_language(text)
    target = "en" if source == "ar" else "ar"
    parts = []
    for chunk in split_text_for_translation(text):
        translated = GoogleTranslator(source=source, target=target).translate(chunk)
        if translated:
            parts.append(translated)
    translated = " ".join(parts)
    if not translated:
        raise RuntimeError("Translation returned an empty result.")
    return source, target, translated


# ---------------------------------------------------------------------------
# Result / error popups
# ---------------------------------------------------------------------------
def show_result_popup(root: tk.Tk, original: str, translated: str,
                      source: str, target: str) -> None:
    """Small popup showing the original text and its translation."""
    popup = tk.Toplevel(root)
    popup.title(f"{APP_NAME} — Translation")
    popup.geometry("520x420")
    popup.attributes("-topmost", True)

    direction = {"ar": "Arabic", "en": "English"}
    tk.Label(
        popup,
        text=f"Original ({direction[source]}):",
        font=("Segoe UI", 10, "bold"),
    ).pack(anchor="w", padx=10, pady=(10, 0))
    original_box = scrolledtext.ScrolledText(popup, height=7, wrap="word",
                                             font=("Segoe UI", 11))
    original_box.pack(fill="both", expand=True, padx=10, pady=5)
    original_box.insert("1.0", original)
    original_box.configure(state="disabled")

    tk.Label(
        popup,
        text=f"Translation ({direction[target]}):",
        font=("Segoe UI", 10, "bold"),
    ).pack(anchor="w", padx=10, pady=(5, 0))
    translated_box = scrolledtext.ScrolledText(popup, height=7, wrap="word",
                                               font=("Segoe UI", 11))
    translated_box.pack(fill="both", expand=True, padx=10, pady=5)
    translated_box.insert("1.0", translated)
    translated_box.configure(state="disabled")

    def copy_translation() -> None:
        root.clipboard_clear()
        root.clipboard_append(translated)
        copy_btn.configure(text="Copied!")

    button_row = tk.Frame(popup)
    button_row.pack(fill="x", padx=10, pady=(0, 10))
    copy_btn = tk.Button(button_row, text="Copy translation",
                         command=copy_translation)
    copy_btn.pack(side="left")
    tk.Button(button_row, text="Close",
              command=popup.destroy).pack(side="right")


def show_error(root: tk.Tk, message: str) -> None:
    """Error dialog (always on top so the user sees it)."""
    messagebox.showerror(APP_NAME, message, parent=root)


# ---------------------------------------------------------------------------
# Screen-region selection (Ctrl+Alt+T)
# ---------------------------------------------------------------------------
class RegionSelector:
    """Fullscreen semi-transparent overlay; drag to select a rectangle.

    Calls `on_selected(bbox)` with (left, top, right, bottom) when the
    user releases the mouse, or `on_cancelled()` on Esc / right-click.
    """

    def __init__(self, root: tk.Tk, on_selected, on_cancelled):
        self.root = root
        self.on_selected = on_selected
        self.on_cancelled = on_cancelled
        self.start_x = self.start_y = 0
        self.rect_id = None

        self.window = tk.Toplevel(root)
        self.window.overrideredirect(True)
        self.window.attributes("-fullscreen", True)
        self.window.attributes("-topmost", True)
        # Slightly see-through so the user still sees the screen.
        self.window.attributes("-alpha", 0.35)
        self.window.configure(cursor="crosshair", background="black")

        self.canvas = tk.Canvas(self.window, highlightthickness=0,
                                background="black")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_text(
            self.window.winfo_screenwidth() // 2, 40,
            text="Drag to select a region  |  Esc to cancel",
            fill="white", font=("Segoe UI", 14, "bold"))

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.window.bind("<Escape>", lambda _e: self._cancel())
        self.canvas.bind("<Button-3>", lambda _e: self._cancel())

    def _on_press(self, event):
        self.start_x, self.start_y = event.x, event.y
        if self.rect_id:
            self.canvas.delete(self.rect_id)
        self.rect_id = self.canvas.create_rectangle(
            event.x, event.y, event.x, event.y,
            outline="yellow", width=2)

    def _on_drag(self, event):
        self.canvas.coords(self.rect_id,
                           self.start_x, self.start_y, event.x, event.y)

    def _on_release(self, event):
        bbox = (min(self.start_x, event.x), min(self.start_y, event.y),
                max(self.start_x, event.x), max(self.start_y, event.y))
        self.window.destroy()
        if bbox[2] - bbox[0] < 5 or bbox[3] - bbox[1] < 5:
            self.on_cancelled()  # accidental click, not a real selection
        else:
            self.on_selected(bbox)

    def _cancel(self):
        self.window.destroy()
        self.on_cancelled()


# ---------------------------------------------------------------------------
# Cross-thread UI dispatch
# ---------------------------------------------------------------------------
# Tkinter must only be touched from the UI thread, and even root.after()
# is not guaranteed safe when called from another thread. So background
# threads and the `keyboard` hook thread never call Tkinter directly —
# they enqueue a callable, and the UI thread drains the queue on a timer.
_ui_queue = queue.Queue()  # callables queued for the UI thread


def request_ui(func) -> None:
    """Queue `func` to run on the UI thread. Safe to call from any thread."""
    _ui_queue.put(func)


def poll_ui_queue(root: tk.Tk) -> None:
    """Run queued UI actions on the UI thread, then reschedule."""
    while True:
        try:
            action = _ui_queue.get_nowait()
        except queue.Empty:
            break
        try:
            action()
        except Exception as exc:  # noqa: BLE001 - show any failure to the user
            show_error(root, str(exc))
    root.after(100, lambda: poll_ui_queue(root))


# ---------------------------------------------------------------------------
# Translation jobs (run off the UI thread so the window never freezes)
# ---------------------------------------------------------------------------
def run_in_background(root: tk.Tk, job):
    """Run `job()` in a thread; show its error back on the UI thread."""
    def worker():
        try:
            job()
        except Exception as exc:  # noqa: BLE001 - show any failure to the user
            request_ui(lambda: show_error(root, str(exc)))

    threading.Thread(target=worker, daemon=True).start()


def ocr_region(bbox) -> str:
    """Capture a screen region and OCR it. Returns the extracted text."""
    image = ImageGrab.grab(bbox=bbox)
    # Upscale small captures: OCR is much more accurate on larger text.
    if image.width < 800:
        scale = 800 / image.width
        image = image.resize((800, int(image.height * scale)),
                             Image.LANCZOS)
    gray = image.convert("L")
    text = pytesseract.image_to_string(gray, lang=OCR_LANGS)
    return text.strip()


def translate_and_show(root: tk.Tk, text: str) -> None:
    """Translate `text` and show the popup. Raises with a clear message."""
    if not text or not text.strip():
        raise RuntimeError("No text found — try a larger region, or "
                           "select text that is clearer / bigger.")
    source, target, translated = translate_text(text.strip())
    request_ui(lambda: show_result_popup(root, text.strip(), translated,
                                         source, target))


# Guard against double-pressing Ctrl+Alt+T: opening a second overlay
# while one is already open would leave two fullscreen windows.
_region_selector_open = False


def on_translate_region(root: tk.Tk) -> None:
    """Ctrl+Alt+T handler: select a region, OCR it, translate it."""
    global _region_selector_open
    if _region_selector_open:
        return
    ok, message = check_tesseract()
    if not ok:
        show_error(root, message)
        return
    _region_selector_open = True
    root.withdraw()  # hide the main window while selecting

    def selected(bbox):
        global _region_selector_open
        _region_selector_open = False
        root.deiconify()
        run_in_background(
            root, lambda: translate_and_show(root, ocr_region(bbox)))

    def cancelled():
        global _region_selector_open
        _region_selector_open = False
        root.deiconify()

    RegionSelector(root, selected, cancelled)


def on_translate_selection(root: tk.Tk) -> None:
    """Ctrl+Alt+S handler: copy the mouse-selected text and translate it.

    Note: this path needs no OCR, so it does NOT check for Tesseract —
    it must work even when Tesseract is not installed.
    The clipboard must be read on the UI thread (Tkinter is not
    thread-safe); only the translation itself runs in the background.
    """

    def read_clipboard():
        # Runs on the UI thread via root.after — safe for Tkinter.
        try:
            text = root.clipboard_get()
        except tk.TclError:
            show_error(root,
                       "Could not read the clipboard.\n"
                       "Select some text with the mouse first, then press "
                       "Ctrl+Alt+S again.")
            return
        run_in_background(root, lambda: translate_and_show(root, text))

    # Simulate Ctrl+C so the selected text lands on the clipboard,
    # then read it on the UI thread after a short delay.
    keyboard.press_and_release("ctrl+c")
    root.after(500, read_clipboard)


# ---------------------------------------------------------------------------
# Main window + hotkeys
# ---------------------------------------------------------------------------
def build_main_window(root: tk.Tk) -> tk.Label:
    root.title(APP_NAME)
    root.geometry("420x260")
    root.resizable(False, False)

    tk.Label(root, text=APP_NAME, font=("Segoe UI", 16, "bold")).pack(pady=(15, 0))
    tk.Label(root, text="Screen translator — English ⇄ Arabic",
             font=("Segoe UI", 10)).pack(pady=(0, 15))

    tk.Label(root, text="Ctrl+Alt+T   Select a screen region and translate it",
             font=("Segoe UI", 11), anchor="w").pack(fill="x", padx=25)
    tk.Label(root, text="Ctrl+Alt+S   Translate the text selected with the mouse",
             font=("Segoe UI", 11), anchor="w").pack(fill="x", padx=25)

    status = tk.Label(root, text="Checking Tesseract…",
                      font=("Segoe UI", 10), fg="gray")
    status.pack(pady=(20, 0))

    tk.Button(root, text="Quit", width=12,
              command=root.destroy).pack(pady=(15, 0))
    return status


def main() -> None:
    # Sharp text on high-DPI Windows displays (ignored elsewhere).
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    root = tk.Tk()
    status_label = build_main_window(root)

    ok, message = check_tesseract()
    status_label.configure(text=message.split("\n")[0],
                           fg="green" if ok else "red")
    if not ok:
        # Warn once at startup, but still let the app open so the user
        # can read the shortcuts and fix the setup.
        root.after(500, lambda: show_error(root, message))

    try:
        # Hotkey callbacks run on the keyboard library's hook thread,
        # so they only enqueue an action — the UI thread runs it.
        keyboard.add_hotkey("ctrl+alt+t",
                            lambda: request_ui(lambda: on_translate_region(root)))
        keyboard.add_hotkey("ctrl+alt+s",
                            lambda: request_ui(lambda: on_translate_selection(root)))
    except Exception as exc:  # e.g. keyboard hook blocked
        messagebox.showerror(
            APP_NAME,
            "Could not register the global hotkeys.\n"
            "Try running Tarjimly as Administrator.\n\n"
            f"Details: {exc}")
        root.destroy()
        return

    # Drain queued UI actions (hotkeys, background results) on the UI thread.
    root.after(100, lambda: poll_ui_queue(root))

    root.mainloop()


if __name__ == "__main__":
    main()
