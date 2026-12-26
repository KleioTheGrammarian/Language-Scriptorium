"""The phone's reader: the texts that are on the phone, a page of one with all that's known of its words, and what you do with
it. The pages, the words and your marks are the desktop reader's own (texts/, core/word_info.py)."""
from __future__ import annotations

import json
import os
from collections.abc import Generator
from functools import cached_property

from scriptorium.core.carry import carry_over
from scriptorium.core.reading import WORTH, ReadingLog, duration, enough
from scriptorium.core.vocab import KNOWN_FROM
from scriptorium.core.word_info import about_name, card_status, choose_parse, token_info
from scriptorium.importing import translation_tei
from scriptorium.lang.languages import LANG_NAMES, lang_of_urn, match_key
from scriptorium.lang.parses import describe_morph
from scriptorium.phone.cards import Cards
from scriptorium.texts import notes, translations
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.find_in_text import Finder
from scriptorium.texts.finished import Finished, covers, percent
from scriptorium.texts.library import Library
from scriptorium.texts.numbering import Numbering
from scriptorium.texts.parsed import Parsed, can_be
from scriptorium.texts.passages import cite_range, is_verse, page_label, paginate, parts_of, with_section
from scriptorium.texts.quotes import Quotes, locate, whole_words
from scriptorium.texts.scansion import feet, text_metres
from scriptorium.texts.taking_in import taking_in

TRANSLATIONS = "translations"                           # the folder that translations are kept in, as on a computer
MOST_FOUND = 100                                        # places that a search in a text lists
AROUND = 40                                             # letters on each side of what was found
COLORS = ("1", "2", "3", "0")                           # what words can be coloured by: the setting reader_colors


class Text:
    """A text that's open: its passages, its pages, and what's worked out of it when it's first wanted."""

    def __init__(self, library: Library, urn: str):
        self.urn, self.lang = urn, lang_of_urn(urn)
        self.work = library.work(urn)
        self.passages = library.passages(urn, later=True)
        self.sections = library.sections(urn)
        self.lemmas, self.morphs = library.lemmas(), library.morphs()
        self.pages = paginate(self.passages)
        self.verse = is_verse(self.passages)
        self.labels = [page_label(self.passages, a, b, self.sections) for a, b in self.pages]
        self.index = {p[0]: i for i, p in enumerate(self.passages)}         # a passage's own number -> where it is
        self.lined: dict[str, translations.Lined] = {}  # its translations, once they're lined up
        self.finder: Finder | None = None

    @cached_property
    def numbering(self) -> Numbering:
        """Its lines' or sections' numbers."""
        return Numbering(self.passages, self.sections)

    @cached_property
    def metres(self):
        """How its lines scan."""
        return text_metres(self.passages, self.lang, self.verse, self.lemmas, self.pages[0], self.morphs)

    @cached_property
    def parts(self) -> dict[str, tuple[int, int]]:
        """The first passage and the last of each of its books, if it has any."""
        return {name: (its[0], its[-1]) for name, its in parts_of([p[1] for p in self.passages]).items()}

    def page_of(self, passage: int) -> int:
        """The page that a passage is on."""
        return next((n for n, (a, b) in enumerate(self.pages) if a <= passage < b), 0)

    @property
    def name(self) -> str:
        """Whose it is and what it's called: "Homer, Iliad"."""
        return ", ".join(x for x in (self.work.get("author"), self.work.get("title")) if x)


class Reading:
    """Everything the phone does with texts."""

    def __init__(self, folder: str, library: Library, cards: Cards, lex: Lexicon):
        self.folder, self.library, self.cards, self.lex = folder, library, cards, lex
        self._text: tuple[int, Text] | None = None      # the one that's open, and the library's stamp then
        self._parsed: Parsed | None = None

    # (these go by the cards that are there now: a copy can take their place)
    @property
    def _store(self):
        return self.cards.store

    @property
    def _vocab(self):
        self.cards.store                                # (it's made with it)
        return self.cards.vocab

    @property
    def _finished(self) -> Finished:
        return Finished(self._store)

    def _open(self, urn: str) -> Text:
        if self._text is None or self._text[0] != self.library.stamp or self._text[1].urn != urn:
            if self.library.work(urn) is None:
                raise LookupError("This text isn’t on the phone any more.")
            self._text = self.library.stamp, Text(self.library, urn)
        return self._text[1]

    def _words_of(self, text: Text) -> Parsed:
        got, morph = self._parsed, self.lex.part(text.lang).morph
        if (got is None or got.fixes is not self._vocab.fixed or got.lemmas is not text.lemmas or got.morph is not morph
                or got.lang != text.lang):
            got = self._parsed = Parsed(text.lang, text.lemmas, text.morphs, morph, self._vocab.fixed)
        return got

    def _info(self, text: Text, p: int, s: int) -> dict:
        """What's known of the word that starts at a letter of a passage."""
        self._vocab.refresh()
        token = next(t for t in text.passages[p][4] if t[0] == s)
        return token_info(self._vocab, self.lex, self._words_of(text), text.urn, text.passages, p, token)

    # ------------------------------------------------------------ the texts
    def shelf(self) -> list[dict]:
        """The texts on the phone, those read last first."""
        its, begun, last = [], self._finished.texts(), {}
        if self.library.db is not None:
            last = {urn: (page, ts) for urn, page, ts in self.library.q("SELECT urn, page, ts FROM positions")}
        for w in self.library.works():
            page, at = last.get(w["urn"], (0, 0))
            share = self._finished.share(self.library, w["urn"]) if w["urn"] in begun else 0
            its.append({"urn": w["urn"], "author": w["author"], "title": w["title"], "lang": lang_of_urn(w["urn"]),
                        "language": LANG_NAMES[lang_of_urn(w["urn"])], "words": w["n_tokens"], "page": page, "read": at or 0,
                        "done": percent(share) if share else ""})
        return sorted(its, key=lambda t: (-t["read"], t["author"], t["title"]))

    def take_in(self, file: str) -> Generator:
        """Put a text that's been downloaded into the library, in small steps: its urn."""
        path = os.path.join(self.folder, os.path.basename(file))
        if self.library.db is None:
            self.library.begin()
        urn = yield from taking_in(self.library.db, path)
        self.taken_in()
        return urn

    def taken_in(self) -> None:
        """A text has been put into the library: what was known of it doesn't hold any more, and your marks in it follow."""
        self.library.forget()
        carry_over(self._store, self.library)

    def remove(self, urn: str) -> list[dict]:
        """Take a text off the phone. What you've marked in it stays, for when it comes back."""
        self.library.delete_work(urn)
        self._text = None
        return self.shelf()

    def known(self, urn: str) -> Generator:
        """How much of a text you'd know, by your cards, in small steps."""
        cov = yield from self._vocab.covering(urn)
        return {"words": cov.pct(KNOWN_FROM, tokens=True), "cards": cov.pct(1, tokens=True)}

    def changed(self) -> None:
        """Your cards or your marks aren't what they were: another device has changed them."""
        self._text = self._parsed = None
        self._vocab.refresh()

    # ------------------------------------------------------------ a page
    def page(self, urn: str, page: int = -1, scan: bool = False, ahead: bool = False) -> dict:
        """A page of a text, or with none given, the one you were on: its rows, each word with what colours it, and your
        marks. ahead: it's only got ready, and you aren't there yet."""
        text = self._open(urn)
        self._vocab.refresh()
        n = max(0, min(len(text.pages) - 1, self.library.position(urn) if page < 0 else page))
        if not ahead:
            self.library.set_position(urn, n)
        a, b = text.pages[n]
        metres = text.metres if scan and text.verse else None
        rows = _Rows(self, text, a, b, metres).rows
        spans = self._finished.spans(urn, len(text.passages))
        larger = [(name, first, last) for name, (first, last) in text.parts.items() if last == b - 1 and first < a]
        return {"urn": urn, "page": n, "pages": len(text.pages), "label": text.labels[n], "author": text.work["author"],
                "title": text.work["title"], "lang": text.lang, "verse": text.verse, "rows": rows,
                "marks": self._marks(text, a, b), "done": covers(spans, a, b - 1), "book": larger[0][0] if larger else "",
                "metre": metres.describe((a, b)) if metres else "", "scans": bool(metres) if metres is not None else None,
                "translated": bool(translations.shared().of(urn))}

    def stay(self, urn: str, page: int) -> None:
        """You're on a page that was got ready before."""
        self.library.set_position(urn, page)

    def _marks(self, text: Text, a: int, b: int) -> list[dict]:
        """Your highlights and notes on a page, by where its passages are."""
        out = []
        for m in notes.Notes(self._store).of(text.urn):
            first, last = text.index.get(m.quote.start[0]), text.index.get(m.quote.end[0])
            if not m.lost and first is not None and last is not None and first < b and last >= a:
                out.append({"id": m.id, "color": m.color, "text": m.text, "from": [first, m.quote.start[1]],
                            "to": [last, m.quote.end[1]]})
        return out

    def colors(self, by: str = "") -> str:
        """What the words are coloured by, after changing it to `by` if there's any."""
        if by in COLORS:
            self._store.set_setting("reader_colors", by)
        return self._store.setting("reader_colors")

    # ------------------------------------------------------------ a word
    def word(self, urn: str, p: int, s: int) -> dict:
        """All there is to say of a word in a text."""
        text, vocab = self._open(urn), self._vocab
        info = self._info(text, p, s)
        lemma, unit = info["lemma"] or info["form"], info["unit"]
        ids = vocab.cards.get(unit, []) if unit else []
        asleep = unit in vocab.asleep
        said = card_status(self._store, vocab, info, ids, info["level"]) if unit else (
            "A name: left out of the word counts." if info["kind"] == "name" else
            f"No dictionary has the headword “{lemma}”, so this word is left out of the counts.")
        gloss = about_name(self.lex, text.passages, info, urn) if info["kind"] == "name" else (
            self.lex.gloss(lemma) if info["pos"] != "X" else "")
        marks = [m for m in notes.Notes(self._store).of(urn)]
        mark = notes.at(marks, text.passages[p][0], s)
        k = text.numbering.holding(p, s) if text.numbering.places else 0
        return {"p": p, "s": s, "form": info["form"], "lemma": "" if match_key(lemma) == match_key(info["form"]) else lemma,
                "head": lemma, "parse": describe_morph(info["pos"], info["feats"], text.lang) if info["pos"] else "",
                "gloss": gloss, "said": said, "level": info["level"], "kind": info["kind"], "fixed": info["fixed"] or "",
                "card": ids[0] if ids and not asleep else 0, "can": bool(unit) and (not ids or asleep),
                "cite": text.numbering.cites[k] if text.numbering.places else "",
                "mark": {"id": mark.id, "color": mark.color, "text": mark.text} if mark else None}

    def add_word(self, urn: str, p: int, s: int, deck: str = "") -> dict:
        """Make a card for a word of a text, or have the one that sleeps come up. What the card says."""
        text, vocab = self._open(urn), self._vocab
        info = self._info(text, p, s)
        front, back = vocab.offer_text(info["unit"], info["lemma"] or info["form"], info["pos"], info["form"], info["feats"])
        deck = deck or self._store.setting("reading_deck") or "My words"
        made = vocab.learn(info["unit"], deck, front, back)
        self._store.set_setting("reading_deck", deck)
        vocab.refresh()
        return {"id": made, "front": front, "back": back, "deck": deck}

    def headwords(self, urn: str, p: int, s: int) -> dict:
        """What a word could be a form of, for when it was read wrong."""
        info = self._info(self._open(urn), p, s)
        its = [{"lemma": lemma, "pos": pos, "gloss": gloss} for lemma, pos, gloss in self.lex.candidates(info["form"])]
        return {"form": info["form"], "read": info["orig_lemma"] or info["form"], "now": info["lemma"],
                "fixed": info["fixed"] or "", "can_be": its}

    def choose(self, urn: str, p: int, s: int, lemma: str = "", pos: str = "", here: bool = False) -> None:
        """Say what a word is a form of: wherever it was read so, or only `here`. With no lemma, it's as it was read again."""
        info = self._info(self._open(urn), p, s)
        store, keys = self._store, (info["form_key"], info["orig_key"])
        if info["fixed"] == "here" or here:
            store.set_lemma_fix(*keys, lemma or None, pos, urn, info["seq"], info["start"])
        if not here and info["fixed"] != "here" or not here and lemma:
            store.set_lemma_fix(*keys, lemma or None, pos)
        self._vocab.refresh()

    def forms(self, urn: str, p: int, s: int) -> dict:
        """What form a word can be in, as one of its headword: when it was read as the wrong case, say."""
        text = self._open(urn)
        info, words = self._info(text, p, s), self._words_of(text)
        was = words.before(info["form"], info["lid"], info["mid"], urn, info["seq"], info["start"])[2:4]
        its = can_be(words.morph, info["form"], info["key"], info["pos"], text.lang)
        now = describe_morph(info["pos"], info["feats"], text.lang)
        return {"read": describe_morph(*was, text.lang), "now": now, "fixed": info["parse_fixed"] or "",
                "can_be": [{"pos": pos, "feats": feats, "said": describe_morph(pos, feats, text.lang)} for pos, feats in its]}

    def choose_form(self, urn: str, p: int, s: int, pos: str = "", feats: str = "", everywhere: bool = False) -> None:
        """Say what form it's in: only here, or wherever it was read the same way. With none, it's as it was read again."""
        text = self._open(urn)
        parse, info = (pos, feats) if pos else None, self._info(text, p, s)
        choose_parse(self._store, self._words_of(text), urn, info, parse, not everywhere)
        self._vocab.refresh()

    # ------------------------------------------------------------ marks and quotes
    def _part(self, text: Text, start: list[int], end: list[int]):
        """What's been selected, by whole words, or None if there's no word in it."""
        ends = whole_words(text.passages, tuple(start), tuple(end))
        return ends and notes.part_of(text.passages, text.sections, *ends, text.lemmas)

    def mark(self, urn: str, start: list[int], end: list[int], color: str = notes.FIRST, note: str = "") -> int:
        """Highlight some words, with a note or without: the mark's number, or 0 if there's no word among them."""
        text = self._open(urn)
        part = self._part(text, start, end)
        return notes.Notes(self._store).add(text.work, text.passages, part, color, note).id if part else 0

    def change_mark(self, mark: int, color: str | None = None, note: str | None = None) -> None:
        """Give a mark another colour, or another note."""
        notes.Notes(self._store).change(mark, color, note)

    def unmark(self, mark: int) -> None:
        """Take a mark away, with its note."""
        notes.Notes(self._store).remove(mark)

    def quote(self, urn: str, start: list[int], end: list[int]) -> str:
        """Save some words as a quote: where they're from, or nothing if there's no word among them."""
        text = self._open(urn)
        part = self._part(text, start, end)
        if not part:
            return ""
        its = Quotes(self._store).add(text.work, part)
        return f"{its.source} {its.cite}"

    def saved(self) -> list[dict]:
        """Your quotes and your marks, the latest first."""
        here = {w["urn"] for w in self.library.works()}
        its = [("quote", q, q.id, "", "") for q in Quotes(self._store).all()]
        its += [("mark", m.quote, m.id, m.color, m.text) for m in notes.Notes(self._store).all()]
        return [{"kind": kind, "id": number, "text": q.text, "cited": q.cited(), "source": f"{q.source} {q.cite}", "lang": q.lang,
                 "color": color, "note": note, "here": q.urn in here}
                for kind, q, number, color, note in sorted(its, key=lambda x: -x[1].created)]

    def forget_saved(self, kind: str, number: int) -> list[dict]:
        """Delete a quote or a mark."""
        if kind == "quote":
            Quotes(self._store).remove(f"quote:{number}")
        else:
            self.unmark(number)
        return self.saved()

    def place_of(self, kind: str, number: int) -> dict | None:
        """Where a quote or a mark is, to open its text there."""
        note = notes.Notes(self._store).get(number) if kind == "mark" else None
        q = note.quote if note else Quotes(self._store).get(f"quote:{number}")
        if q is None or self.library.work(q.urn) is None:
            return None
        text = self._open(q.urn)
        at = locate(q, text.passages)
        return {"urn": q.urn, "page": text.page_of(at[0][0]), "p": at[0][0], "s": at[0][1]} if at else {"urn": q.urn, "page": -1}

    # ------------------------------------------------------------ getting about
    def contents(self, urn: str) -> dict:
        """What a text's pages are, which are finished, and where its books begin."""
        text = self._open(urn)
        spans = self._finished.spans(urn, len(text.passages))
        return {"labels": text.labels, "done": [covers(spans, a, max(a, b - 1)) for a, b in text.pages],
                "parts": [{"name": name, "page": text.page_of(first)} for name, (first, _) in text.parts.items()]}

    def go(self, urn: str, to: str, page: int = 0) -> dict | None:
        """The place that somebody means by "2.103", or by 103 when they're in book 2. None if the text has nothing like it."""
        text = self._open(urn)
        found = text.numbering.places and text.numbering.find(to, text.numbering.on_page(*text.pages[page]))
        if not found:
            return None
        its = text.numbering.places[found[0]]
        return {"page": text.page_of(its.passage), "p": its.passage, "s": its.at, "cite": its.cite, "exact": found[1]}

    def find_in(self, urn: str, text: str) -> Generator:
        """Where some letters are in a text, whatever their accents, in small steps."""
        its = self._open(urn)
        if its.finder is None:
            finder = Finder(its.passages, its.lang, lambda i, tok: ("", ""))
            yield from finder.folding()
            its.finder = finder
        hits, out = its.finder.phrase(text, by_sound=True), []
        for p, s, e in hits[:MOST_FOUND]:
            line = its.passages[p][3]
            k = its.numbering.holding(p, s) if its.numbering.places else 0
            out.append({"page": its.page_of(p), "p": p, "s": s, "cite": its.numbering.cites[k] if its.numbering.places else "",
                        "before": ("…" if s > AROUND else "") + line[max(0, s - AROUND):s], "it": line[s:e],
                        "after": line[e:e + AROUND] + ("…" if len(line) > e + AROUND else "")})
        return {"total": len(hits), "places": out}

    # ------------------------------------------------------------ time, and what's finished
    def leave(self, urn: str, page: int, seconds: float, before: float = 0, going_on: bool = False) -> dict | None:
        """You've been on a page for so long, and leave it, or the phone goes dark; before: how long until the last time it
        did. Going on to the next page, after long enough to have read this one, it's finished: what to say then."""
        text, log = self._open(urn), ReadingLog(self._store)
        a, b = text.pages[page]
        words = sum(len(p[4]) for p in text.passages[a:b])
        read = going_on and enough(words, before + seconds)
        if not log.on or not (read or before + seconds >= WORTH):
            return None
        log.add(urn, text.name, text.labels[page], seconds, words if read else 0)
        if not read:
            return None
        self._finished.mark(text.work, text.passages, a, b - 1)
        return {"label": text.labels[page], "words": words, "time": duration(before + seconds)}

    def finish(self, urn: str, page: int, done: bool = True, book: bool = False) -> None:
        """Mark a page as finished, or the whole book that ends with it; or take a page's mark back."""
        text = self._open(urn)
        a, b = text.pages[page]
        if book:
            a = next(first for first, last in text.parts.values() if last == b - 1)
        (self._finished.mark if done else self._finished.unmark)(text.work, text.passages, a, b - 1)

    # ------------------------------------------------------------ translations
    def _entries(self, urn: str) -> tuple[list, translations.Listed]:
        its = translations.shared().of(urn)
        try:
            last = json.loads(self._store.setting("translation_picked") or "{}").get(urn)
        except (ValueError, AttributeError):
            last = None
        return its, next((e for e in its if e.file == last), its[0])

    def spot(self, urn: str, seq: int, letter: int) -> dict | None:
        """A place in a text, to open it there: a letter of the passage with this number."""
        text = self._open(urn)
        p = next((k for k, passage in enumerate(text.passages) if passage[0] == seq), None)
        return None if p is None else {"urn": urn, "page": text.page_of(p), "p": p, "s": letter}

    def translation(self, urn: str, page: int, p: int = -1, s: int = 0) -> Generator:
        """The translation of a page, or of the passage that a word is in. If its file isn't here yet: where to get it, and
        where it goes."""
        text = self._open(urn)
        entries, entry = self._entries(urn)
        names = [{"file": e.file, "name": e.name()} for e in entries]
        folder = os.path.join(self.folder, TRANSLATIONS)
        if not translation_tei.kept(entry, folder):
            return {"get": translation_tei.address(entry), "to": f"{TRANSLATIONS}/{entry.file}.xml", "name": entry.name()}
        yield
        if entry.file not in text.lined:
            its = translation_tei.get(entry, folder)
            yield
            text.lined[entry.file] = translations.Lined(text.numbering, its, entry.levels, entry.numbers)
            yield
        lined, numbers = text.lined[entry.file], text.numbering
        if p >= 0:
            first = last = numbers.holding(p, s)
        else:
            a, b = text.pages[page]
            first, last = numbers.on_page(a, b), numbers.holding(b - 1, len(text.passages[b - 1][3]))
        got = lined.passage(first, last) if lined.places else None
        about = {"names": names, "file": entry.file, "name": entry.name(),
                 "wanted": cite_range(numbers.cites[first], numbers.cites[last])}
        if got is None:
            return {**about, "blocks": []}
        blocks, m = got
        return {**about, "blocks": self._numbered(lined, m) if p < 0 else [[kind, [words]] for kind, words in blocks],
                "covers": cite_range(numbers.cites[m.first], numbers.cites[m.last])}

    @staticmethod
    def _numbered(lined: translations.Lined, m: translations.Match) -> list[list]:
        """A passage of a translation: [[kind, [text, or [the original's number that starts there]]]]."""
        starts: dict[int, list] = {}
        for k, (block, at) in zip(lined.places, lined.starts):
            starts.setdefault(block, []).append((at, lined.numbering.cites[k]))
        (b, at), (b2, at2) = m.start, m.end
        out = []
        for i in range(b, b2 + 1):
            kind, words = lined.translation.blocks[i]
            done, end, its = at if i == b else 0, at2 if i == b2 else len(words), []
            for where, cite in sorted(starts.get(i, ())):
                if done <= where < end:
                    its += [words[done:where], [cite]]
                    done = where
            its.append(words[done:end])
            if kind != "h" and any(isinstance(x, str) and x.strip() for x in its):
                out.append([kind, [x for x in its if x]])
        return out

    def pick_translation(self, urn: str, file: str) -> None:
        """Choose which of a text's translations to see."""
        try:
            mine = json.loads(self._store.setting("translation_picked") or "{}")
        except ValueError:
            mine = {}
        self._store.set_setting("translation_picked", json.dumps({**mine, urn: file}))


class _Rows:
    """The rows of a page. Each is a dict: `k` its kind (l: a line, p: a paragraph, h: a heading, sp: who speaks), `p` its
    passage, `n` its number if it shows one, and `t` its text in pieces: plain text, [a word, how it's coloured], or {"c": a
    section's number}. A line that scans has `feet`, [[start, end, name]], and `marks`, [[start, end, sign]], and maybe a
    `caesura`."""

    def __init__(self, reading: Reading, text: Text, a: int, b: int, metres):
        self.reading, self.text, self.metres = reading, text, metres
        self.parsed, self.rows = reading._words_of(text), []
        its = text.passages[a:b]
        # every fifth line has its number, but every verse does that has lines of its own (the Psalms)
        shared = sum(p[2] == q[2] == "l" and p[1] == q[1] != "" for p, q in zip(its, its[1:]))
        self.every = not text.verse or 5 * shared > len(its)
        self.last_cite, self.last_parts = None, None
        for i in range(a, b):
            _, cite, kind, words, _ = text.passages[i]
            if kind in ("h", "sp"):
                self.rows.append({"k": kind, "t": [words]})
            else:
                self.rows.append(self._line(i, cite, words) if kind == "l" else self._paragraph(i, cite))

    def _line(self, i: int, cite: str, words: str) -> dict:
        n, first = cite.rsplit(".", 1)[-1], self.last_cite is None
        row = {"k": "l", "p": i, "n": "", "t": self._pieces(i, [])}
        if cite != self.last_cite and (first or self.every or n.isdigit() and int(n) % 5 == 0):
            row["n"] = n
        self.last_cite = cite
        if self.metres and (sc := self.metres.scan(i, words)):
            its = feet(words, sc)
            row["feet"] = [[f.start, f.end, f.name] for f in its]
            row["marks"] = [[*mark] for f in its for mark in f.syllables]
            if sc.caesura is not None:
                row["caesura"] = sc.caesura
            if heading := self.metres.heading(i):
                row["metre"] = heading
        return row

    def _paragraph(self, i: int, cite: str) -> dict:
        marks, parts = self.text.sections.get(self.text.passages[i][0], []), cite.split(".") if cite else None
        n = ""
        if parts and parts != self.last_parts:
            n = cite if self.last_parts is None or parts[:-1] != self.last_parts[:-1] else parts[-1]
        self.last_parts = with_section(cite, marks[-1][1]).split(".") if marks else parts or self.last_parts
        return {"k": "p", "p": i, "n": n, "t": self._pieces(i, list(marks))}

    def _pieces(self, i: int, marks: list) -> list:
        """A passage's text, its words apart from what's between them."""
        reading, text, words, out, at = self.reading, self.text, self.text.passages[i][3], [], 0

        def upto(end: int):
            nonlocal at
            while marks and marks[0][0] <= end:
                where, n = marks.pop(0)
                if where > at:
                    out.append(words[at:where])
                    at = where
                out.append({"c": n})
            if end > at:
                out.append(words[at:end])
                at = end
        for token in text.passages[i][4]:
            if token[0] < at:
                continue
            upto(token[0])
            info = token_info(reading._vocab, reading.lex, self.parsed, text.urn, text.passages, i, token)
            out.append([info["form"], " ".join(x for x in (info["tag"], info["case"], info["wclass"]) if x)])
            at = token[1]
        upto(len(words))
        return out

