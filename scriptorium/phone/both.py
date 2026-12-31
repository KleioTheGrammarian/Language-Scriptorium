"""The phone's exercises for those who study both Greek and Latin (core/both.py and the modules under texts/, as on a
computer): pairs of words to match, a verse of the Bible to put into the other language, the words that one of them gives you
in the other, two words' forms beside each other, the texts that go together, with the Bible in both, and the words that only
look alike. All but the last and the forms need a file with the words of both, which is downloaded like a dictionary."""
from __future__ import annotations

import random

from scriptorium.core import both
from scriptorium.forms.beside import SUGGESTED, beside
from scriptorium.importing import vulgate
from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import LANG_NAMES, match_key
from scriptorium.phone.form_questions import FormQuestions
from scriptorium.phone.reading import Reading
from scriptorium.texts import greek_and_latin, pair_drill
from scriptorium.texts.across import SIDES, Across, Verse
from scriptorium.texts.looking_up import to_greek
from scriptorium.texts.pair_drill import WORD, Round

SHOWN = 100                     # words of a list, the most common first
FIRST = ("JOH", "1")            # where the Bible opens


def to_match(words: list[str], done) -> list[dict]:
    """A side of the board."""
    return [{"word": w, "done": w in done} for w in words]


class Both:
    """All of them. `round` is the pairs being matched, and `verse` what's to be put into another language, `to`."""

    def __init__(self, reading: Reading, forms: FormQuestions):
        self.reading, self.cards, self.forms = reading, reading.cards, forms
        self.round: Round | None = None
        self.verse: Verse | None = None
        self.to = "la"
        self._half: list = []

    @property
    def across(self) -> Across:
        """The file with the words of both."""
        return next(iter(self.cards.lex.across.values())).across

    def _level(self, key: str) -> int:
        return self.cards.vocab.level("L:" + key)

    def both(self) -> dict:
        """Whether there's anybody for these, and whether the file is here."""
        return {"wanted": set(SIDES) <= set(self.cards.store.languages()), "here": self.across.db is not None}

    # ------------------------------------------------------------ pairs
    def begin_pairs(self, mine: bool = False) -> dict:
        """Some pairs to match. mine: only of words that somebody has a card for in one of the languages."""
        its = pair_drill.usual_pairs(self.across)
        if mine:
            self.cards.vocab.refresh()
            its = [p for p in its if self._level(match_key(p.greek)) or self._level(match_key(p.latin))]
        self.round = Round(self.across, its)
        return self._board()

    def match_pair(self, greek: str, latin: str) -> dict:
        """Whether two words go together."""
        return self._board(self.round.match(greek, latin))

    def _board(self, right: bool | None = None) -> dict:
        r = self.round
        out = {"right": right, "greek": to_match(r.left, r.done), "latin": to_match(r.right, r.done.values()), "wrong": len(r.wrong),
               "over": bool(r.pairs) and r.over}
        if out["over"]:
            missed = r.missed()
            out["pairs"] = [{"greek": p.greek, "latin": p.latin, "missed": p in missed,
                             "gloss": p.gloss or ((its := self.across.word(p.greek)) and its.gloss) or ""} for p in r.pairs]
        return out

    def cards_of_pairs(self, front: str) -> dict:
        """Make cards of the pairs that were missed, or of all of them if none was: this language on the front."""
        pairs = self.round.missed() or self.round.pairs
        made = sum(both.make_card(self.cards.store, self.across, {"grc": p.greek, "la": p.latin}[front]) for p in pairs)
        return {"made": made, "deck": both.DECK}

    # ------------------------------------------------------------ a verse
    def a_verse(self, to: str = "", book: str = "") -> dict:
        """A verse to put into this language, from any of the books put into Latin from the Greek, or from this one."""
        self.to = to or self.to
        self.verse = v = pair_drill.pick_verse(self.across, random.Random(), (book,) if book else ())
        books = [[b.code, b.title] for b in vulgate.books().values() if b.by and b.code in self.across.codes()]
        out = {"to": self.to, "ways": {lang: f"Into {LANG_NAMES[lang]}" for lang in reversed(SIDES)}, "book": book, "books": books}
        return out if v is None else {**out, "name": vulgate.place(v.book, v.cite), "text": {"la": v.greek, "grc": v.latin}[self.to],
                                      "in": v.book, "chapter": v.cite.partition(".")[0]}

    def compare_verse(self, typed: str) -> dict:
        """What the Bible has beside what somebody has written, with the words the two share."""
        v, typed = self.verse, {"grc": to_greek, "la": str}[self.to](nfc(typed.strip()))
        its = pair_drill.compare(typed, v, self.to, lambda form: both.headwords(self.cards.lex, form), self.across)
        return {"theirs": [{"la": v.latin, "grc": v.greek}[self.to], its.theirs], "yours": [typed, its.yours], "right": its.right,
                "of": len(its.theirs), "to": self.to}

    # ------------------------------------------------------------ the words that one language gives you in the other
    def half_known(self, lang: str = "la") -> dict:
        """The words of a language that somebody hasn't got, and that one they know in the other gives them a start on."""
        self.cards.vocab.refresh()
        self._half = its = greek_and_latin.half_known(self.across, lang, self._level, self.reading.folder)
        return {"lang": lang, "langs": {x: f"{LANG_NAMES[x]}, from your {side.name}" for x, side in reversed(SIDES.items())},
                "name": LANG_NAMES[lang], "other": SIDES[lang].name, "total": len(its),
                "words": [{"word": h.word, "gloss": h.gloss, "by": h.by, "how": h.how} for h in its[:SHOWN]]}

    def learn_half(self, lang: str, words: list[str]) -> dict:
        """Make cards for these: how many, and in which deck."""
        vocab, there = self.cards.vocab, {h.word for h in self._half}
        its = both.to_learn(self.forms.forms_there, lang, [w for w in words if w in there])
        deck, made = f"Pre-read::{LANG_NAMES[lang]} from {SIDES[lang].name}", [u for u, _ in its.words]
        for n, unit in enumerate(made, 1):
            lemma, pos, form = its.sample[unit][:3]
            vocab.learn(unit, deck, *vocab.offer_text(unit, lemma, pos, form), commit=n == len(made))
        vocab.refresh()
        return {"made": len(made), "deck": deck}

    # ------------------------------------------------------------ forms beside each other
    def beside(self, greek: str = "", latin: str = "") -> dict:
        """The forms of a Greek and a Latin word that go together. One left empty is the other's usual translation."""
        forms, greek, latin = self.forms.forms_there, to_greek(nfc(greek.strip())), latin.strip()
        if not greek and not latin:
            greek, latin = SUGGESTED[0]
        greek, latin = greek or self._usual(latin), latin or self._usual(greek)
        words = dict(zip(SIDES, (greek, latin)))
        found = [forms.paradigm(lang, word) if word and forms.available(lang) else None for lang, word in words.items()]
        its = beside(*found) if all(found) else []
        missing = next((w for w, p in zip(words.values(), found) if p is None), "")
        said = "" if its else (f"There’s no table of the forms of {missing} here." if missing else
                               "There’s none for it in the other language: write that one too." if not all(words.values()) else
                               "One of them is a verb and the other isn’t.")
        return {"words": words, "suggested": SUGGESTED, "said": said, "tables": [
            {"name": x.name, "note": x.note, "why": x.why, "sides": [
                {"lang": p.lang, "lemma": p.lemma, "table": self.forms.table_of(p, table, same) if table else None,
                 "none": "" if table else f"{LANG_NAMES[p.lang]} has no such form."}
                for p, table, same in zip(found, (x.greek, x.latin), x.same)]} for x in its]}

    def _usual(self, word: str) -> str:
        found = self.across.word(word) if word else None
        return next(iter(self.across.said_of(found, 1)), "") if found else ""

    # ------------------------------------------------------------ texts that go together
    def models(self) -> list[dict]:
        """The Latin texts that have a Greek one behind them, and where each is."""
        here = {w["urn"] for w in self.reading.library.works()}

        def side(lang: str, urn: str, place: tuple[str, ...]) -> dict:
            return {"lang": lang, "name": LANG_NAMES[lang], "urn": urn, "here": urn in here, "cite": place[0] if place else "",
                    "place": "–".join(place)}
        return [{"title": m.title, "note": m.note, "sides": [side(lang, *m.side(lang)) for lang in reversed(SIDES)]}
                for m in greek_and_latin.models()]

    # ------------------------------------------------------------ the Bible
    def bible(self, book: str = "", chapter: str = "") -> dict:
        """A chapter in both languages, with the words of each verse that go together."""
        across, books = self.across, vulgate.books().values()
        there = [b for b in books if b.code in across.codes()]
        book = book or FIRST[0]
        chapters = across.chapters(book)
        chapter = chapter if chapter in chapters else FIRST[1] if FIRST[1] in chapters else chapters[0]
        return {"book": book, "books": [[b.code, b.title] for b in there], "chapter": chapter, "chapters": chapters, "verses": [
            {"cite": v.cite.partition(".")[2], "greek": self._cut(v.greek), "latin": self._cut(v.latin)}
            for v in across.chapter(book, chapter)]}

    @staticmethod
    def _cut(text: str) -> list[list]:
        """A verse as [what's before a word, the word, where it starts], with what's after the last one."""
        out, at = [], 0
        for m in WORD.finditer(text):
            out.append([text[at:m.start()], m.group(), m.start()])
            at = m.end()
        return [*out, [text[at:], "", len(text)]]

    def bible_word(self, book: str, chapter: str, verse: int, side: int, start: int) -> dict:
        """What there is to say of a word of a verse and the one that goes with it, and where that is."""
        v = self.across.chapter(book, chapter)[verse]
        said, word = both.matched(self.across, self.cards.lex, v, side, start)
        other = both.partner(v, side, start)
        return {"said": said, "word": word.head if word else "",
                "other": None if other is None else both.begins((v.greek, v.latin)[1 - side], other)}

    # ------------------------------------------------------------ and those that don't
    def lookalikes(self) -> list[list[str]]:
        """Words that look like one word in two languages, and aren't."""
        return [list(x) for x in greek_and_latin.lookalikes()]
