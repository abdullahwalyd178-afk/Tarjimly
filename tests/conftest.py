"""Make GUI-controller tests importable on headless CI runners.

tarjimly.py imports tkinter at module level; where Tk is unavailable
(e.g. a bare Ubuntu runner) stub just enough of it for import. The
tests never create real widgets.
"""
import sys
import types

try:
    import tkinter
    import tkinter.ttk  # noqa: F401
except Exception:  # noqa: BLE001 - deliberate: surface/skip, never crash the app
    tk = types.ModuleType("tkinter")

    class TclError(Exception):
        pass

    class _Widget:
        def __init__(self, *args, **kwargs):
            pass

        def __getattr__(self, name):
            return lambda *args, **kwargs: None

    for name in ("Tk", "Toplevel", "Canvas", "Text", "StringVar", "BooleanVar"):
        setattr(tk, name, _Widget)
    tk.TclError = TclError
    ttk = types.ModuleType("tkinter.ttk")
    for name in ("Frame", "Button", "Label", "Radiobutton", "Checkbutton"):
        setattr(ttk, name, _Widget)
    tk.ttk = ttk
    sys.modules["tkinter"] = tk
    sys.modules["tkinter.ttk"] = ttk
