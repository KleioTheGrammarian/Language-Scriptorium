"""Finding words in one text: some letters as they're typed, or every form of a word. Accents, breathings, macrons and
capitals don't matter, nor does punctuation between words."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Generator
from typing import NamedTuple

from scriptorium.lang import typed
from scriptorium.lang.greek import beta_to_unicode
from scriptorium.lang.languages import LANGUAGES, bare, match_key
from scriptorium.turns import finish

SHOWN = ("p", "l")          # the kinds of passage whose text is searched: prose and lines, not headings or speakers


class Hit(NamedTuple):
    """A place in a text: the passage, by its number, and where in it the words start and end."""
    pidx: int
    start: int
    end: int


class Finder:
    """What's searched of a text. `headword` says what a word of it counts as: (passage, word) → (its headword, that
    one's key)."""

    def __init__(self, passages: list, lang: str, headword: Callable[[int, tuple], tuple[str, str]]):
        self.passages, self.lang, self.headword = passages, lang, headword
        self._letters: dict[str, str] = {}              # each letter without its marks
        self._folded: list[str] | None = None
        self._words: list[tuple[Hit, str, str]] | None = None
        self._names: dict[str, str] = {}

    def typed(self, text: str) -> str:
        """What was typed, in the text's own letters: "logos" is λογος in a Greek text."""
        if LANGUAGES[self.lang].beta_code and text.isascii():
            return beta_to_unicode(text)
        return text

    def forget_headwords(self):
        """You gave a word another headword: look them up again."""
        self._words = None

    # ------------------------------------------------------------ as it's typed
    def _letter(self, ch: str) -> str:
        """A letter without its marks; "" for a mark by itself, and a space for anything else."""
        got = self._letters.get(ch)
        if got is None:
            letter = ch.isalnum() and unicodedata.category(ch) != "Lm"          # (Lm: ʼ, one of the apostrophes)
            got = "" if unicodedata.combining(ch) else bare(ch) if letter else " "
            self._letters[ch] = got
        return got

    def _fold(self, text: str) -> tuple[str, list[int]]:
        """A text's letters without marks, with one space between words, and where each came from."""
        out, at = [], []
        for i, ch in enumerate(text):
            f = self._letter(ch)
            if f == " " and (not out or out[-1] == " "):
                continue
            for c in f:
                out.append(c)
                at.append(i)
        return "".join(out), at

    def folding(self) -> Generator[None, None, None]:
        """Get everything ready for phrase(), in small steps (turns.py)."""
        folded = []
        for i, p in enumerate(self.passages):
            folded.append(self._fold(p[3])[0] if p[2] in SHOWN else "")
            if i % 200 == 199:
                yield
        self._folded = folded

    def _pattern(self, text: str, by_sound: bool) -> re.Pattern | None:
        """What to look for among the letters without marks."""
        wanted = self._fold(self.typed(text))[0].strip()
        ways = [re.escape(wanted)] if wanted else []
        if by_sound and LANGUAGES[self.lang].beta_code and typed.is_latin(text):
            words = [typed.pattern(w) for w in re.findall(r"[^\W\d_]+", text)]
            if words and all(words):
                ways.append(" ".join("".join(f"[{c}]" for c in way) for way in words))
        return re.compile("|".join(ways)) if ways else None

    def phrase(self, text: str, by_sound: bool = False) -> list[Hit]:
        """Where these letters are, in the text's order. by_sound: Latin letters are Greek ones by their sound too, and not only
        Beta Code: menin finds μῆνιν (lang/typed.py)."""
        wanted = self._pattern(text, by_sound)
        if wanted is None:
            return []
        if self._folded is None:
            finish(self.folding())
        hits = []
        for i, folded in enumerate(self._folded):
            found = list(wanted.finditer(folded))
            at = self._fold(self.passages[i][3])[1] if found else []
            for m in found:
                line, end = self.passages[i][3], at[m.end() - 1] + 1
                while end < len(line) and unicodedata.combining(line[end]):
                    end += 1
                hits.append(Hit(i, at[m.start()], end))
        return hits

    # ------------------------------------------------------------ every form
    def _all_words(self) -> list[tuple[Hit, str, str]]:
        """[(where a word is, its headword's key, its letters)] of the whole text."""
        if self._words is None:
            self._words, self._names, letters = [], {}, {}
            for i, p in enumerate(self.passages):
                for tok in p[4] if p[2] in SHOWN else ():
                    lemma, key = self.headword(i, tok)
                    form = p[3][tok[0]:tok[1]]
                    if form not in letters:
                        letters[form] = bare(form)
                    self._words.append((Hit(i, tok[0], tok[1]), key, letters[form]))
                    if key:
                        self._names.setdefault(key, lemma)
        return self._words

    def forms(self, word: str, other=lambda word: ()) -> tuple[list[Hit], list[str]]:
        """Where every form of a word is, and which headwords those are. `word` can be the headword or any form of it.
        `other` gives the headwords' keys of a form that isn't in the text."""
        word = self.typed(word.strip())
        letters, words = bare(word), self._all_words()
        keys = {k for k in self._names if bare(k) == letters}
        if match_key(word) in keys and match_key(word) != letters:
            keys = {match_key(word)}                    # typed with its accents: εἶμι isn't εἰμί
        keys = keys or {k for _, k, form in words if k and form == letters} or {k for k in other(word) if k in self._names}
        hits = [hit for hit, k, _ in words if k in keys]
        return hits, sorted({self._names[k] for _, k, _ in words if k in keys}) if hits else []
