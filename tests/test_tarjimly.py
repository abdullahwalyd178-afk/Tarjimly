"""Tests for Tarjimly (main.py).

The app depends on Windows-only libraries (keyboard, Tesseract) and on
Tkinter, so the tests stub those modules out before importing main.py
and exercise the pure logic plus the UI-thread / guard behaviour with a
fake root window.

Run with:  python -m pytest tests -v
"""

import os
import sys
import types

import pytest

# ---------------------------------------------------------------------------
# Stub out the heavy / platform-specific modules (before importing main)
# ---------------------------------------------------------------------------

# --- tkinter ---------------------------------------------------------------
tkinter_stub = types.ModuleType("tkinter")


class TclErrorStub(Exception):
    """Stand-in for tkinter.TclError (e.g. empty clipboard)."""


class _DummyWidget:
    """Accepts anything; used for Tk, Toplevel, Label, Button, ..."""

    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


tkinter_stub.Tk = _DummyWidget
tkinter_stub.Toplevel = _DummyWidget
tkinter_stub.Label = _DummyWidget
tkinter_stub.Button = _DummyWidget
tkinter_stub.Frame = _DummyWidget
tkinter_stub.Canvas = _DummyWidget
tkinter_stub.TclError = TclErrorStub

messagebox_stub = types.ModuleType("tkinter.messagebox")
messagebox_stub.calls = []  # (kind, title, message)


def _showerror(title, message, parent=None):
    messagebox_stub.calls.append(("error", title, message))


messagebox_stub.showerror = _showerror

scrolledtext_stub = types.ModuleType("tkinter.scrolledtext")
scrolledtext_stub.ScrolledText = _DummyWidget

tkinter_stub.messagebox = messagebox_stub
tkinter_stub.scrolledtext = scrolledtext_stub
sys.modules["tkinter"] = tkinter_stub
sys.modules["tkinter.messagebox"] = messagebox_stub
sys.modules["tkinter.scrolledtext"] = scrolledtext_stub

# --- keyboard --------------------------------------------------------------
keyboard_stub = types.ModuleType("keyboard")
keyboard_stub.press_calls = []


def _press_and_release(keys):
    keyboard_stub.press_calls.append(keys)


keyboard_stub.press_and_release = _press_and_release
keyboard_stub.add_hotkey = lambda *args, **kwargs: None
sys.modules["keyboard"] = keyboard_stub

# --- pytesseract -----------------------------------------------------------
pytesseract_stub = types.ModuleType("pytesseract")
pytesseract_stub.pytesseract = types.SimpleNamespace(tesseract_cmd=None)
pytesseract_stub.get_tesseract_version = lambda: "5.0.0"
pytesseract_stub.get_languages = lambda config="": ["eng", "ara"]
pytesseract_stub.image_to_string = lambda image, lang="": "stub ocr text"
sys.modules["pytesseract"] = pytesseract_stub

# --- deep_translator -------------------------------------------------------
deep_translator_stub = types.ModuleType("deep_translator")


class FakeTranslator:
    """Records every translate() call; echoes the input tagged."""

    calls = []

    def __init__(self, source, target):
        self.source = source
        self.target = target

    def translate(self, text):
        FakeTranslator.calls.append(text)
        return f"[{self.target}]{text}"


deep_translator_stub.GoogleTranslator = FakeTranslator
sys.modules["deep_translator"] = deep_translator_stub

# --- PIL -------------------------------------------------------------------
pil_stub = types.ModuleType("PIL")


class _FakeImage:
    def __init__(self, width=1000, height=500):
        self.width = width
        self.height = height

    def resize(self, size, *args, **kwargs):
        return _FakeImage(size[0], size[1])

    def convert(self, mode):
        return self


class _ImageModule:
    LANCZOS = 1

    @staticmethod
    def open(*args, **kwargs):
        return _FakeImage()


class _ImageGrabModule:
    @staticmethod
    def grab(bbox=None):
        return _FakeImage()


pil_stub.Image = _ImageModule
pil_stub.ImageGrab = _ImageGrabModule
sys.modules["PIL"] = pil_stub
sys.modules["PIL.Image"] = _ImageModule
sys.modules["PIL.ImageGrab"] = _ImageGrabModule

# --- now import the app under test -----------------------------------------
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import main  # noqa: E402


# ---------------------------------------------------------------------------
# Fake root window (stands in for tk.Tk; runs after() callbacks at once)
# ---------------------------------------------------------------------------
class FakeRoot:
    """Minimal tk.Tk stand-in.

    after() runs the callback immediately, so tests are deterministic.
    clipboard_get() records whether it was called from inside an
    after() callback (i.e. on the UI thread).
    """

    def __init__(self, clipboard_text=""):
        self._clipboard = clipboard_text
        self.after_calls = []
        self._in_after = False
        self.clipboard_read_in_after = False
        self.withdrawn = False
        # When False, after() only records the callback (no execution) —
        # needed for poll tests, where executing would loop forever.
        self.execute_after = True

    def after(self, ms, func):
        self.after_calls.append((ms, func))
        if not self.execute_after:
            return
        self._in_after = True
        try:
            func()
        finally:
            self._in_after = False

    def clipboard_get(self):
        if self._in_after:
            self.clipboard_read_in_after = True
        return self._clipboard

    def clipboard_clear(self):
        self._clipboard = ""

    def clipboard_append(self, text):
        self._clipboard = text

    def withdraw(self):
        self.withdrawn = True

    def deiconify(self):
        self.withdrawn = False

    def title(self, *args, **kwargs):
        pass

    def geometry(self, *args, **kwargs):
        pass

    def resizable(self, *args, **kwargs):
        pass

    def destroy(self):
        pass


@pytest.fixture(autouse=True)
def _reset_state():
    FakeTranslator.calls.clear()
    keyboard_stub.press_calls.clear()
    messagebox_stub.calls.clear()
    main._region_selector_open = False
    while not main._ui_queue.empty():
        main._ui_queue.get_nowait()
    yield
    main._region_selector_open = False
    while not main._ui_queue.empty():
        main._ui_queue.get_nowait()


# ---------------------------------------------------------------------------
# Language detection
# ---------------------------------------------------------------------------
def test_detect_language_arabic():
    assert main.detect_language("مرحبا بالعالم، كيف حالك؟") == "ar"


def test_detect_language_english():
    assert main.detect_language("Hello world, how are you?") == "en"


def test_detect_language_empty_defaults_to_english():
    assert main.detect_language("") == "en"


# ---------------------------------------------------------------------------
# Text chunking for the translation service (~5000 char limit)
# ---------------------------------------------------------------------------
def test_split_short_text_is_unchanged():
    text = "Hello, how are you today?"
    assert main.split_text_for_translation(text) == [text]


def test_split_long_text_chunks_stay_under_limit():
    sentences = [f"This is sentence number {i} with some words in it."
                 for i in range(120)]
    text = " ".join(sentences)
    assert len(text) > 5000
    chunks = main.split_text_for_translation(text)
    assert len(chunks) > 1
    assert all(len(c) <= main.MAX_TRANSLATE_CHARS for c in chunks)
    assert " ".join(chunks) == text


def test_split_single_overlong_sentence_is_hard_split():
    text = "x" * 10000
    chunks = main.split_text_for_translation(text)
    assert len(chunks) == 3
    assert all(len(c) <= main.MAX_TRANSLATE_CHARS for c in chunks)
    assert "".join(chunks) == text


def test_translate_text_splits_long_text_into_several_calls(monkeypatch):
    monkeypatch.setattr(main, "GoogleTranslator", FakeTranslator)
    sentences = [f"Sentence {i} here." for i in range(400)]
    text = " ".join(sentences)
    assert len(text) > 5000
    source, target, translated = main.translate_text(text)
    assert source == "en"
    assert target == "ar"
    assert len(FakeTranslator.calls) > 1
    assert all(len(c) <= main.MAX_TRANSLATE_CHARS for c in FakeTranslator.calls)
    assert translated == " ".join(f"[ar]{c}" for c in FakeTranslator.calls)


def test_translate_text_short_text_is_one_call(monkeypatch):
    monkeypatch.setattr(main, "GoogleTranslator", FakeTranslator)
    source, target, translated = main.translate_text("Hello world")
    assert (source, target) == ("en", "ar")
    assert FakeTranslator.calls == ["Hello world"]
    assert translated == "[ar]Hello world"


# ---------------------------------------------------------------------------
# Ctrl+Alt+S: no Tesseract needed, clipboard read on the UI thread
# ---------------------------------------------------------------------------
def test_translate_selection_does_not_require_tesseract(monkeypatch):
    """Ctrl+Alt+S translates from the clipboard — it must work even
    when Tesseract is not installed at all."""
    def _fail_if_called():
        raise AssertionError("check_tesseract must not be called for Ctrl+Alt+S")

    monkeypatch.setattr(main, "check_tesseract", _fail_if_called)
    monkeypatch.setattr(main, "GoogleTranslator", FakeTranslator)
    monkeypatch.setattr(main, "run_in_background", lambda root, job: job())
    shown = []
    monkeypatch.setattr(main, "show_result_popup",
                        lambda root, original, translated, s, t: shown.append(
                            (original, translated, s, t)))

    root = FakeRoot(clipboard_text="Hello world")
    main.on_translate_selection(root)

    # The result popup is queued for the UI thread — drain the queue
    # the way poll_ui_queue() does before asserting on it.
    while not main._ui_queue.empty():
        main._ui_queue.get_nowait()()

    assert keyboard_stub.press_calls == ["ctrl+c"]
    assert shown == [("Hello world", "[ar]Hello world", "en", "ar")]


def test_translate_selection_reads_clipboard_on_ui_thread(monkeypatch):
    """clipboard_get() must run inside a root.after() callback (the UI
    thread), never from a background worker thread."""
    monkeypatch.setattr(main, "GoogleTranslator", FakeTranslator)
    monkeypatch.setattr(main, "run_in_background", lambda root, job: job())
    monkeypatch.setattr(main, "show_result_popup", lambda *a, **k: None)

    root = FakeRoot(clipboard_text="Hello world")
    main.on_translate_selection(root)

    assert root.clipboard_read_in_after is True
    assert any(ms == 500 for ms, _ in root.after_calls)


# ---------------------------------------------------------------------------
# UI queue: cross-thread dispatch (hotkeys + background threads)
# ---------------------------------------------------------------------------
def test_request_ui_only_enqueues():
    """Enqueueing from any thread must not run the action and must not
    touch Tkinter at all — the UI thread runs it later."""
    ran = []
    main.request_ui(lambda: ran.append(True))
    assert ran == []
    assert main._ui_queue.qsize() == 1
    main._ui_queue.get_nowait()()
    assert ran == [True]


def test_poll_ui_queue_runs_actions_and_reschedules():
    ran = []
    main.request_ui(lambda: ran.append("region"))
    root = FakeRoot()
    root.execute_after = False  # record the reschedule, do not loop
    main.poll_ui_queue(root)
    assert ran == ["region"]
    assert any(ms == 100 for ms, _ in root.after_calls)


def test_poll_ui_queue_empty_queue_only_reschedules():
    root = FakeRoot()
    root.execute_after = False
    main.poll_ui_queue(root)
    assert root.after_calls and root.after_calls[0][0] == 100


# ---------------------------------------------------------------------------
# Ctrl+Alt+T: double press must not open two overlays
# ---------------------------------------------------------------------------
def test_region_double_press_opens_one_overlay(monkeypatch):
    monkeypatch.setattr(main, "check_tesseract", lambda: (True, "ok"))

    class FakeSelector:
        instances = []

        def __init__(self, root, on_selected, on_cancelled):
            self.on_selected = on_selected
            self.on_cancelled = on_cancelled
            FakeSelector.instances.append(self)

    monkeypatch.setattr(main, "RegionSelector", FakeSelector)

    root = FakeRoot()
    main.on_translate_region(root)
    main.on_translate_region(root)  # second press while overlay is open
    assert len(FakeSelector.instances) == 1

    # After cancelling, a new press may open an overlay again.
    FakeSelector.instances[0].on_cancelled()
    main.on_translate_region(root)
    assert len(FakeSelector.instances) == 2


# ---------------------------------------------------------------------------
# Tesseract lookup
# ---------------------------------------------------------------------------
def test_find_tesseract_prefers_env_var(monkeypatch, tmp_path):
    fake_exe = tmp_path / "tesseract.exe"
    fake_exe.write_text("fake")
    monkeypatch.setenv("TESSERACT_CMD", str(fake_exe))
    assert main.find_tesseract() == str(fake_exe)


def test_find_tesseract_returns_none_when_missing(monkeypatch):
    monkeypatch.delenv("TESSERACT_CMD", raising=False)
    monkeypatch.setattr(main.shutil, "which", lambda name: None)
    monkeypatch.setattr(main.os.path, "isfile", lambda path: False)
    assert main.find_tesseract() is None
