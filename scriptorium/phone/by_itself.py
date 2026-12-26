"""Texts that the phone reads by itself: your own, and those of the catalogue that nobody has read for it. It finds each word's
headword with OdyCy or LatinCy, made small enough for a phone (importing/by_network.py), or without them with the tables of forms
(by_tables.py), as a computer does. In small steps: each says how much of the text has been read."""
from __future__ import annotations

import contextlib
import os
import sqlite3
import sys
from collections.abc import Generator, Iterator

from scriptorium.importing import plain
from scriptorium.importing.by_network import InPython, LatinCy, OdyCy
from scriptorium.importing.by_tables import Lookup, lemmatizing
from scriptorium.importing.levels import grade_work
from scriptorium.importing.repositories import SOURCES
from scriptorium.importing.tei import parsing_tei
from scriptorium.importing.writer import LibraryWriter
from scriptorium.lang import grade
from scriptorium.lang.languages import LANG_NAMES, lang_of_urn
from scriptorium.lang.latin_morph import LatinInContext, LatinLemmatizer
from scriptorium.lang.lemmafix import Headwords, Resolver
from scriptorium.lang.parts import opened, there
from scriptorium.phone.catalogue import Catalogue, catalogue_file
from scriptorium.place import IN_BROWSER
from scriptorium.texts import own
from scriptorium.texts.passages import with_section

LETTERS = 900                                           # of a text, whose words are found in one step
SHOWN = 5                                               # passages of a text of your own that are shown before it's read


class InBrowser:
    """The network of a model, as the browser runs it (phone/network.js), for by_network.Model."""

    def __init__(self):
        import scriptorium_network
        from pyodide.ffi import to_js
        self.its, self.given = scriptorium_network.make(), to_js

    def load(self, name: str, rows: int, columns: int, size: int, data: bytes, scale: bytes) -> None:
        """Take one table."""
        self.its.load(name, rows, columns, size, self.given(data), self.given(scale))

    def ready(self, *its) -> None:
        """That was all."""
        self.its.ready(*its)

    def words(self, *its: bytes) -> None:
        """Take words that weren't known."""
        self.its.words(*map(self.given, its))

    def forget(self) -> None:
        """Forget them all."""
        self.its.forget()

    def read(self, ids: bytes, start: int, end: int, wants: bytes) -> bytes:
        """Read the words from one to another of some."""
        return self.its.read(self.given(ids), start, end, self.given(wants)).to_bytes()


def network():
    """What runs a model's network here."""
    return InBrowser() if IN_BROWSER and sys.modules.get("pyodide_js") else InPython()


class GreekTables:
    """What a phone reads Greek with: OdyCy, if somebody has it there; and without it, how often each spelling is which word, in the
    list of its texts. And the forms and the dictionary beside it."""

    def __init__(self):
        self.core: set[str] = set()                     # (the list that levels go by isn't on the phone)

    def reading(self, folder: str) -> Generator[None, None, None]:
        """Get them ready, in small steps."""
        path, rows = catalogue_file(folder, "grc"), []
        if os.path.exists(path):
            with contextlib.closing(sqlite3.connect(path)) as db:
                rows = db.execute("SELECT form, lemma, pos, feats, times FROM spellings").fetchall()
        yield
        self.engine = Lookup(rows)
        yield
        by_key = {key: (lemma, pos, times) for key, (lemma, pos, _, times) in self.engine.keyed.items()}
        if os.path.exists(path := os.path.join(folder, MODELS["grc"])):
            self.engine = OdyCy(path, network())
            yield
        words, lexicon = Headwords(), os.path.join(folder, "lexicon.db")
        yield from words.reading(lexicon)
        self.resolver = Resolver(lexicon, os.path.join(folder, "morph.db"), by_key, words)


class LatinTables:
    """What a phone reads Latin with: Whitaker's Words, with the dictionaries, and with LatinCy, if somebody has it there."""
    resolver = None

    def reading(self, folder: str) -> Generator[None, None, None]:
        """Get them ready, in small steps."""
        path, model = (os.path.join(folder, name) for name in ("latin.db", MODELS["la"]))
        self.core = set()
        if os.path.exists(model):
            words = LatinInContext(path)
            yield
            self.engine = LatinCy(model, words, network())
        else:
            self.engine = LatinLemmatizer(path)
        yield
        if there(path):
            with contextlib.closing(opened(path)) as db:
                self.core = grade.core_keys(db)


TABLES = {"grc": GreekTables, "la": LatinTables}
MODELS = {"grc": "odycy.db", "la": "latincy.db"}        # the files of the two models, which are downloaded like dictionaries


class ByItself:
    """Reads texts, and keeps your own."""

    def __init__(self, folder: str, catalogue: Catalogue):
        self.folder, self.catalogue, self.reading = folder, catalogue, catalogue.reading
        self._tables: tuple | None = None               # the ones used last, by language: they take a moment to get ready

    @property
    def _own(self) -> own.OwnTexts:
        return own.OwnTexts(self.reading.cards.store)

    def tables_changed(self) -> None:
        """There are other dictionaries now, or another list: get them ready again."""
        self._tables = None

    # ------------------------------------------------------------ reading
    def _read(self, urn: str, meta: dict, edition: str, source: str, passages: list, marks: dict) -> Generator:
        lang = lang_of_urn(urn)
        if not passages:
            raise ValueError(f"There’s no {LANG_NAMES[lang]} in it.")
        yield {"far": 0}
        if self._tables is None or self._tables[0] != lang:
            its = TABLES[lang]()
            yield from its.reading(self.folder)
            self._tables = lang, its
        tables = self._tables[1]
        words = self._words(tables, passages)
        if tables.core and not meta.get("grade_info"):  # (one of your own: these are short enough to have all at once)
            some, words = [], words
            for its in words:
                if its is not None:
                    some.append(its)
                yield
            meta["grade_info"], words = grade.dump(grade_work(passages, some, tables.core, lang)), some
            yield
        library = self.reading.library
        library.begin()
        writer = LibraryWriter(library.path, library.db)
        for its in writer.saving(urn, meta, edition, source, passages, words, tables.engine.name, marks, in_parts=True):
            yield its and {"far": round(its[1], 3)}
        self.reading.taken_in()
        return urn

    @staticmethod
    def _words(tables, passages: list) -> Iterator[list | None]:
        """The words of each passage, found as they're asked for: all of Livy's at once would be too much for a phone. None in
        between, while a model is reading them."""
        at = 0
        while at < len(passages):
            end, size = at, 0
            while end < len(passages) and size < LETTERS:
                size += len(passages[end][2])
                end += 1
            yield from (yield from lemmatizing(tables.engine, passages[at:end], tables.resolver))
            at = end

    def where(self, urn: str) -> dict:
        """Where a text of the catalogue is, for the page to download it, and what to call the file."""
        r = self.catalogue._row(urn)
        if r is None or r["source"] not in SOURCES:
            raise LookupError("There’s no such text in the catalogue.")
        group, work = urn.split(":")[-1].split(".")[:2]
        return {"get": f"{SOURCES[r['source']]}/{group}/{work}/{r['edition']}.xml", "to": "coming.xml", "size": r["size"] or 0,
                "title": r["title"]}

    def read_in(self, urn: str, file: str) -> Generator:
        """Read a text of the catalogue, from the file that was downloaded."""
        r, marks = self.catalogue._row(urn), {}
        with open(os.path.join(self.folder, os.path.basename(file)), "rb") as f:
            xml = f.read()
        yield {"far": 0}
        passages = yield from parsing_tei(xml, lang=lang_of_urn(urn), sections=marks)
        meta = {k: r[k] or "" for k in ("author", "title", "author_grc", "title_grc")} | {"grade_info": r["grade_info"]}
        return (yield from self._read(urn, meta, f"{urn}.{r['edition'].split('.')[-1]}", r["source"], passages, marks))

    # ------------------------------------------------------------ your own
    def look_at(self, text: str, lang: str = "", verse: bool | None = None) -> dict:
        """What will come of a text of your own: its language and whether it's verse, unless that's said, how it's divided, and
        its beginning."""
        lang = lang or plain.guess_lang(text)
        verse = plain.guess_verse(text) if verse is None else verse
        its = plain.read_plain(text, lang, verse)
        lines = [p for p in its.passages if p[1] in ("p", "l")]
        begin = [{"cite": cite, "kind": kind, "text": words[:160] + ("…" if len(words) > 160 else "")}
                 for cite, kind, words in its.passages[:SHOWN]]
        last = lines[-1][0] if lines else ""
        if lines and (marks := its.sections.get(its.passages.index(lines[-1]))):
            last = with_section(last, marks[-1][1])
        return {"lang": lang, "verse": verse, "numbered": its.numbered, "passages": len(lines), "last": last, "begin": begin}

    def own(self, urn: str) -> dict:
        """A text of your own, to change it."""
        its = self._own.get(urn)
        if its is None:
            raise LookupError("This text isn’t on the phone any more.")
        return {"urn": its.urn, "author": its.author, "title": its.title, "text": its.text, "verse": its.verse, "lang": its.lang}

    def keep_own(self, text: str, title: str, author: str, lang: str, verse: bool, urn: str = "") -> str:
        """Keep a text of your own, new or changed: its urn. It isn't among the texts until it's been read (read_own)."""
        if not plain.read_plain(text, lang, verse).passages:
            raise ValueError(f"There’s no {LANG_NAMES[lang]} in it.")
        its = self._own.save(lang, author, title.strip() or text.strip().split("\n")[0][:40], text, verse, urn or None)
        if urn and its.urn != urn and self.reading.library.work(urn):
            self.reading.remove(urn)                    # (it's in another language now, and has another name)
        return its.urn

    def read_own(self, urn: str) -> Generator:
        """Read a text of your own."""
        its = self._own.get(urn)
        if its is None:
            raise LookupError("This text isn’t on the phone any more.")
        yield {"far": 0}
        passages, marks, _ = plain.read_plain(its.text, its.lang, its.verse)
        return (yield from self._read(urn, {"author": its.author, "title": its.title}, "", own.SOURCE, passages, marks))

    def unread(self) -> list[dict]:
        """Your own texts that aren't among the texts yet: the app was closed before they were read, or your cards came from a
        computer, with these."""
        have = {w["urn"]: w["imported"] or 0 for w in self.reading.library.works()}
        changed = self._own.changed()
        return [{"urn": t.urn, "title": t.title} for t in self._own.all() if have.get(t.urn, 0) < changed[t.urn]]

    def forget_own(self, urn: str) -> None:
        """Delete a text of your own, for good."""
        self._own.remove(urn)
        self.reading.remove(urn)
