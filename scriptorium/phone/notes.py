"""Your notes on the phone: the same Markdown files as on a computer (notebook/), in a folder of the phone's own that's kept in
step with the computer's (together.py). What a page shows of a note is worked out here, as plain lists that phone/notes.js draws:
its blocks, each with its stretches of text, which of them are Greek or Latin, and where their links lead.

A note is saved as you write it. If it came from another device meanwhile, what's there is kept beside yours, as on a computer."""
from __future__ import annotations

import os
import re
import sqlite3
import time
from collections.abc import Generator

from scriptorium.lang.languages import LANG_NAMES, lang_of
from scriptorium.notebook.editing import begun, heading, next_line, wrapped
from scriptorium.notebook.files import (GRAPH, NOTE, Entry, NameProblem, Notebook, Page, clean_name, ending, is_graph,
                                        join, parent, title)
from scriptorium.notebook.graph import Graph
from scriptorium.notebook.index import Found, Index, words_of
from scriptorium.notebook.layout import lines_of
from scriptorium.notebook.markdown import CODE, ITALIC, Block, Link, Run, parse, tick
from scriptorium.notebook.references import References
from scriptorium.notebook.words import by_script, headwords, is_latin
from scriptorium.phone.cards import on_day
from scriptorium.phone.catalogue import Catalogue
from scriptorium.phone.notes_zip import unzipping, zipping

KEPT = "notes.db"                                       # what the notes say, for searching (notebook/index.py)
CAME, MADE = "came-notes.zip", "made-notes.zip"         # a zip of notes that somebody has opened, and one that's been made
LATELY = 6                                              # notes at the top of the list that were changed last
BEGINNING = 160                                         # letters of a note that a list shows
MOST_WORDS = 6                                          # headwords that a word in a note may have
WRAPS = {"bold": "**", "italic": "*", "marked": "=="}


class Notes:
    """Everything the phone does with notes. `touched` says that something was changed here since it was last put together with
    what other devices have."""

    def __init__(self, folder: str, catalogue: Catalogue):
        self.folder, self.catalogue, self.reading = folder, catalogue, catalogue.reading
        self.book = Notebook(os.path.join(folder, "notes"))
        self.touched = False
        self._index: Index | None = None
        self._stale = True                              # whether the files may be others than the index knows
        self._open: dict[str, Page] = {}                # the notes being written in, as they were last read or saved
        self._refs: tuple[object, References | None] = (None, None)
        self._latin: dict[str, bool] = {}
        self._others: dict[str, str] | None = None      # the files that are no notes: the pictures

    # ------------------------------------------------------------ keeping up
    @property
    def index(self) -> Index:
        """What's in the notes. Its file is opened when it's first wanted."""
        if self._index is None:
            self._index = Index(os.path.join(self.folder, KEPT), self.book)
        return self._index

    def close(self) -> None:
        """Let go of the file."""
        if self._index is not None:
            self._index.close()
            self._index = None

    def came(self) -> None:
        """Notes came from another device, or went."""
        self._stale, self._others = True, None

    def dictionaries_changed(self) -> None:
        """What's Latin may be told differently, and what the lists of texts have."""
        self._latin.clear()
        self._refs = None, None

    def looking(self) -> Generator[None, None, None]:
        """See what's in the folder, if it may be something else than is known, in small steps."""
        if self._stale:
            yield from self.index.refreshing()
            self._stale = False

    def saved(self, path: str, page: Page) -> None:
        """A note or a graph was saved here."""
        self.index.put(path, page)
        self.touched = True

    # ------------------------------------------------------------ the list
    def notes_in(self, folder: str = "") -> Generator[None, None, dict]:
        """What's in a folder: its folders, then its notes and graphs, by name; at the top also what was changed last."""
        yield from self.looking()
        its, inside = self.book.walk(), []
        if folder and not any(e.folder and e.path == folder for e in its):      # (it has gone, or has another name)
            folder = ""
        for e in its:
            if parent(e.path) == folder:
                inside.append(self._folder(e, its) if e.folder else self._row(e))
                yield
        files = sorted((e for e in its if not e.folder), key=lambda e: -e.stamp[0])
        graphs = sum(e.graph for e in files)
        return {"folder": folder, "inside": inside, "notes": len(files) - graphs, "graphs": graphs,
                "lately": [self._row(e) for e in files[:LATELY]] if not folder and len(files) > LATELY else [],
                "trash": len(self.book.trashed()) if not folder else 0}

    @staticmethod
    def _folder(e: Entry, its: list[Entry]) -> dict:
        n = sum(not x.folder and x.path.startswith(e.path + "/") for x in its)
        return {"path": e.path, "name": e.path.rpartition("/")[2], "folder": True, "n": n}

    def _row(self, e: Entry) -> dict:
        """A note or a graph as a list shows it: its name, where it is, when it was changed and how it begins."""
        return {**self._named(e.path), "said": on_day(e.stamp[0] / 1e9), "begins": self._beginning(e.path)}

    @staticmethod
    def _named(path: str) -> dict:
        return {"path": path, "name": title(path), "where": parent(path).replace("/", " › "), "graph": is_graph(path)}

    def _beginning(self, path: str) -> str:
        name, out = title(path).casefold(), ""
        for line in self.index.text(path)[:4 * BEGINNING].split("\n"):
            its = words_of(line) if line.strip().strip("-*_") else ""
            if its and (out or its.casefold() != name):         # (a heading that only says the name again says nothing)
                out = f"{out} {its}".strip()
            if len(out) >= BEGINNING:
                return out[:BEGINNING].rsplit(" ", 1)[0] + " …"
        return out

    def find_notes(self, text: str) -> Generator[None, None, list[dict]]:
        """The notes and graphs with all of these words, or this #tag, in them."""
        yield from self.looking()
        return [self._found(f) for f in self.index.search(text)]

    def _found(self, f: Found) -> dict:
        return {**self._named(f.path), "line": f.line, "marks": f.marks, "number": f.number}

    def note_tags(self) -> list[list]:
        """Every #tag, and how many notes have it."""
        return [list(x) for x in self.index.tags()]

    def note_folders(self) -> list[str]:
        """Every folder there is, for putting something in one."""
        return [e.path for e in self.book.walk() if e.folder]

    # ------------------------------------------------------------ one of them
    def note(self, path: str) -> Generator[None, None, dict]:
        """A note to read: its blocks, and what links to it."""
        yield from self.looking()
        page = self._read(path)
        blocks = yield from self.blocks(page.text, path)
        return {**self._named(path), "blocks": blocks, "sound": page.sound, "empty": not page.text.strip(),
                "back": [self._found(f) for f in self.index.backlinks(path)]}

    def _read(self, path: str) -> Page:
        try:
            return self.book.read(path)
        except (OSError, NameProblem) as e:
            raise LookupError("This note isn’t here any more.") from e

    def note_text(self, path: str) -> dict:
        """A note to write in: its Markdown."""
        page = self._open[path] = self._read(path)
        return {"name": title(path), "text": page.text, "sound": page.sound}

    def note_save(self, path: str, text: str) -> dict:
        """Save what's been written. `other`: what's called the version that somebody else wrote meanwhile, if there was one."""
        had = self._open.get(path)
        if had is not None and had.text == text and self.book.stamp(path) == had.stamp:
            return {"other": ""}
        its = self.book.save(path, text, had)
        self._open[path] = its.page
        self.saved(path, its.page)
        if its.other:
            self.index.put(its.other, self.book.read(its.other))
        return {"other": title(its.other) if its.other else ""}

    def note_tick(self, path: str, line: int) -> Generator[None, None, dict]:
        """Tick the box on this line, or take its tick off: the note as it is then."""
        page = self._read(path)
        self.saved(path, self.book.save(path, tick(page.text, line), page).page)
        return (yield from self.note(path))

    def note_shown(self, text: str, at: str = "") -> Generator[None, None, list[dict]]:
        """How a text that isn't saved yet would look."""
        return (yield from self.blocks(text, at))

    # ------------------------------------------------------------ making, naming, moving
    def note_make(self, folder: str = "", name: str = "", text: str = "", graph: bool = False) -> str:
        """Make a note or a graph: its path."""
        end, name = (GRAPH, name or "Untitled graph") if graph else (NOTE, name or "Untitled")
        path = self.book.new_note(folder, name, text or (Graph().dump() if graph else ""), end)
        self.saved(path, self.book.read(path))
        return path

    def note_missing(self, target: str, at: str) -> str:
        """Make the note that a link in the note `at` leads to: its path."""
        *folders, name = [p for p in re.split(r"[/\\]", target) if p not in ("", ".")]
        folder = parent(at) if not folders else ""
        for part in folders:
            folder = join(folder, clean_name(part))
        return self.note_make(folder, name.removesuffix(NOTE), graph=False)

    def folder_make(self, folder: str, name: str) -> str:
        """Make a folder: its path."""
        self.touched = True
        return self.book.new_folder(folder, name)

    def note_rename(self, path: str, name: str) -> Generator[None, None, dict]:
        """Give something another name, and have the links to it follow: where it is then, and how many were changed for it."""
        end = "" if self.book.is_folder(path) else ending(path)
        return (yield from self._go(path, name.strip() + end, lambda: self.book.rename(path, name)))

    def note_move(self, path: str, folder: str) -> Generator[None, None, dict]:
        """Put something in another folder."""
        name = self.book.free(folder, path.rpartition("/")[2])
        return (yield from self._go(path, name, lambda: self.book.move(path, folder)))

    def _go(self, path: str, name: str, do) -> Generator[None, None, dict]:
        yield from self.looking()
        new, changed, failed = self.index.move(path, name, do)
        self._open.clear()
        self.touched, self._others = True, None
        return {"path": new, "changed": len(changed), "failed": failed}

    def note_delete(self, path: str) -> str:
        """Put something in the trash: its number there, for note_restore."""
        its_id = self.book.delete(path)
        self.index.gone(path)
        self._open.pop(path, None)
        self.touched, self._others = True, None
        return its_id

    def note_trash(self) -> list[dict]:
        """What's in the trash, the latest first."""
        return [{"id": b.id, "name": b.path.rpartition("/")[2] if b.folder else title(b.path), "folder": b.folder,
                 "graph": is_graph(b.path), "said": on_day(b.when)} for b in self.book.trashed()]

    def note_restore(self, id: str) -> str:
        """Put something back from the trash: where it is then."""
        try:
            path = self.book.restore(id)
        except StopIteration as e:
            raise LookupError("It isn’t in the trash any more.") from e
        self.came()
        self.touched = True
        return path

    def empty_notes_trash(self) -> None:
        """Delete what's in the trash for good."""
        self.book.empty_trash()

    # ------------------------------------------------------------ a copy to keep elsewhere
    def notes_copy(self) -> Generator[None, None, dict]:
        """Make a zip of all the notes: what it's called, where it is, and how many files are in it."""
        n = yield from zipping(self.book, os.path.join(self.folder, MADE))
        return {"name": f"Scriptorium notes {time.strftime('%Y-%m-%d')}.zip", "path": MADE, "files": n}

    def notes_bring(self) -> Generator[None, None, dict]:
        """Bring in the notes of a zip that somebody has opened: how many are "new", and how many are the "same" as here."""
        path = os.path.join(self.folder, CAME)
        try:
            its = yield from unzipping(self.book, path)
        finally:
            os.remove(path)
        self.came()
        self.touched = True
        return its

    # ------------------------------------------------------------ while you write
    def note_line(self, line: str) -> str | None:
        """What the line after this one begins with: the next item of its list. None if this one is an empty item: then the list
        is over, and what's on the line goes."""
        return next_line(line)

    def note_format(self, text: str, a: int, b: int, how: str) -> dict:
        """These lines, with what's marked in them, from `a` to `b`, made "bold", "italic" or "marked", or the lines a "heading",
        a "list", "numbers", "tasks" or a "quote", or what they were if they're that already: the text, and where the marked
        part is."""
        if how in WRAPS:
            x, y, its, a, b = wrapped(text, a, b, WRAPS[how])
            return {"text": text[:x] + its + text[y:], "a": a, "b": b}
        lines = text.split("\n")
        now = "\n".join([heading(line) for line in lines] if how == "heading" else begun(lines, how))
        end = max(0, len(now) - (len(text) - b))
        return {"text": now, "a": end if a == b else 0, "b": end}

    def note_links(self, typed: str, at: str = "", graphs: bool = False) -> list[dict]:
        """The notes, or graphs, to offer for a link, by what's been typed of the name: with what to write."""
        return [{**self._named(p), "write": self.index.link_to(p, at)} for p in self.index.named(typed, 12, at, graphs)]

    # ------------------------------------------------------------ what's drawn
    def picture(self, target: str, at: str) -> str | None:
        """Where a picture that a note calls `target` is, among the phone's files."""
        if self._others is None:
            self._others = self.book.other_files()
        its = self.book.beside(target, at, self._others)
        return f"notes/{its}" if its is not None else None

    def _references(self) -> References:
        """What finds "Il. 1.1" in a text: it knows the texts that are here, and those of the lists."""
        library, (stamp, refs) = self.reading.library, self._refs
        if refs is None or stamp != library.stamp:
            works = {w["urn"]: w for w in (*library.works(), *(w for lang in LANG_NAMES for w in self.catalogue.listed(lang)))}
            refs = References([(urn, w["author"], w["title"]) for urn, w in works.items()])
            self._refs = library.stamp, refs
        return refs

    def _knows(self, word: str) -> bool:
        """Whether a word can be a Latin form."""
        got = self._latin.get(word)
        if got is None:
            try:
                got = bool(self.reading.lex.of(word).morph.headwords(word))
            except (OSError, RuntimeError, sqlite3.Error):              # (the forms aren't on the phone)
                got = False
            self._latin[word] = got
        return got

    def blocks(self, text: str, at: str) -> Generator[None, None, list[dict]]:
        """A note's blocks as plain things. `at` is where its links go from."""
        find, out = self._references().find, []
        for n, b in enumerate(parse(text, find)):
            if not n % 10:
                yield
            out.append(self.block(b, at))
        return out

    def block(self, b: Block, at: str) -> dict:
        """One of them, with only what's not as usual: {"k": its kind, "n": its line, "in": its text, …}."""
        out = {"k": b.kind, "n": b.line, "in": self._text(b.runs, at, b.kind in ("code", "front"))}
        for name, its in (("level", b.level), ("quote", b.quote), ("deep", b.depth), ("mark", b.mark), ("label", b.label),
                          ("gap", b.gap)):
            if its:
                out[name] = its
        if b.rows:
            out |= {"rows": [[self._text(cell, at) for cell in row] for row in b.rows], "sides": b.sides}
        return out

    def _text(self, runs: list[Run], at: str, plain: bool = False) -> list:
        """The text of a block: [a stretch of it, …], each {"t": the words, "s": its style, "lang": if it's Greek or Latin}, or
        for a link {"to": where it leads, "in": its stretches}."""
        out: list[dict] = []
        for n, line in enumerate(lines_of(runs)):
            if n:
                out.append({"t": "\n"})
            latin = not plain and is_latin("".join(r.text for r in line if not r.link), self._knows)
            for r in line:
                its = self._stretches(r, latin, plain)
                out += its if r.link is None else [{"to": self._link(r.link, at), "in": its}]
        return out

    def _stretches(self, r: Run, latin: bool, plain: bool) -> list[dict]:
        style = {"s": r.style} if r.style else {}
        if plain or CODE in r.style:
            return [{"t": r.text, **style}]
        if not latin and ITALIC in r.style and r.link is None:
            latin = is_latin(r.text, self._knows, True)
        return [{"t": part, **style, **({"lang": "grc"} if greek else {"lang": "la"} if latin else {})}
                for part, greek in by_script(r.text)]

    def _link(self, link: Link, at: str) -> dict:
        """Where a link leads: "path" is that of a note, a graph or a picture; `no` that there's nothing there."""
        out = {"k": link.kind, "t": link.target, **({"part": link.part} if link.part else {})}
        if link.kind == "note":
            path = self.index.resolve(link.target, at) if link.target else at
            out |= {"path": path, "graph": is_graph(path)} if path else {"no": True}
        elif link.kind == "image" and "://" not in link.target:
            path = self.picture(link.target, at)
            out |= {"path": path} if path else {"no": True}
        elif link.kind == "text":
            here = self.reading.library.work(link.target) is not None
            out |= {"here": True} if here else {} if self.catalogue.has(link.target) else {"no": True}
        elif link.kind == "section":                    # (the grammars aren't on the phone)
            out["no"] = True
        return out

    # ------------------------------------------------------------ a word of it
    def word_in_note(self, form: str) -> dict:
        """A Greek or Latin word that was tapped: the words it may be a form of, the likeliest first, with their meanings."""
        cards = self.reading.cards
        cards.store                                     # (the words that are on cards come first; it's made with it)
        cards.vocab.refresh()
        heads = headwords(self.reading.lex, form, cards.vocab.heads())[:MOST_WORDS]
        return {"form": form, "lang": lang_of(form), "heads": [{"head": h, "gloss": self.reading.lex.gloss(h)} for h in heads]}
