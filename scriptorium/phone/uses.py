"""How a word is used: its family (texts/families.py), which of your texts have it, in which forms and beside which words
(texts/word_profile.py); and the rare words of a text (texts/rare.py)."""
from __future__ import annotations

from collections.abc import Generator

from scriptorium.lang.languages import lang_of, lang_of_urn, match_key
from scriptorium.phone.reading import Reading
from scriptorium.texts.families import families
from scriptorium.texts.rare import rare_words
from scriptorium.texts.word_profile import profiling

RELATIVES, FORMS, BESIDE, TEXTS, RARE = 40, 12, 24, 12, 60          # how many of each are listed


class Uses:
    """What there is to say of a word beyond its entry."""

    def __init__(self, folder: str, reading: Reading):
        self.folder, self.reading = folder, reading

    def family(self, word: str) -> dict:
        """A headword's relatives, the most common first in each list."""
        its = families(lang_of(word)).of(word)
        return {"from": [{"word": o.word, "kind": o.kind} for o in its.origins], "further": list(its.further),
                "made": list(its.made[:RELATIVES]), "akin": list(its.akin[:RELATIVES]),
                "others": [{"word": top, "words": list(words[:RELATIVES])} for top, words in its.others],
                "english": [{"word": w, "english": english} for w, english in its.english]}

    def used(self, word: str) -> Generator:
        """How a headword is used in your texts and in the catalogue's, in small steps."""
        vocab, library = self.reading._vocab, self.reading.library
        vocab.refresh()
        if library.db is None:
            return {"times": 0, "texts": 0}
        its = yield from profiling(library.path, match_key(word), vocab.parsed(lang_of(word)), self.folder)
        works = {w["urn"]: w for w in library.works()}
        return {"times": its.times, "texts": its.texts, "rate": round(its.rate, 1),
                "uses": [{"urn": u.urn, "author": works[u.urn]["author"], "title": works[u.urn]["title"], "times": u.times,
                          "rate": round(u.rate, 1)} for u in its.uses[:TEXTS]],
                "forms": [{"said": f.said, "times": f.times, "spelt": [form for form, _ in f.spelt[:3]]}
                          for f in its.forms[:FORMS]],
                "beside": [{"word": b.lemma, "times": b.times} for b in its.beside[:BESIDE]],
                "shares": [{"what": what, "of": [{"name": name, "times": n} for name, n in of]} for what, of in its.shares],
                "listed": its.listed, "out_of": its.out_of,
                "most": [{"author": author, "title": title, "rate": round(rate, 1)} for author, title, rate in its.most]}

    def rare(self, urn: str) -> Generator:
        """The rare words of a text, in small steps: those that none of your other texts has, and those that hardly any text
        of the catalogue has."""
        vocab, library = self.reading._vocab, self.reading.library
        mine = yield from vocab.covering(urn)
        others = []
        for w in library.works():
            if w["urn"] != urn and lang_of_urn(w["urn"]) == lang_of_urn(urn):
                others.append((yield from vocab.covering(w["urn"])).counts)
        its = rare_words(urn, mine.counts, others, self.folder)
        heads = {}
        for unit, (lemma, _, _) in mine.sample.items():
            heads.setdefault(unit.split("|")[0].replace("F:", "L:"), lemma)

        def said(words) -> list[dict]:
            return [{"word": heads.get(w.unit, w.unit[2:]), "times": w.times, "listed": w.listed,
                     "gloss": self.reading.lex.gloss(heads.get(w.unit, ""))} for w in words[:RARE]]
        yield
        return {"title": library.work(urn)["title"], "only": said(its.only), "few": said(its.few), "others": its.others,
                "out_of": its.out_of}
