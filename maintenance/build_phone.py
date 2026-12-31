"""Build the phone app from the folder `phone` and the program's core: a website of plain files, which a phone keeps and then
needs no internet for.

    python -m maintenance.build_phone --data <folder>           into phone/_app, which git leaves out; the folder is one of
                                                                Scriptorium's own, with lexicon.db, latin.db and morph.db in it
    python -m maintenance.build_phone                           the same with the dictionaries that are there from the last time
    python -m maintenance.build_phone --like <app>              or with those of an app that was built before, somewhere else
    python -m http.server -d phone/_app 8000                    and then look at it at http://localhost:8000

It needs Python 3.14, as the core goes in compiled for the Python that runs on the phone (Pyodide's), and nothing else. That
Python is downloaded once, into phone/_python. The folder with the dictionaries is only read. docs/phone.md says how it all
fits together.

Only what may be passed on goes in. Middle Liddell and the short Greek meanings don't: whoever made them says nothing about
that. The most common Greek words have the short meanings of Scriptorium's own deck instead."""
from __future__ import annotations

import argparse
import ast
import base64
import contextlib
import glob
import gzip
import hashlib
import importlib.util
import json
import os
import py_compile
import re
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from dataclasses import dataclass

from scriptorium import net
from scriptorium.lang.greek import nfc
from scriptorium.importing.by_tables import Lookup
from scriptorium.importing.repositories import SOURCES
from scriptorium.lang.languages import LANG_NAMES, bare, lang_of_urn, match_key
from scriptorium.texts import translations
from scriptorium.texts.library import Library
from scriptorium.texts.looking_up import DICT_INFO
from scriptorium.texts.taking_in import set_apart
from scriptorium.version import VERSION

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHONE = os.path.join(ROOT, "phone")
OUT = os.path.join(PHONE, "_app")
MADE = "made-by-build_phone.txt"                        # what says that a folder can be emptied
PYTHON = os.path.join(PHONE, "_python")                 # Pyodide's files, which git leaves out
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/"             # where they're from; phone/python.json says which
MAGIC = 3627                                            # what files compiled by Python 3.14 begin with
PART = 4 * 1024 * 1024                                  # bytes of a dictionary downloaded at a time, before they're packed
NOT_THESE = ("tools", "ui")                             # what only a computer does
# what the core reads of resources/
RESOURCES = ("lengths", "other_headwords.tsv", "decks", "principal_parts", "names", "translations", "families",
             "reading_sets.json", "exercises", "greek_latin/models.tsv", "greek_latin/lookalikes.tsv", "editions/vulgate.tsv")
WORDS_LICENSE = "Creative Commons Attribution-NonCommercial 4.0"
# whose the texts are, and whose their headwords, by language
TEXT_CREDIT = {"first1k": "First Thousand Years of Greek, Harvard and Leipzig", "": "Perseus Digital Library, Tufts University"}
WORDS_CREDIT = {"grc": ("OdyCy and Morpheus", WORDS_LICENSE),
                "la": ("LatinCy and Whitaker’s Words", "Creative Commons Attribution-NonCommercial-ShareAlike 3.0")}
COUNTED = {"grc": "odycy_table.json"}                    # which of a computer's sources say how often a spelling is which word
ONE_WORD = re.compile(r"([^\W\d_]+)(?=,|$| \()")         # ποτε, of "ποτε (enclitic)"
NOT_MEANINGS = re.compile(r"[A-Z][\w.]*\.?[\w.]*|\W*|[a-z]'?\"?|\d.*")        # Smp, Il.Parv, h', 2
SHARE_ALIKE = "Creative Commons Attribution-ShareAlike 4.0"


@dataclass
class Pack:
    """Something the phone can download: a file for its folder. `needs` says what it's for."""
    name: str
    lang: str
    file: str
    title: str
    about: str
    credit: str
    license: str
    link: str
    kind: str = "dictionary"


def _of(d: str) -> tuple[str, str, str]:
    """A dictionary's title, who made it, and what to say of it."""
    its = DICT_INFO[d]
    return its["title"], f"{its['by']}. {its['about']}", its["credit"].split(", CC ")[0]


PACKS = (
    Pack("lsj", "grc", "lexicon-lsj.db", *_of("lsj"), SHARE_ALIKE, "https://github.com/PerseusDL/lexica"),
    Pack("greek-forms", "grc", "morph.db", "Greek word forms",
         "Which word a form belongs to: μῆνιν is a form of μῆνις. With it you can look up any form you meet.",
         "Morpheus (Perseus Digital Library); table by Giuseppe G. A. Celano", WORDS_LICENSE,
         "https://github.com/gcelano/LemmatizedAncientGreekXML"),
    Pack("lewis", "la", "latin-lewis.db", *_of("lewis"), SHARE_ALIKE, "https://github.com/PerseusDL/lexica"),
    Pack("ls", "la", "latin-ls.db", *_of("ls"), SHARE_ALIKE, "https://github.com/PerseusDL/lexica"),
    Pack("latin-forms", "la", "latin-words.db", "Latin word forms",
         "Which word a form belongs to: regem is a form of rēx. With it you can look up any form you "
         "meet. It has short meanings too.",
         "William Whitaker’s Words; Latin Core Vocabulary, Dickinson College Commentaries",
         "Free for any use; the vocabulary CC BY-SA",
         "https://github.com/mk270/whitakers-words"),
    Pack("odycy", "grc", "odycy.db", "OdyCy",
         "Reads each word of a Greek text in its sentence. With it, the texts that your phone reads by itself are read as well as the "
         "ready-made ones.",
         "Center for Humanities Computing, Aarhus University; made smaller for Scriptorium", "MIT",
         "https://huggingface.co/chcaa/grc_odycy_joint_sm", "model"),
    Pack("latincy", "la", "latincy.db", "LatinCy",
         "Reads each word of a Latin text in its sentence. With it, the texts that your phone reads by itself are read as well as the "
         "ready-made ones.",
         "Patrick J. Burns; made smaller for Scriptorium", "MIT", "https://huggingface.co/latincy/la_core_web_md", "model"),
    Pack("catalogue-grc", "grc", "catalogue-grc.db", "List of Greek texts",
         "Every text there is, with how often each word comes in it, to say how much of it you’d know; and how often each spelling "
         "is which word, to read texts with that nobody has read for the phone.",
         "Perseus Digital Library; First Thousand Years of Greek; the spellings from OdyCy, Center for Humanities Computing, "
         "Aarhus University (MIT)", SHARE_ALIKE, "https://github.com/PerseusDL", "catalogue"),
    Pack("catalogue-la", "la", "catalogue-la.db", "List of Latin texts",
         "Every text there is, with how often each word comes in it, to say how much of it you’d know.",
         "Perseus Digital Library, Tufts University", SHARE_ALIKE, "https://github.com/PerseusDL", "catalogue"),
)


# those that the program comes with, made from a file of resources/ as it is
SHIPPED = {"greek_latin/across.db": Pack(
    "greek-latin", "both", "across.db", "Greek and Latin",
    "Greek words in Latin and Latin words in Greek, and the Bible in both, for those who study both. The exercises with Greek and Latin "
    "together go by it.", "The Scriptorium authors, from Middle Liddell, LSJ, Lewis and Lewis & Short (Perseus Digital Library), the "
    "Dickinson College core vocabulary and Wilfred Major’s list, and by matching the verses of the Greek and the Latin Bible", SHARE_ALIKE,
    "https://github.com/PerseusDL/lexica")}


# ---------------------------------------------------------------- the dictionaries

@contextlib.contextmanager
def _made_from(source: str, to: str):
    """A new database, with another beside it as `its`, to copy from."""
    db = sqlite3.connect(to)
    db.execute("ATTACH ? AS its", (f"{source}",))
    yield db
    db.commit()
    db.execute("DETACH its")
    db.execute("VACUUM")
    db.close()


def _copied(db: sqlite3.Connection, table: str, where: str = "", rows: bool = True):
    """A table as the other database has it, with the rows that are wanted, in order, and its indexes."""
    db.execute(db.execute("SELECT sql FROM its.sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()[0])
    if rows:
        db.execute(f"INSERT INTO {table} SELECT * FROM its.{table} {where} ORDER BY rowid")
    for sql, in db.execute("SELECT sql FROM its.sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL",
                           (table,)).fetchall():
        db.execute(sql)


def common_words() -> list[tuple[str, str]]:
    """[(headword, meaning)] of Scriptorium's own deck of common Greek words, the most common first."""
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "resources", "decks", "Greek Top 1000", "*.tsv"))):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if not line.startswith("#") and not line.startswith("front\t"):
                    front, back, *_ = line.rstrip("\n").split("\t")
                    if head := ONE_WORD.match(nfc(front)):          # (not μέν...δέ)
                        out.append((head[1], back.strip()))
    return out


def meanings(head: str, gloss: str) -> str:
    """An entry's short meaning without what isn't one: authors and works that were set like meanings in the source ("Il.Parv,
    sing, crow, Smp, hoot"). They'd come to stand on cards."""
    its = gloss.split(", ")
    kept = [x for x in its if not NOT_MEANINGS.fullmatch(x)]
    return ", ".join(kept) if kept and not head[:1].isupper() else gloss


def make(pack: Pack, data: str, to: str):
    """A pack's file, from the dictionaries that a computer has built."""
    if pack.kind == "catalogue":
        _catalogue(pack, data, to)
        return
    if pack.kind == "model":                            # (maintenance/build_models.py has made it)
        shutil.copyfile(os.path.join(data, pack.file), to)
        return
    source = os.path.join(data, {"morph.db": "morph.db"}.get(pack.file, "lexicon.db" if pack.lang == "grc" else "latin.db"))
    with _made_from(source, to) as db:
        if pack.name in DICT_INFO:
            _copied(db, "entries", f"WHERE dict='{pack.name}'")
            _copied(db, "shortdefs", rows=False)        # (each can be the only one that's there, and this is asked for)
        if pack.name == "lsj":
            db.executemany("UPDATE entries SET gloss = ? WHERE id = ?", [
                (tidy, n) for n, head, gloss in db.execute("SELECT id, head, gloss FROM entries WHERE gloss != ''").fetchall()
                if (tidy := meanings(head, gloss)) != gloss])
            db.executemany("INSERT INTO shortdefs (head, key, bare, gloss, src, rank) VALUES (?, ?, ?, ?, 'Scriptorium', ?)",
                           [(head, match_key(head), bare(head), gloss, n) for n, (head, gloss) in enumerate(common_words())])
        elif pack.name == "latin-forms":
            for table in ("shortdefs", "core", "wh_entries", "wh_stems", "wh_infl"):
                _copied(db, table)
        elif pack.name == "greek-forms":
            _forms(db)


def _forms(db: sqlite3.Connection):
    """The table of Greek forms, a fifth smaller: each headword and each tag is written once. What asks for `forms` sees no
    difference."""
    db.executescript("""
        CREATE TABLE meta AS SELECT * FROM its.meta;
        CREATE TABLE heads (id INTEGER PRIMARY KEY, lemma TEXT NOT NULL);
        CREATE TABLE tags (id INTEGER PRIMARY KEY, tag TEXT NOT NULL);
        INSERT INTO heads (lemma) SELECT DISTINCT lemma FROM its.forms ORDER BY lemma;
        INSERT INTO tags (tag) SELECT DISTINCT tag FROM its.forms ORDER BY tag;
        CREATE UNIQUE INDEX heads_lemma ON heads(lemma);
        CREATE UNIQUE INDEX tags_tag ON tags(tag);
        CREATE TABLE each (key TEXT NOT NULL, n INTEGER NOT NULL, bare TEXT NOT NULL, head INTEGER NOT NULL, tag INTEGER NOT NULL,
                           PRIMARY KEY (key, n)) WITHOUT ROWID;
        INSERT INTO each SELECT f.key, f.rowid, f.bare, heads.id, tags.id FROM its.forms f JOIN heads ON heads.lemma = f.lemma
            JOIN tags ON tags.tag = f.tag ORDER BY f.key, f.rowid;
        DROP INDEX heads_lemma;
        DROP INDEX tags_tag;
        CREATE INDEX each_bare ON each(bare);
        CREATE VIEW forms AS SELECT each.key AS key, each.bare AS bare, heads.lemma AS lemma, tags.tag AS tag FROM each
            JOIN heads ON heads.id = each.head JOIN tags ON tags.id = each.tag;
    """)


def _catalogue(pack: Pack, data: str, to: str):
    """The list of a language's texts: what the program ships of them (texts/profiles.py), the library's catalogue, which says
    where each is, and for a language whose spellings OdyCy has counted, these."""
    name = os.path.join("profiles", f"{LANG_NAMES[pack.lang].lower()}.db")
    shipped = os.path.join(data, name)                  # (the tests have one of their own)
    with _made_from(shipped if os.path.exists(shipped) else os.path.join(ROOT, "resources", name), to) as db:
        for table in ("words", "texts"):
            _copied(db, table)
        db.execute("CREATE TABLE catalog (urn TEXT PRIMARY KEY, author TEXT, title TEXT, source TEXT, edition TEXT, "
                   "size INTEGER, author_grc TEXT, title_grc TEXT, grade_info TEXT)")
        with contextlib.closing(sqlite3.connect(os.path.join(data, "library.db"))) as library:
            rows = library.execute("SELECT urn, author, title, source, edition, size, author_grc, title_grc, grade_info "
                                   "FROM catalog ORDER BY urn").fetchall()
        db.executemany("INSERT INTO catalog VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            r for r in rows if r[3] in SOURCES and lang_of_urn(r[0]) == pack.lang])
        table = os.path.join(data, "sources", COUNTED.get(pack.lang, ""))
        if os.path.isfile(table):
            db.execute("CREATE TABLE spellings (form TEXT, lemma TEXT, pos TEXT, feats TEXT, times INTEGER)")
            db.executemany("INSERT INTO spellings VALUES (?, ?, ?, ?, ?)", Lookup.rows(table))


def packed(pack: Pack, path: str, to: str) -> dict:
    """Put a pack's file into parts, each packed by itself, so that a download can go on with the next one after a break. What
    the app needs to know of it: how large it is, and what its parts are called and must add up to."""
    with open(path, "rb") as f:
        whole = f.read()
    version, parts = hashlib.sha256(whole).hexdigest()[:12], []
    for k in range(0, len(whole), PART):
        data = gzip.compress(whole[k:k + PART], 9, mtime=0)
        name = f"{pack.name}-{version}-{k // PART + 1:02}.bin"
        with open(os.path.join(to, name), "wb") as f:
            f.write(data)
        parts.append({"name": name, "packed": len(data), "sum": hashlib.sha256(data).hexdigest()})
    return {"name": pack.name, "kind": pack.kind, "lang": pack.lang, "file": pack.file, "title": pack.title, "about": pack.about,
            "credit": pack.credit, "license": pack.license, "link": pack.link, "version": version, "size": len(whole), "part": PART,
            "packed": sum(p["packed"] for p in parts), "parts": parts}


def shipped(to: str) -> None:
    """Put those that the program comes with among the others, in place of what was there of them."""
    with open(os.path.join(to, "all.json"), encoding="utf-8") as f:
        its = json.load(f)
    names = {pack.name for pack in SHIPPED.values()}
    for old in (p for pack in its if pack["name"] in names for p in pack["parts"]):
        os.remove(os.path.join(to, old["name"]))
    its = [pack for pack in its if pack["name"] not in names]
    its += [packed(pack, os.path.join(ROOT, "resources", name), to) for name, pack in SHIPPED.items()]
    with open(os.path.join(to, "all.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(its, f, ensure_ascii=False, indent=1)


def dictionaries(data: str, to: str) -> list[dict]:
    """All the packs, in a folder of their own."""
    shutil.rmtree(to, ignore_errors=True)
    os.makedirs(to)
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for pack in PACKS:
            if pack.kind == "model" and not os.path.exists(os.path.join(data, pack.file)):
                continue
            path = os.path.join(tmp, pack.file)
            make(pack, data, path)
            out.append(packed(pack, path, to))
            size, less = (out[-1][k] / 1e6 for k in ("size", "packed"))
            print(f"  {pack.title.split(' · ')[0]:20}{size:7.1f} MB, to download {less:5.1f} MB")
    with open(os.path.join(to, "all.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


# ---------------------------------------------------------------- the texts
def texts(library: str, to: str) -> list[dict]:
    """The texts of a library that are from the collections, and not somebody's own, each a file of its own
    (texts/taking_in.py), in a folder; without those that should be read again first, as an older version left something out
    of them. What the app needs to know of each, as packed() has it."""
    shutil.rmtree(to, ignore_errors=True)
    os.makedirs(to)
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = os.path.join(tmp, "library.db")          # (it's brought up to date as it's opened)
        for name in ("lexicon.db", "morph.db"):
            if os.path.exists(there := os.path.join(os.path.dirname(library), name)):
                shutil.copy(there, tmp)
        with contextlib.closing(sqlite3.connect(library)) as its, contextlib.closing(sqlite3.connect(copy)) as db:
            its.backup(db)
        books = Library(copy)
        works = [w for w in books.works() if w["source"] in SOURCES and w["urn"] not in books.outdated()]
        books.db.close()
        for w in sorted(works, key=lambda w: (lang_of_urn(w["urn"]), w["author"], w["title"])):
            name = w["urn"].split(":")[-1]
            path = os.path.join(tmp, f"text-{name}.db")
            set_apart(copy, w["urn"], path)
            lang = lang_of_urn(w["urn"])
            by, license = WORDS_CREDIT[lang]
            pack = Pack(name, lang, f"text-{name}.db", w["title"], w["author"],
                        f"{TEXT_CREDIT.get(w['source'], TEXT_CREDIT[''])}; each word’s headword and form found with {by}",
                        f"{SHARE_ALIKE}; its headwords {license}", "https://github.com/PerseusDL", "text")
            out.append(packed(pack, path, to) | {"urn": w["urn"], "words": w["n_tokens"],
                                                 "english": bool(translations.shared().of(w["urn"]))})
    # (there are hundreds, so what many have the same is written once, and the rest without its names)
    same = list(dict.fromkeys((t["credit"], t["license"], t["link"]) for t in out))
    its = [[t["urn"], t["title"], t["about"], same.index((t["credit"], t["license"], t["link"])), t["version"], t["size"],
            t["words"], int(t["english"]), [[p["packed"], p["sum"]] for p in t["parts"]]] for t in out]
    with open(os.path.join(to, "all.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"part": PART, "same": same, "texts": []}, ensure_ascii=False)[:-2]
                + ",\n".join(json.dumps(t, ensure_ascii=False, separators=(",", ":")) for t in its) + "]}\n")
    print(f"  {len(out)} texts, to download {sum(t['packed'] for t in out) / 1e6:.1f} MB")
    return out


# ---------------------------------------------------------------- the core

def core_modules() -> dict[str, str]:
    """{"scriptorium.lang.greek": its path}, for every module that needs no window, nor one that does."""
    mods: dict[str, tuple[str, set[str]]] = {}
    for folder, _, files in os.walk(os.path.join(ROOT, "scriptorium")):
        for f in files:
            if f.endswith(".py"):
                path, uses = os.path.join(folder, f), set()
                with open(path, encoding="utf-8") as x:
                    for n in ast.walk(ast.parse(x.read())):
                        if isinstance(n, ast.Import):
                            uses |= {a.name for a in n.names}
                        elif isinstance(n, ast.ImportFrom) and n.module:
                            uses |= {n.module, *(f"{n.module}.{a.name}" for a in n.names)}
                mods[os.path.relpath(path, ROOT)[:-3].replace(os.sep, ".").removesuffix(".__init__")] = (path, uses)
    windows = {m for m, (_, uses) in mods.items() if {u.split(".")[0] for u in uses} & {"tkinter", "PIL", "winreg", "ctypes"}}
    while more := {m for m, (_, uses) in mods.items() if m not in windows and uses & windows}:
        windows |= more
    if lost := [m for m in windows if m.startswith("scriptorium.phone")]:
        sys.exit(f"These lead to a module that needs a window, and the phone has none: {', '.join(sorted(lost))}")
    return {m: path for m, (path, _) in sorted(mods.items())
            if m not in windows and m.split(".")[1:2] not in ([x] for x in NOT_THESE)}


def core(to: str) -> int:
    """All of it in one file, compiled, which saves the phone doing that at every start. How many modules it is."""
    if int.from_bytes(importlib.util.MAGIC_NUMBER[:2], "little") != MAGIC:
        sys.exit("The phone app has to be built with Python 3.14: that's what it runs on.")
    mods = core_modules()
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z, tempfile.TemporaryDirectory() as tmp:
        def put(name: str, path: str):
            with open(path, "rb") as f:                 # (always the same date, so that the same files make the same zip)
                z.writestr(zipfile.ZipInfo(name.replace(os.sep, "/"), (1980, 1, 1, 0, 0, 0)), f.read(), zipfile.ZIP_DEFLATED, 9)
        for path in mods.values():
            name = os.path.relpath(path, ROOT)
            py_compile.compile(path, os.path.join(tmp, "one.pyc"), dfile=name.replace(os.sep, "/"), doraise=True,
                               invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
            put(name + "c", os.path.join(tmp, "one.pyc"))
        for name in RESOURCES:
            at = os.path.join(ROOT, "resources", name)
            for path in [at] if os.path.isfile(at) else sorted(os.path.join(d, f) for d, _, fs in os.walk(at) for f in fs):
                put(os.path.relpath(path, ROOT), path)
    return len(mods)


# ---------------------------------------------------------------- the app

def take(app: str, out: str) -> None:
    """Have the dictionaries and texts of an app that was built before in the folder of one that's still to be built. (They're too
    large for the repository, so the website takes them from another one.) Each part has to be what its list says."""
    _emptied(out)
    for name in ("dictionaries", "texts"):
        with open(os.path.join(app, name, "all.json"), encoding="utf-8") as f:
            its = json.load(f)
        if name == "dictionaries":
            wanted = {p["name"]: p["sum"] for pack in its for p in pack["parts"]}
        else:
            wanted = {f"{urn.split(':')[-1]}-{version}-{k:02}.bin": its_sum
                      for urn, _, _, _, version, *_, parts in its["texts"] for k, (_, its_sum) in enumerate(parts, 1)}
        os.makedirs(os.path.join(out, name), exist_ok=True)
        for part, its_sum in wanted.items():
            with open(os.path.join(app, name, part), "rb") as f:
                data = f.read()
            if hashlib.sha256(data).hexdigest() != its_sum:
                sys.exit(f"{name}/{part} isn't what the list says")
            with open(os.path.join(out, name, part), "wb") as f:
                f.write(data)
        shutil.copy(os.path.join(app, name, "all.json"), os.path.join(out, name, "all.json"))
        print(f"  {name}: {len(wanted)} parts")


def python_files(folder: str = PYTHON) -> dict[str, str]:
    """{name: path} of the files that are Python in a browser. Those that aren't in the folder yet are downloaded into it.
    Each has to be just what phone/python.json says."""
    with open(os.path.join(PHONE, "python.json"), encoding="utf-8") as f:
        wanted = json.load(f)
    os.makedirs(folder, exist_ok=True)
    out = {name: os.path.join(folder, name) for name in wanted}
    for name, path in out.items():
        if not os.path.exists(path):
            print(f"  downloading {name}")
            its = net.fetch(PYODIDE + name)
            with open(path + ".new", "wb") as f:
                f.write(its)
            os.replace(path + ".new", path)
        if _sum(path) != wanted[name]:
            sys.exit(f"{path} isn't the file that phone/python.json means. Delete it, and it's downloaded again.")
    return out


def _sum(path: str) -> list:
    """What a file adds up to, and how large it is."""
    with open(path, "rb") as f:
        its = f.read()
    return ["sha256-" + base64.b64encode(hashlib.sha256(its).digest()).decode(), len(its)]


WEIGHTS = {"SemiBold": 600, "Bold": 700}
# Gentium's letters are small for their size. So much larger, its lines are as wide and as high as those of Noto Serif, the font
# that Android has, for which the sizes in style.css were chosen
SIZES = {"Gentium": 112}


def fonts() -> str:
    """What says which fonts come with the app: those in phone/fonts, each named as its file is, such as Gentium-SemiBold.woff2.
    Without any the phone's own are used."""
    out = ["/* made by maintenance/build_phone.py */"]
    for path in sorted(glob.glob(os.path.join(PHONE, "fonts", "*.woff2"))):
        name, _, kind = os.path.basename(path)[:-6].partition("-")
        family = "".join(f" {c}" if c.isupper() and n else c for n, c in enumerate(name))
        weight, style = next((n for k, n in WEIGHTS.items() if k in kind), 400), "italic" if "Italic" in kind else "normal"
        out.append(f'@font-face {{ font-family: "{family}"; src: url("fonts/{os.path.basename(path)}") format("woff2"); '
                   f'font-weight: {weight}; font-style: {style}; size-adjust: {SIZES.get(name, 100)}%; font-display: swap; }}')
    return "\n".join(out) + "\n"


def _emptied(out: str) -> None:
    """The app's folder, with nothing in it but the dictionaries and texts of the last time."""
    if os.path.isdir(out) and os.listdir(out) and not os.path.exists(os.path.join(out, MADE)):
        sys.exit(f"{out} has something else in it")
    os.makedirs(out, exist_ok=True)
    for name in os.listdir(out):
        path = os.path.join(out, name)
        if name not in ("dictionaries", "texts"):
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    with open(os.path.join(out, MADE), "w", encoding="utf-8") as f:
        f.write("Everything in here is made by maintenance/build_phone.py, which empties this folder first.\n")


def modules(first: str = "app.js") -> list[str]:
    """The page's scripts, and all that they import: those that it needs before it can show anything."""
    out = [first]
    for name in out:                                    # (it grows meanwhile)
        with open(os.path.join(PHONE, name), encoding="utf-8") as f:
            out += [x for x in re.findall(r"^import [^;]*?from '\./([\w-]+\.js)';", f.read(), re.M) if x not in out]
    return out


def build(out: str = OUT, data: str = "", python: str = PYTHON, dropbox: dict | None = None) -> str:
    """The app in a folder. What it's called: a number that changes whenever anything in it does. dropbox: for the tests, what
    to have in place of phone/dropbox.json."""
    _emptied(out)
    for name in sorted(os.listdir(PHONE)):
        path = os.path.join(PHONE, name)
        if name == "fonts":
            shutil.copytree(path, os.path.join(out, name))
        elif (name.endswith((".js", ".html", ".css", ".webmanifest")) or name == "dropbox.json") and name != "sw.js":
            with open(path, encoding="utf-8") as f, open(os.path.join(out, name), "w", encoding="utf-8", newline="\n") as g:
                g.write(f.read())
        elif name.endswith(".png"):
            shutil.copy(path, os.path.join(out, name))
    # (so that they're fetched all at once, and not each when another one asks for it)
    with open(os.path.join(out, "index.html"), encoding="utf-8") as f:
        page = f.read()
    links = "".join(f'<link rel="modulepreload" href="{name}">\n' for name in modules()[1:])
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(page.replace('<script type="module"', links + '<script type="module"'))
    if dropbox:
        with open(os.path.join(out, "dropbox.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(dropbox, f)
    with open(os.path.join(out, ".gitattributes"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# What's here must arrive as it is, to the byte: the app checks what it adds up to\n* -text\n")
    with open(os.path.join(out, "fonts.css"), "w", encoding="utf-8", newline="\n") as f:
        f.write(fonts())
    os.makedirs(os.path.join(out, "python"))
    for name, path in python_files(python).items():
        shutil.copy(path, os.path.join(out, "python", name))
    print(f"  {core(os.path.join(out, 'core.zip'))} modules, {os.path.getsize(os.path.join(out, 'core.zip')) / 1e6:.1f} MB")
    if data:
        dictionaries(data, os.path.join(out, "dictionaries"))
    elif not os.path.exists(os.path.join(out, "dictionaries", "all.json")):
        sys.exit("There are no dictionaries here from the last time: say where they are with --data")
    shipped(os.path.join(out, "dictionaries"))
    library = os.path.join(data, "library.db")
    if data and os.path.exists(library):
        texts(library, os.path.join(out, "texts"))
    elif not os.path.exists(os.path.join(out, "texts", "all.json")):
        os.makedirs(os.path.join(out, "texts"), exist_ok=True)
        with open(os.path.join(out, "texts", "all.json"), "w", encoding="utf-8") as f:
            json.dump({"part": PART, "same": [], "texts": []}, f)
    # what the phone keeps from the start, with what each must add up to
    ours = {os.path.relpath(os.path.join(d, f), out).replace(os.sep, "/"): _sum(os.path.join(d, f)) for d, _, fs in os.walk(out)
            for f in sorted(fs) if f not in (MADE, ".gitattributes") and os.path.basename(d) not in ("dictionaries", "texts")}
    keep = dict(sorted(ours.items()))
    for name in ("dictionaries", "texts"):
        keep[f"{name}/all.json"] = _sum(os.path.join(out, name, "all.json"))
    build = hashlib.sha256(json.dumps(keep).encode()).hexdigest()[:10]
    with open(os.path.join(PHONE, "sw.js"), encoding="utf-8") as f:
        text = f.read()
    for name, its in (("BUILD", build), ("KEEP", keep)):
        assert text.count(f"/*{name}*/") == 1, name
        text = text.replace(f"/*{name}*/", json.dumps(its, indent=1))
    with open(os.path.join(out, "sw.js"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"  Scriptorium {VERSION} for phones, build {build}")
    return build


def main():
    ask = argparse.ArgumentParser(prog="python -m maintenance.build_phone")
    ask.add_argument("--data", default="", help="a folder with lexicon.db, latin.db and morph.db, and library.db for the texts")
    ask.add_argument("--to", default=OUT, help="where to put it (phone/_app, otherwise)")
    ask.add_argument("--like", default="", metavar="APP", help="take the dictionaries and texts of this app, built before")
    its = ask.parse_args()
    if its.like:
        take(its.like, its.to)
    build(its.to, its.data)


if __name__ == "__main__":
    main()
