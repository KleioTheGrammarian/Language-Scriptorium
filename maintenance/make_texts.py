"""Reads the texts that phones get ready-made: every word with its headword and form, as the models find them. The phone app's
own build puts them in files (maintenance/build_phone.py), from the library.db this makes.

  python -m maintenance.make_texts --data FOLDER --to FOLDER [--at-once 5] [--few]

--data is a folder of Scriptorium's own with lexicon.db, latin.db, morph.db and library.db, and OdyCy's table in sources/.
It's only read: for the dictionaries, the catalog, and the texts in it that are read as well as they would be now. --to is
where the library is made. It can be stopped, and goes on from there when it's run again. Which texts: the starters, those of
the reading sets, and everything by the same authors that has an English translation (--few: without these).

It needs OdyCy and LatinCy, as the program installs them. The texts are downloaded from the collections on GitHub."""
from __future__ import annotations

import argparse
import contextlib
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

from scriptorium import paths
from scriptorium.importing.repositories import SOURCES
from scriptorium.importing.sources import STARTERS
from scriptorium.lang.languages import lang_of_urn
from scriptorium.texts import translations
from scriptorium.texts.library import Library, group_of
from scriptorium.texts.reading_sets import the_sets
from scriptorium.texts.taking_in import set_apart, taking_in
from scriptorium.turns import finish

DICTIONARIES = ("lexicon.db", "latin.db", "morph.db")
TABLE = os.path.join("sources", "odycy_table.json")
LISTS = ("catalog", "names", "lookup")                  # what a library has besides its texts


def wanted(catalog: dict[str, int], few: bool = False) -> list[str]:
    """Which texts to have, of a catalog's, {urn: how large it is}: those for beginners and of the reading sets first, and
    then the rest, the shortest first."""
    first = list(dict.fromkeys([u for its in STARTERS.values() for u in its] + [u for s in the_sets() for u in s.urns()]))
    authors, shared = {group_of(u) for u in first}, translations.shared()
    more = [] if few else [u for u in sorted(catalog, key=lambda u: (catalog[u], u)) if group_of(u) in authors and shared.of(u)]
    return [u for u in dict.fromkeys(first + more) if u in catalog]


def _empty(path: str, like: str):
    """A library without texts, but with the lists that another has."""
    library = Library(path)
    library.begin()
    with contextlib.closing(library.db) as db:
        db.execute("ATTACH ? AS its", (like,))
        for table in LISTS:
            db.execute(f"DELETE FROM {table}")
            db.execute(f"INSERT INTO {table} SELECT * FROM its.{table}")
        db.commit()


def _bring(library: Library, other: str, urns: list[str]):
    """Put these texts of another library into this one."""
    with tempfile.TemporaryDirectory() as tmp:
        for n, urn in enumerate(urns):
            path = os.path.join(tmp, f"{n}.db")
            set_apart(other, urn, path)
            finish(taking_in(library.db, path))
            os.remove(path)
    library.forget()


def _good(path: str) -> list[str]:
    """The texts of a library that needn't be read again."""
    library = Library(path)
    with contextlib.closing(library.db):
        outdated = library.outdated()
        return [w["urn"] for w in library.works() if w["source"] in SOURCES and w["urn"] not in outdated]


def _shares(urns: list[str], sizes: dict[str, int], n: int) -> list[list[str]]:
    """The work divided among so many, each in the order it came."""
    out, load = [[] for _ in range(n)], [0] * n
    for urn in urns:
        k = load.index(min(load))
        out[k].append(urn)
        load[k] += sizes[urn]
    return [its for its in out if its]


def make(data: str, to: str, at_once: int = 5, few: bool = False) -> str:
    """The library, in a folder: where it is."""
    os.makedirs(os.path.join(to, "sources"), exist_ok=True)
    for name in (*DICTIONARIES, TABLE):
        if not os.path.exists(os.path.join(to, name)):
            shutil.copy(os.path.join(data, name), os.path.join(to, name))
    path = os.path.join(to, "library.db")
    with tempfile.TemporaryDirectory() as tmp:
        old = os.path.join(tmp, "library.db")           # (it's brought up to date as it's opened)
        with contextlib.closing(sqlite3.connect(os.path.join(data, "library.db"))) as its, contextlib.closing(
                sqlite3.connect(old)) as db:
            its.backup(db)
        fresh = not os.path.exists(path)
        if fresh:
            Library(old).db.close()
            _empty(path, old)
        library = Library(path)
        if fresh:
            _bring(library, old, _good(old))
    sizes = {u: size or 0 for u, size in library.q("SELECT urn, size FROM catalog")}

    def left_over():
        """What the last run had read when it was stopped."""
        for name in sorted(os.listdir(to)):
            if name.startswith("share-") and name.endswith(".db"):
                share = os.path.join(to, name)
                _bring(library, share, _good(share))
                os.remove(share)
    left_over()
    have = {w["urn"] for w in library.works()}
    todo = [u for u in wanted(sizes, few) if u not in have]
    size = sum(sizes[u] for u in todo) / 1e6
    print(f"{len(have)} texts are there, {len(todo)} are to be read, from {size:.0f} MB of files", flush=True)
    by_lang: dict[str, list[str]] = {}
    for urn in todo:
        by_lang.setdefault(lang_of_urn(urn), []).append(urn)
    total, running = sum(sizes[u] for u in todo) or 1, []
    env = {**os.environ, "SCRIPTORIUM_DATA": os.path.abspath(to), "OMP_NUM_THREADS": "2", "PYTHONUTF8": "1"}
    for lang, urns in by_lang.items():
        n = max(1, round((at_once - len(by_lang) + 1) * sum(sizes[u] for u in urns) / total)) if len(by_lang) > 1 else at_once
        for k, share in enumerate(_shares(urns, sizes, n)):
            name = os.path.join(to, f"share-{lang}-{k}")
            _empty(name + ".db", path)
            with open(name + ".txt", "w", encoding="utf-8") as f:
                f.write("\n".join(share))
            command = [paths.venv_python(paths.nlp_venv()), "-u", "-m", "scriptorium.tools.build_library", "--db", name + ".db",
                       "--works-file", name + ".txt", "--engine", "odycy"]
            with open(name + ".log", "w", encoding="utf-8") as log:
                running.append((name, len(share), subprocess.Popen(command, cwd=paths.APP_DIR, env=env, stdout=log, stderr=log)))
    begun = time.time()
    try:
        while any(p.poll() is None for _, _, p in running):
            time.sleep(30)
            done = []
            for name, n, _ in running:
                with open(name + ".log", encoding="utf-8", errors="replace") as f:
                    done.append(f"{f.read().count(' words')}/{n}")
            print(f"{(time.time() - begun) / 60:5.1f} min: {', '.join(done)}", flush=True)
    finally:
        for _, _, p in running:
            if p.poll() is None:
                p.terminate()
                p.wait()
        left_over()
    have = {w["urn"] for w in library.works()}
    missing = [u for u in todo if u not in have]
    print(f"{len(have)} texts, {sum(w['n_tokens'] for w in library.works()):,} words."
          + (f" Not read: {', '.join(missing)}" if missing else ""))
    library.db.close()
    return path


def main():
    """Make it, as the command line says."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="a folder with lexicon.db, latin.db, morph.db, library.db and sources/")
    ap.add_argument("--to", required=True, help="the folder to make the library in")
    ap.add_argument("--at-once", type=int, default=5, help="how many programs read at the same time (each takes about 1 GB)")
    ap.add_argument("--few", action="store_true", help="only the starters and the texts of the reading sets")
    args = ap.parse_args()
    if not os.path.exists(paths.venv_python(paths.nlp_venv())):
        sys.exit("OdyCy isn't installed: Settings in Scriptorium does that.")
    make(args.data, args.to, args.at_once, args.few)


if __name__ == "__main__":
    main()
