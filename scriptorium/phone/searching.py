"""Searching the texts that are on the phone: for words in all their forms, near each other or in a sentence, as the Library's
Search tab does (texts/search.py), and for every place with one word (texts/concordance.py)."""
from __future__ import annotations

import re
from collections.abc import Generator

from scriptorium.lang import typed
from scriptorium.lang.languages import LANGUAGES, bare
from scriptorium.lang.parses import can_ask
from scriptorium.phone.reading import Reading
from scriptorium.phone.words import Words
from scriptorium.texts import concordance
from scriptorium.texts.search import MOST, Part, Query, Unknown, finding

LISTED = 300                                            # sentences that are listed; what comes after them is only counted
AT_ONCE = 10                                            # told to the page together


class Searching:
    """Looks for words in the texts."""

    def __init__(self, reading: Reading, words: Words):
        self.reading, self.words = reading, words

    def can_ask(self, lang: str) -> dict[str, list]:
        """What a word's form can be asked for: {"case": [["Gen", "genitive"], …], …}."""
        return {k: [[value, name] for value, name in its.items()] for k, its in can_ask(lang).items()}

    def _meant(self, text: str, lang: str, exact: bool) -> str:
        """What's typed with Latin letters for a Greek word, by its sound: the headword it's likeliest to be, the one that
        your texts have most often, or else one of the dictionary's."""
        if exact or not LANGUAGES[lang].beta_code or not typed.is_latin(text):
            return text
        ways = [re.compile("".join(f"[{c}]" for c in way)) for way in typed.ways(text)]
        lemmas, library = self.reading.library.lemmas(), self.reading.library
        found = [n for n, (lemma, _, _) in lemmas.items() if any(way.fullmatch(bare(lemma)) for way in ways)]
        if found:
            often = library.q(f"SELECT lemma_id FROM work_forms WHERE lemma_id IN ({','.join('?' * len(found))}) "
                              "GROUP BY lemma_id ORDER BY SUM(count) DESC LIMIT 1", found).fetchone()
            return lemmas[often[0] if often else found[0]][0]
        its = self.words.typed(text, lang)
        whole = [h for h in its["heads"] if h["whole"]]
        return next((x["head"] for x in (*whole, *its["forms"], *its["heads"])), text)

    def search(self, lang: str, parts: list[dict], near: str = "sentence", words: int = 10, ordered: bool = False,
               urn: str = "") -> Generator:
        """Up to three words, each {"text", "exact", "asked": {"case": "Gen"}}, in one sentence or nearer. It tells what it finds
        as it goes on, {"works": […]}, and at the end how the search was understood."""
        its = [Part(p.get("text", "").strip(), bool(p.get("exact")), tuple(sorted((p.get("asked") or {}).items())))
               for p in parts[:MOST]]
        its = [p._replace(text=self._meant(p.text, lang, p.exact)) for p in its if p.text or p.asked]
        if not its:
            return {"said": "", "total": 0, "more": False}
        q = Query(lang, tuple(its), near, words, ordered)
        vocab = self.reading._vocab
        vocab.refresh()
        try:
            found = yield from self._told(finding(self.reading.library.path, q, vocab.parsed(lang), {urn} if urn else None,
                                                  LISTED))
        except Unknown as e:
            return {"said": q.said(), "total": 0, "more": False, "unknown": str(e)}
        return {"said": q.said(), **found}

    def places(self, urn: str, p: int, s: int) -> Generator:
        """Every place in your texts with the word that starts at a letter of a passage, told as search() tells it."""
        reading = self.reading
        info = reading._info(reading._open(urn), p, s)
        if not info["unit"]:
            return {"said": info["lemma"] or info["form"], "total": 0, "more": False}
        library, vocab = reading.library, reading._vocab
        found = yield from self._told(concordance.searching(library.path, info["unit"], library.lemmas(), library.morphs(),
                                                            vocab.fixes, vocab.fixes_here, limit=LISTED))
        return {"said": info["lemma"] or info["form"], **found}

    def _told(self, steps: Generator) -> Generator:
        """Pass on what a search finds, some sentences at a time, and give the sum of it."""
        works = {w["urn"]: w for w in self.reading.library.works()}
        some, total, more = [], 0, False
        for its in steps:
            if not isinstance(its, tuple):
                yield its
                continue
            kind, *rest = its
            if kind == "place":
                p = rest[0]
                some.append({"p": p.pidx, "s": p.start, "cite": p.cite, "text": p.sentence, "words": [list(w) for w in p.words]})
                if len(some) < AT_ONCE:
                    continue
                urn, times = p.urn, 0
            elif kind == "work":
                urn, times = rest
                total += times
            else:
                more = True
                continue
            work = works[urn]
            yield {"urn": urn, "author": work["author"], "title": work["title"], "times": times, "places": some}
            some = []
        return {"total": total, "more": more}
