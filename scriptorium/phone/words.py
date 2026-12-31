"""The phone's dictionaries: what's typed, a word's entries, and entries by their meaning in English."""
from __future__ import annotations

import re
import sqlite3

from scriptorium.lang.languages import LANGUAGES, lang_of, match_key
from scriptorium.phone.senses import senses
from scriptorium.texts import looking_up
from scriptorium.texts.across import SIDES
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.looking_up import DICT_INFO, short_title

MOST = 60                               # rows in a list
COMMONEST = {"grc": "shortdefs WHERE src='Scriptorium'", "la": "core WHERE gloss != ''"}       # where a language's common words are


class Words:
    """Looks things up in the dictionaries that are on the phone."""

    def __init__(self, lex: Lexicon):
        self.lex = lex
        self._commonest: dict[str, list[tuple[str, str]]] = {}

    def here(self) -> dict[str, list[dict]]:
        """The dictionaries there are, by language: {"grc": [{"dict": "lsj", "name": "LSJ"}], "la": []}."""
        return {lang: [{"dict": d, "name": short_title(d)} for d in self.lex.part(lang).here()] for lang in LANGUAGES}

    def _first(self, lang: str) -> str:
        """The dictionary that's asked for a language's headwords: the full one, if it's here."""
        part = self.lex.part(lang)
        its = part.here()
        return part.BIG if part.BIG in its else its[0] if its else ""

    def _common(self, lang: str) -> list[tuple[str, str]]:
        """[(headword, meaning)] of a language's most common words: Scriptorium's own list, or Dickinson College's."""
        if lang not in self._commonest:
            try:
                self._commonest[lang] = self.lex.part(lang).db.execute(
                    f"SELECT head, gloss FROM {COMMONEST[lang]} ORDER BY rank").fetchall()
            except sqlite3.Error:                       # (Latin's come with the forms, which aren't here)
                self._commonest[lang] = []
        return self._commonest[lang]

    def came(self, lang: str):
        """The dictionaries of a language aren't what they were: open them again."""
        self.lex.reload(lang)
        self._commonest.pop(lang, None)

    def typed(self, text: str, lang: str) -> dict:
        """What to list for what's been typed so far: {"heads": headwords that begin so (`whole`: it's just that), "forms":
        the words it's a form of}."""
        d = self._first(lang)
        if not d or not text.strip():
            return {"heads": [], "forms": []}
        heads: dict[str, dict] = {}
        for entry, head, _hom, gloss in looking_up.beginning(self.lex, d, text, MOST):
            its = heads.setdefault(head, {"head": head, "gloss": "", "ids": [], "whole": looking_up.spelled(d, text, head)})
            its["ids"].append(entry)
            its["gloss"] = its["gloss"] or self.lex.short(head) or gloss
        forms: dict[str, dict] = {}
        for form, head in looking_up.forms_typed(self.lex, d, text):
            if head not in heads and (head in forms or self.lex.entries(head)):
                its = forms.setdefault(head, {"form": form, "head": head, "gloss": self.lex.gloss(head)})
                if its["form"] in heads:                # (ἀνδρῶν is ἀνήρ's, and not ἀνδρών, which the table has too)
                    its["form"] = form
        return {"heads": list(heads.values()), "forms": list(forms.values())}

    def english(self, text: str) -> list[dict]:
        """The entries whose meaning has this in it, from the first dictionary of each language: the most common words first
        (ἵππος before κόττος, a horse too)."""
        out, q = [], re.sub("^(to|an?|the) (?=.)", "", text.strip().lower())
        if not q:
            return []
        word = re.compile(rf"(?<![a-z]){re.escape(q)}(?![a-z])")
        for lang in LANGUAGES:
            if d := self._first(lang):
                common = [(head, gloss) for head, gloss in self._common(lang) if word.search(gloss.lower())]
                common.sort(key=lambda w: re.split("[,;(]", w[1].lower())[0].strip() != q)          # (what means just that)
                heads = [{"head": head, "gloss": gloss, "ids": None} for head, gloss in common]
                keys = {match_key(head) for head, _ in common}
                heads += [{"head": head, "gloss": gloss, "ids": [entry]} for entry, head, _, gloss
                          in looking_up.in_english(self.lex, d, q) if match_key(head) not in keys]
                out.append({"lang": lang, "dict": d, "name": short_title(d), "heads": heads[:MOST]})
        return out

    def _across(self, lang: str, word: str) -> dict | None:
        """The words of the other language for one, if the file with both is here."""
        across = self.lex.across[lang].across
        found = across.word(word)
        said = across.said_of(found) if found else []
        return {"name": SIDES[lang].name, "words": said} if said else None

    def entry(self, word: str, d: str = "", ids: list[int] | None = None) -> dict:
        """A word's entries, in the dictionary named or in the first of its language that has it."""
        word = looking_up.clean_word(word)
        lang = DICT_INFO[d]["lang"] if d else lang_of(word)
        part = self.lex.part(lang)
        names = part.here()
        out = {"word": word, "lang": lang, "dict": d, "name": "", "entries": [], "gloss": "", "forms": [], "of": [], "near": [],
               "also": [], "across": None}
        if not names:
            return out
        if d not in names:
            first = self._first(lang)
            d = next((x for x in (first, *names) if self.lex.entries(word, x)), first)
        found = looking_up.Found(ids) if ids else looking_up.look_up(self.lex, d, word)
        marks = ",".join("?" * len(found.ids))
        heads = dict(part.db.execute(f"SELECT id, head FROM entries WHERE id IN ({marks})", found.ids).fetchall())
        shown = next((heads[i] for i in found.ids if i in heads), word)
        out.update(dict=d, name=short_title(d), near=found.near, gloss=self.lex.gloss(shown) if found.ids else "",
                   entries=[{"id": i, "head": heads[i], "senses": senses(d, self.lex.runs(i))} for i in found.ids if i in heads],
                   forms=[head for head, _ in found.forms_of],
                   of=[] if found.ids else list(dict.fromkeys(lemma for lemma, _, _ in self.lex.candidates(word)))[:3],
                   across=self._across(lang, shown), also=[{"dict": x, "name": short_title(x)} for x in names if x != d and self.lex.entries(shown, x)])
        return out
