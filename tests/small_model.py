"""A model like OdyCy's and LatinCy's for the phone (scriptorium/importing/by_network.py), with numbers made up by chance and
a table of a few headwords: what it says a word is means nothing, but it's always the same.

    python -m tests.small_model         writes tests/in_browser/network_case.js, which has what the network makes of some words, for
                                        the browser's own to be compared with (test_network.js)"""
from __future__ import annotations

import json
import os
import random
import sqlite3
import zlib
from array import array
from contextlib import closing

from scriptorium.importing.by_network import FIRST, InPython

WIDE, PIECES, LAYERS, KINDS, ROWS = 16, 2, 2, 4, 20
LABELS = [["NOUN", "Case=Acc|Gender=Masc|Number=Sing"], ["VERB", "Mood=Ind|Number=Sing|Person=3|VerbForm=Fin"], ["ADV", ""], ["DET", "Case=Nom"],
          ["PROPN", "Case=Nom|Gender=Masc"]]
# (keep all of it; take one letter off the end; ου becomes ος there)
TREES = [[0, 0, -1, -1], [0, 1, -1, 3], [0, 2, -1, 4], ["ν", ""], ["ου", "ος"]]
HEADS = {"λόγου": "λόγος", "τοῦ": "ὁ", "ἀνδρῶν": "ἀνήρ", "ἵππος": "ἵππος",
         "ἔχει": [["ἔχω", 9, ["VERB", *[""] * 15]], ["ἔχις", 1, ["NOUN", *[""] * 15]]]}
CASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "in_browser", "network_case.js")


def tables(vectors: bool) -> list[tuple[str, int, int, int, bytes, bytes]]:
    """The network's numbers, as a model's file has them."""
    rng, out = random.Random(7), []

    def add(name: str, rows: int, columns: int, size: int, large: float = 1.0):
        most = 127 if size == 1 else 32767
        out.append((name, rows, columns, size, array("b" if size == 1 else "h", [rng.randint(-most, most) for _ in range(rows * columns)]).tobytes(),
                    array("f", [large * rng.uniform(.5, 1) / most for _ in range(rows)]).tobytes()))
    for k in range(KINDS):
        add(f"e{k}", ROWS, WIDE, 1)
    if vectors:
        add("v", ROWS, WIDE, 1)
    for n in range(LAYERS + 1):
        add(f"w{n}", WIDE * PIECES, WIDE * (KINDS + vectors if n == 0 else 3), 2, .3)
        add(f"b{n}", 1, WIDE * PIECES, 2)
        add(f"n{n}", 2, WIDE, 2)
    for name, rows, size in (("m", len(LABELS), 2), ("l", 3, 1)):
        add(name, rows, WIDE, size)
        add(f"b{name}", 1, rows, 2)
    return out


def make(path: str, name: str = "odycy") -> None:
    """Write one."""
    latin = name == "latincy"
    about = {"name": name, "lang": "la" if latin else "grc", "seeds": [8, 9, 10, 11], "sizes": [ROWS] * KINDS, "layers": LAYERS, "first": 3}
    if latin:
        about["floret"] = {"rows": ROWS, "minn": 3, "maxn": 4, "hash_count": 2, "hash_seed": 2166136261, "bow": "<", "eow": ">"}
    parts = {"about": about, "norms": {"δ’": "δέ"}, "symbols": {"cum": 5}, "labels": LABELS, "trees": TREES, "chosen": [0, 1, 2],
             "heads": {} if latin else HEADS, "cutting": {
                 "prefix": r"^[(“]", "suffix": r"[.,;·:)”]$", "infix": "—", "whole": {"M.": ["M."], ";)": [";)"], "ab.c": ["ab", ".c"]}}}
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE parts (name TEXT PRIMARY KEY, its BLOB)")
        db.execute("CREATE TABLE tables (name TEXT PRIMARY KEY, rows INTEGER, columns INTEGER, size INTEGER, its BLOB, scale BLOB)")
        db.executemany("INSERT INTO parts VALUES (?, ?)", [(k, zlib.compress(json.dumps(v, ensure_ascii=False).encode())) for k, v in parts.items()])
        db.executemany("INSERT INTO tables VALUES (?, ?, ?, ?, ?, ?)", tables(latin))


def case() -> dict:
    """What the network makes of ten words: what it's asked, and what it says."""
    rng, net, its = random.Random(3), InPython(), tables(True)
    for t in its:
        net.load(*t)
    net.ready(LAYERS, KINDS, True)
    many = [rng.randint(1, 5) for _ in range(10)]
    asked = [array("I", x).tobytes() for x in ([rng.randrange(ROWS) for _ in range(10 * KINDS * 4)], [rng.randrange(ROWS) for _ in range(sum(many))],
                                               [sum(many[:k + 1]) for k in range(10)])]
    net.words(*asked)
    ids, wants = array("I", [rng.randrange(10) for _ in range(12)]).tobytes(), bytes(k % 2 for k in range(9))
    return {"layers": LAYERS, "kinds": KINDS, "first": FIRST, "tables": [[*t[:4], t[4].hex(), t[5].hex()] for t in its], "words": [x.hex() for x in asked],
            "read": [ids.hex(), 2, 11, wants.hex()], "says": net.read(ids, 2, 11, wants).hex()}


def written() -> str:
    """The case as the browser's test reads it."""
    return ("// Made by tests/small_model.py: what a network with numbers made up by chance makes of ten words\nexport default "
            + json.dumps(case(), separators=(",", ":")) + ";\n")


if __name__ == "__main__":
    with open(CASE, "w", encoding="utf-8", newline="\n") as f:
        f.write(written())
