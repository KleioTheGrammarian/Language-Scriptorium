"""The phone's Library: every text there is, what to read next by the words you know, the reading sets, and the words to learn
for a text. The list of a language's texts is a file of its own, catalogue-grc.db or catalogue-la.db, which the phone
downloads: the catalogue as a computer has it, with how often each text has each word (texts/profiles.py)."""
from __future__ import annotations

import contextlib
import os
import sqlite3
from collections import Counter
from collections.abc import Generator

from scriptorium.importing.repositories import SOURCES
from scriptorium.lang import grade
from scriptorium.lang.languages import bare, lang_of_urn
from scriptorium.phone.reading import Reading
from scriptorium.texts import own, recommend, translations
from scriptorium.texts.finished import percent
from scriptorium.texts.profiles import SAMPLE, Profiles
from scriptorium.texts.reading_sets import MySets, ReadingSet, sets_in
from scriptorium.texts.sentences import snapshot

FOUND = 100                                             # texts in a list
WORDS = 100                                             # words to learn that are listed
MARKS = (80, 90, 95, 98)                                # how much of a text to aim for, in %
COLUMNS = ("urn", "author", "title", "source", "edition", "size", "author_grc", "title_grc", "grade_info", "words")


def catalogue_file(folder: str, lang: str) -> str:
    """Where a language's list is, or will be."""
    return os.path.join(folder, f"catalogue-{lang}.db")


def roughly(n: float) -> int:
    """A number that's an estimate, without more to it than there is."""
    step = 1 if n < 10 else 5 if n < 100 else 10 if n < 1000 else 100
    return round(n / step) * step


class Catalogue:
    """Everything the phone knows of texts that it hasn't got, and what there is to say of those that it has."""

    def __init__(self, folder: str, reading: Reading):
        self.folder, self.reading = folder, reading
        self._rows: dict[str, list[dict]] = {}          # a language's texts, once they've been asked for
        self._levels: dict[str, tuple] = {}             # how well each word of its list is known, and by which cards
        self._mine: recommend.Mine | None = None

    @property
    def _store(self):
        return self.reading.cards.store

    @property
    def _vocab(self):
        self._store                                     # (it's made with it)
        self.reading.cards.vocab.refresh()
        return self.reading.cards.vocab

    def _profiles(self, lang: str) -> Profiles:
        return Profiles(lang, self.folder)

    def catalogue_came(self, lang: str) -> None:
        """The list of a language's texts has come, or a newer one, or it's gone."""
        self._rows.pop(lang, None)
        self._levels.pop(lang, None)

    # ------------------------------------------------------------ the texts
    def _all(self, lang: str) -> list[dict]:
        if lang not in self._rows:
            path = catalogue_file(self.folder, lang)
            if not os.path.exists(path):
                return []
            with contextlib.closing(sqlite3.connect(path)) as db:
                rows = [dict(zip(COLUMNS, r)) for r in db.execute(
                    f"SELECT {', '.join(f'c.{x}' for x in COLUMNS[:-1])}, t.words FROM catalog c "
                    "LEFT JOIN texts t ON t.urn = c.urn ORDER BY c.author COLLATE NOCASE, c.title COLLATE NOCASE")]
            for r in rows:
                r["letters"] = bare(" ".join(str(r[k] or "") for k in ("author", "title", "author_grc", "title_grc"))).lower()
            self._rows[lang] = [r for r in rows if r["source"] in SOURCES]
        return self._rows[lang]

    def listed(self, lang: str) -> list[dict]:
        """Every text of a language's list, each a dict with its urn, author and title among the rest."""
        return self._all(lang)

    def has(self, urn: str) -> bool:
        """Whether a text is in the lists: then the phone can get it."""
        return self._row(urn) is not None

    def _row(self, urn: str) -> dict | None:
        return next((r for r in self._all(lang_of_urn(urn)) if r["urn"] == urn), None)

    def _said(self, r: dict) -> dict:
        """A text of the catalogue as a list shows it."""
        level = grade.level(grade.load(r["grade_info"]))
        return {"urn": r["urn"], "author": r["author"], "title": r["title"], "words": r["words"] or 0,
                "level": grade.short(level), "english": bool(translations.shared().of(r["urn"])),
                "here": self.reading.library.work(r["urn"]) is not None}

    def authors(self, lang: str) -> list[dict]:
        """Whose texts there are, and how many."""
        its = Counter(r["author"] for r in self._all(lang))
        return [{"name": name, "texts": n} for name, n in sorted(its.items(), key=lambda x: bare(x[0]).lower())]

    def browse(self, lang: str, text: str = "", author: str = "", band: int = 0, most: int = FOUND) -> dict:
        """The texts of an author, or with these letters in the author's name or the title, or in a band of levels (1: the
        easiest)."""
        its = self._all(lang)
        if author:
            its = [r for r in its if r["author"] == author]
        for word in bare(text).lower().split():
            its = [r for r in its if word in r["letters"]]
        if band:
            low, high = grade.BANDS[band - 1][2:]
            levels = {r["urn"]: grade.level(grade.load(r["grade_info"])) for r in its}
            its = sorted((r for r in its if levels[r["urn"]] and low <= levels[r["urn"]] < high), key=lambda r: levels[r["urn"]])
        return {"total": len(its), "texts": [self._said(r) for r in its[:most]]}

    def bands(self) -> list[dict]:
        """The levels, by twos."""
        return [{"levels": levels, "name": name} for levels, name, _, _ in grade.BANDS]

    def text(self, urn: str) -> dict:
        """What there is to say of a text before it's opened."""
        r, work, lang = self._row(urn), self.reading.library.work(urn), lang_of_urn(urn)
        if r is None and work is None:
            raise LookupError("There’s no such text in the catalogue.")
        its = r or work
        info = grade.load((work or r)["grade_info"]) or grade.load(its["grade_info"])
        out = {"urn": urn, "lang": lang, "author": its["author"], "title": its["title"], "author_own": its["author_grc"] or "",
               "title_own": its["title_grc"] or "", "words": work["n_tokens"] if work else its.get("words") or 0,
               "level": grade.short(grade.level(info)), "why": grade.explain(info) if grade.level(info) else "",
               "english": bool(translations.shared().of(urn)), "here": work is not None, "own": own.is_own(urn),
               "parts": self.reading.library.parts(urn) if work else [], "done": "", "known": None, "goal": 0, "more": 0,
               "simply": bool(work) and work["engine"] in ("lookup", "whitaker")}
        if work:
            share = self.reading._finished.share(self.reading.library, urn) if urn in self.reading._finished.texts() else 0
            out["done"] = percent(share) if share else ""
        elif (known := self._estimate(urn, lang)) is not None:
            t = recommend.Text(urn, "", "", "", 0, known, None, False)
            out |= {"known": round(known.pct), "goal": t.goal, "more": roughly(t.more)}
        return out

    def _estimate(self, urn: str, lang: str) -> recommend.Known | None:
        """How much of a text you'd know, by what's listed of it."""
        if not self._all(lang):
            return None
        vocab = self._vocab
        with contextlib.closing(self._profiles(lang)) as its:
            listed = its.text(urn)
            if listed is None:
                return None
            if self._levels.get(lang, (None,))[0] is not vocab.levels:
                self._levels[lang] = vocab.levels, its.by_level(vocab.levels)
            levels, (ids, times) = self._levels[lang][1], its.counts(urn)
        return recommend.known(zip(times, (levels[i] for i in ids)), min(1.0, SAMPLE / (listed.words or 1)))

    # ------------------------------------------------------------ what to read next
    def recommended(self, lang: str) -> Generator:
        """What to read next, in small steps: three lists, and how many words you know."""
        vocab, library, done = self._vocab, self.reading.library, self.reading._finished
        n = vocab.words_known(lang)
        out = {"known": n, "start": recommend.START, "lists": [], "hidden": len(self._hidden(lang))}
        if n < recommend.START:
            return out
        if self._mine is None or self._mine.path != library.path:
            self._mine = recommend.Mine(library.path)
        works, begun = library.works(), done.texts()
        sizes = {w["urn"]: len(library.sizes(w["urn"])) for w in works if w["urn"] in begun}
        finished = {u: done.spans(u, sizes.get(u, 1)) for u in begun}
        in_sets = {u for x in self._sets(lang) for u in x.urns()}
        yield
        with contextlib.closing(self._profiles(lang)) as its:
            texts = yield from recommend.looking(lang, snapshot(vocab), self._mine, works, finished, begun,
                                                 translations.shared().texts(), in_sets, its)
        names = {r["urn"]: (r["author"], r["title"]) for r in (*self._all(lang), *works)}           # (the ones that lists show)
        lists = recommend.choose([t for t in texts if t.urn in names], self._hidden(lang))
        for name, its in zip(lists._fields, lists):
            if its:
                out["lists"].append({"kind": name, "texts": [
                    {"urn": t.urn, "part": t.part, "author": names[t.urn][0], "title": names[t.urn][1], "words": t.words,
                     "here": t.mine,
                     "known": round(t.known.pct), "goal": t.goal, "more": t.more if t.mine else roughly(t.more),
                     "level": grade.short(t.level), "english": t.translated, "liked": t.liked} for t in its]})
        return out

    def _hidden(self, lang: str) -> list[str]:
        return [u for u in self._store.setting("recommend_hidden").split() if lang_of_urn(u) == lang]

    def hide(self, urn: str) -> None:
        """Don't recommend a text any more."""
        its = dict.fromkeys([*self._store.setting("recommend_hidden").split(), urn])
        self._store.set_setting("recommend_hidden", " ".join(its))

    def bring_back(self, lang: str) -> None:
        """Recommend the ones that were hidden again."""
        its = self._store.setting("recommend_hidden").split()
        self._store.set_setting("recommend_hidden", " ".join(u for u in its if lang_of_urn(u) != lang))

    # ------------------------------------------------------------ reading sets
    def _sets(self, lang: str) -> list[ReadingSet]:
        return MySets(self._store).sets_in(lang) + sets_in(lang)

    def sets(self, lang: str) -> list[dict]:
        """The reading sets of a language, yours first: their texts, with why each is there and whether it's on the phone."""
        have = {w["urn"]: w for w in self.reading.library.works()}
        listed = {r["urn"]: r for r in self._all(lang)}
        out = []
        for x in self._sets(lang):
            its = [{"urn": t.urn, "part": t.part, "why": t.why, "here": t.urn in have,
                    "title": (have.get(t.urn) or listed.get(t.urn) or {}).get("title", ""),
                    "author": (have.get(t.urn) or listed.get(t.urn) or {}).get("author", "")} for t in x.texts]
            out.append({"id": x.id, "name": x.name, "about": x.about, "texts": its})
        return out

    # ------------------------------------------------------------ words to learn first
    def to_learn(self, urn: str, part: str = "") -> Generator:
        """The words of a text, or of a book of it, that you have no card for, the most common first, in small steps; and how many
        of them it takes to have so much of it in your cards."""
        vocab = self._vocab
        yield from vocab.covering(urn)
        its = vocab.to_learn(urn, part or None)
        words = []
        for n, (unit, times) in enumerate(its.words[:WORDS]):
            if n % 5 == 0:
                yield
            lemma, pos, form = its.sample[unit][:3]
            front, back = vocab.offer_text(unit, lemma, pos, form)
            words.append({"unit": unit, "front": front, "back": back, "times": times})
        work = self.reading.library.work(urn)
        return {"title": work["title"], "parts": self.reading.library.parts(urn), "part": part, "have": round(its.pct()),
                "total": len(its.words), "words": words, "deck": self._deck(work, part),
                "marks": [{"pct": p, "words": its.enough(p)} for p in MARKS if its.pct() < p]}

    @staticmethod
    def _deck(work: dict, part: str) -> str:
        """The deck that they go in, as on a computer."""
        return "::".join(filter(None, ("Pre-read", work["title"], part)))

    def learn(self, urn: str, units: list[str], part: str = "") -> dict:
        """Make cards for these words of a text: how many, and in which deck."""
        vocab = self._vocab
        its = vocab.to_learn(urn, part or None)
        deck, there = self._deck(self.reading.library.work(urn), part), {u for u, _ in its.words}
        made = [u for u in units if u in there]
        for n, unit in enumerate(made, 1):
            lemma, pos, form = its.sample[unit][:3]
            vocab.learn(unit, deck, *vocab.offer_text(unit, lemma, pos, form), commit=n == len(made))
        vocab.refresh()
        return {"made": len(made), "deck": deck}
