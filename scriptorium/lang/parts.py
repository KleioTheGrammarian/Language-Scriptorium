"""Dictionaries in one file or in parts.

A computer builds all of a language's dictionaries into one file: lexicon.db for Greek, latin.db for Latin. A phone downloads
them one by one, each into a file of its own beside where that would be: lexicon-lsj.db, latin-lewis.db, latin-words.db.
Opened together, the parts look like the one file: a table that several of them have is all of its rows, one part's after
another's."""
from __future__ import annotations

import os
import re
import sqlite3


def parts(path: str) -> dict[str, str]:
    """{"lsj": its file, …}: the parts of lexicon.db, or of another such file, that are here. Nothing if it's here whole."""
    folder, name = os.path.split(path)
    stem, kind = os.path.splitext(name)
    if os.path.exists(path) or not os.path.isdir(folder or "."):
        return {}
    its = re.compile(rf"{re.escape(stem)}-([a-z]+){re.escape(kind)}")
    return {m[1]: os.path.join(folder, m[0]) for m in map(its.fullmatch, sorted(os.listdir(folder or "."))) if m}


def there(path: str) -> bool:
    """Whether there's such a file, or any part of it."""
    return os.path.exists(path) or bool(parts(path))


def _uri(path: str) -> str:
    return "file:" + path.replace("\\", "/").replace("%", "%25").replace("?", "%3f").replace("#", "%23") + "?mode=ro"


def opened(path: str, **its) -> sqlite3.Connection:
    """The file, or its parts together, to read and nothing else. `its` is what sqlite3.connect() takes."""
    if not (files := list(parts(path).values())):
        return sqlite3.connect(_uri(path), uri=True, **its)
    db = sqlite3.connect(":memory:", uri=True, **its)
    having: dict[str, list[str]] = {}
    for n, file in enumerate(files):
        db.execute(f"ATTACH ? AS part{n}", (_uri(file),))
        for table, in db.execute(f"SELECT name FROM part{n}.sqlite_master WHERE type IN ('table', 'view')").fetchall():
            having.setdefault(table, []).append(f"SELECT * FROM part{n}.{table}")
    for table, them in having.items():
        db.execute(f"CREATE TEMP VIEW {table} AS {' UNION ALL '.join(them)}")
    return db
