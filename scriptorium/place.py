"""What the place this runs in can do. On a computer that's everything. In a phone's browser (Pyodide) Python has no threads and
starts no other programs, SQLite has no memory to share, and something nested too deeply raises no error but ends Python."""
from __future__ import annotations

import json
import re
import sqlite3
import sys

IN_BROWSER = sys.platform == "emscripten"
PATIENCE = 0 if IN_BROWSER else 15                      # seconds to wait for a database that's in use: alone, it'd be in vain
DEEPEST = 100                                           # nothing of Scriptorium's own is nested a tenth as deep
_STRINGS = re.compile(r'"(?:[^"\\]|\\.)*"', re.S)
_NOT_BRACKETS = re.compile(r"[^][{}]+")


class NotHere(OSError):
    """Something that only a computer can do was asked for in a phone's browser."""


def journal(db: sqlite3.Connection) -> None:
    """Have a database written so that reading it never waits for whoever writes: with a write-ahead log, which programs share the
    memory of. In a browser there's only one program, and no such memory."""
    db.execute(f"PRAGMA journal_mode = {'TRUNCATE' if IN_BROWSER else 'WAL'}")


def deeper_than(text: str, most: int) -> bool:
    """Whether what's in brackets in a JSON text is nested deeper than this."""
    left = _NOT_BRACKETS.sub("", _STRINGS.sub("", text))
    for _ in range(most):                               # (each time, the innermost go)
        less = left.replace("[]", "").replace("{}", "")
        if len(less) == len(left):
            return left.count("[") + left.count("{") > most         # (none is left, or they don't match, which json will say)
        left = less
    return bool(left)


def loads(text: str | bytes) -> object:
    """json.loads() for a file that anybody may have made. Like json's own, it raises RecursionError for one that's nested without
    end, also where that would have been the end of Python."""
    if IN_BROWSER:
        if isinstance(text, (bytes, bytearray)):
            text = text.decode(json.detect_encoding(text), "surrogatepass")
        if deeper_than(text, DEEPEST):
            raise RecursionError("it's nested too deeply")
    return json.loads(text)
