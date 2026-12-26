"""A text that comes ready-made, in a file of its own, put into the library: that's how a phone gets its texts. A computer or
GitHub has read it, headwords and all, and made the file (maintenance/build_phone.py).

The file has the library's own tables (schema.py), with only this text in them and the headwords and parses it needs. Their
numbers are those of the library it's from: here they're given the numbers they have in this one."""
from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Generator
from contextlib import closing

from scriptorium.texts.moves import follow

AT_ONCE = 300                                           # passages, between two pauses
THEIRS = ("passages", "sections", "work_forms")         # the tables with something of each text, besides `works`


def _numbers(db: sqlite3.Connection, table: str, columns: tuple[str, ...], known: int, rows) -> dict[int, int]:
    """{number in the file: number here} for its headwords, or its parses: those that are new are put in. What makes two of them
    the same is their first `known` columns."""
    here = {tuple(r[1:]): r[0] for r in db.execute(f"SELECT id, {', '.join(columns[:known])} FROM {table}")}
    taken, out, marks = set(here.values()), {}, ", ".join("?" * (len(columns) + 1))
    for number, *its in rows:
        same = tuple(its[:known])
        if same not in here:
            new = number if number not in taken else max(taken) + 1
            db.execute(f"INSERT INTO {table} (id, {', '.join(columns)}) VALUES ({marks})", (new, *its))
            here[same] = new
            taken.add(new)
        out[number] = here[same]
    return out


def taking_in(db: sqlite3.Connection, path: str) -> Generator[None, None, str]:
    """Put the text in the file at `path` into a library, in place of the copy that's there, if one is. In small steps (turns.py);
    its answer is the text's urn. The text is on the list only when all of it is there."""
    with closing(sqlite3.connect(path)) as its:
        work, = its.execute("SELECT * FROM works").fetchall()
        urn, columns = work[0], [r[1] for r in its.execute("PRAGMA table_info(works)")]
        if db.execute("SELECT 1 FROM works WHERE urn = ?", (urn,)).fetchone():
            follow(db, urn, [(*row, []) for row in its.execute(
                "SELECT seq, COALESCE(cite, ''), kind, text FROM passages ORDER BY seq")])
            yield
        db.execute("DELETE FROM works WHERE urn = ?", (urn,))
        for table in THEIRS:
            db.execute(f"DELETE FROM {table} WHERE urn = ?", (urn,))
        lemmas = _numbers(db, "lemmas", ("key", "lemma", "pos"), 1,
                          its.execute("SELECT id, key, lemma, pos FROM lemmas ORDER BY id"))
        morphs = _numbers(db, "morphs", ("pos", "feats"), 2, its.execute("SELECT id, pos, feats FROM morphs ORDER BY id"))
        db.commit()
        yield
        same = all(a == b for numbers in (lemmas, morphs) for a, b in numbers.items())
        rows = its.execute("SELECT urn, seq, cite, kind, text, toks FROM passages ORDER BY seq")
        while some := rows.fetchmany(AT_ONCE):
            if not same:
                some = [(*r[:5], json.dumps([[s, e, lemmas.get(l, l), morphs.get(m, m)] for s, e, l, m in json.loads(r[5])],
                                            separators=(",", ":"))) for r in some]
            db.executemany("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, ?, ?, ?, ?, ?)", some)
            db.commit()
            yield
        db.executemany("INSERT INTO sections VALUES (?, ?, ?, ?)", its.execute("SELECT urn, seq, at, n FROM sections"))
        rows = its.execute("SELECT urn, lemma_id, form_key, pos, count FROM work_forms")
        while some := rows.fetchmany(10 * AT_ONCE):
            db.executemany("INSERT INTO work_forms VALUES (?, ?, ?, ?, ?)",
                           [(u, lemmas.get(l, l), *rest) for u, l, *rest in some])
            db.commit()
            yield
        db.executemany("INSERT OR IGNORE INTO meta VALUES (?, ?)", its.execute("SELECT key, value FROM meta"))
        db.execute(f"INSERT INTO works ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})", work)
        db.execute("UPDATE works SET imported = ? WHERE urn = ?", (time.time(), urn))           # (it tells one copy from another)
        db.commit()
    return urn


def set_apart(library: str, urn: str, to: str) -> None:
    """The other way round: a new file with one text of a library, for taking_in(). The same text always makes the same file,
    whatever numbers the library has for its headwords and whenever it was read: here they're counted as they come."""
    from scriptorium.texts.schema import TABLES, VERSION
    with closing(sqlite3.connect(to)) as db:
        db.executescript(TABLES)
        db.execute("ATTACH ? AS its", (library,))
        for table in ("works", "sections"):
            names = ", ".join(r[1] for r in db.execute(f"PRAGMA table_info({table})") if r[1] != "id")
            db.execute(f"INSERT INTO {table} ({names}) SELECT {names} FROM its.{table} WHERE urn = ? ORDER BY rowid", (urn,))
        db.execute("UPDATE works SET imported = 0")
        numbers: tuple[dict, dict] = {None: None}, {None: None}         # {a headword's or a parse's number there: here}

        def here(which: int, n: int | None) -> int | None:
            return numbers[which].setdefault(n, len(numbers[which]))
        for row in db.execute("SELECT urn, seq, cite, kind, text, toks FROM its.passages WHERE urn = ? ORDER BY seq",
                              (urn,)).fetchall():
            toks = [[s, e, here(0, lemma), here(1, morph)] for s, e, lemma, morph in json.loads(row[5])]
            db.execute("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, ?, ?, ?, ?, ?)",
                       (*row[:5], json.dumps(toks, separators=(",", ":"))))
        forms = db.execute("SELECT lemma_id, form_key, pos, count FROM its.work_forms WHERE urn = ? "
                           "ORDER BY form_key, pos, count", (urn,)).fetchall()
        db.executemany("INSERT INTO work_forms (urn, lemma_id, form_key, pos, count) VALUES (?, ?, ?, ?, ?)",
                       sorted((urn, here(0, lemma), *rest) for lemma, *rest in forms))
        for which, table in enumerate(("lemmas", "morphs")):
            columns = ", ".join(r[1] for r in db.execute(f"PRAGMA table_info({table})") if r[1] != "id")
            for n, new in numbers[which].items():
                if n is not None:
                    db.execute(f"INSERT INTO {table} (id, {columns}) SELECT ?, {columns} FROM its.{table} WHERE id = ?", (new, n))
        db.execute("INSERT INTO meta SELECT key, value FROM its.meta WHERE key = 'engine'")
        # (what a library works out by itself: a phone makes the indexes when it takes the text in)
        for name, in db.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL").fetchall():
            db.execute(f"DROP INDEX {name}")
        db.execute(f"PRAGMA user_version = {VERSION}")
        db.commit()
        db.execute("DETACH its")
        db.execute("VACUUM")                            # (the indexes leave a fourth of it empty)
