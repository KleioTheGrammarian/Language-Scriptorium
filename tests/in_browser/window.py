"""A stand-in for tkinter in the browser, where there are no windows. The modules of the windows can be imported with it, and so
the files of tests that have something for them as well as for the core. A test that makes a window is skipped."""
import sys
import types
import unittest

WHY = "it needs a window"
PARTS = ("font", "ttk", "filedialog", "messagebox", "simpledialog", "colorchooser", "constants", "dnd", "scrolledtext")


def no_window(*_, **__):
    """There's none to be had."""
    raise unittest.SkipTest(WHY)


class Widget:
    """What every class of tkinter's is here: it can be built on, and not made."""
    __init__ = no_window


class Stand(types.ModuleType):
    """tkinter, or a part of it: whatever it's asked for."""
    __path__: list = []

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        if name == "TclError":
            its = type(name, (Exception,), {})
        elif name.isupper():
            its = name.lower()
        elif name[0].isupper():
            its = type(name, (Widget,), {})
        else:
            its = no_window
        setattr(self, name, its)
        return its


def stand_in():
    """Put it in tkinter's place, unless tkinter is there."""
    try:
        import tkinter                              # noqa: F401
        return
    except ImportError:
        pass
    top = sys.modules["tkinter"] = Stand("tkinter")
    top.TkVersion, top.TclVersion = 8.6, 8.6
    for name in PARTS:
        its = sys.modules[f"tkinter.{name}"] = Stand(f"tkinter.{name}")
        setattr(top, name, its)
    sys.modules["_tkinter"] = Stand("_tkinter")
    sys.modules["_tkinter"].TclError = top.TclError
