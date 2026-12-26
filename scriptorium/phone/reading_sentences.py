"""The phone's exercise with sentences: whole ones from its texts in which somebody knows every word, or all but one, two or three
(texts/sentences.py, as on a computer). They come one at a time, with room for a translation, and can be compared with the published
one."""
from __future__ import annotations

import os
from collections.abc import Generator

from scriptorium.core.first_weeks import FirstWeeks
from scriptorium.core.vocab import KNOWN_FROM
from scriptorium.core.word_info import about_name, token_info
from scriptorium.importing import translation_tei
from scriptorium.lang.languages import LANG_NAMES, lang_of_urn
from scriptorium.lang.parses import describe_morph
from scriptorium.phone.cards import on_day
from scriptorium.phone.reading import TRANSLATIONS, Reading
from scriptorium.texts import sentences, translations
from scriptorium.texts.dictionaries import short_gloss
from scriptorium.texts.in_translation import Finder
from scriptorium.texts.library import work_names
from scriptorium.texts.my_translations import MyTranslations
from scriptorium.texts.quotes import Quote, in_text

A_LOOK = 4                      # seconds: a sentence passed over sooner than this hasn't been read
KINDS = ("", "prose", "verse")
PAST = 50                       # how many somebody can go back


class ReadingSentences:
    """The sentences to read, one after another. `its` is the list of those of the phone's texts."""

    def __init__(self, reading: Reading, its: sentences.Sentences):
        self.reading, self.sentences = reading, its
        self._line: sentences.LinedUp | None = None
        self._lang, self._looked = "", ()               # what `_line` was worked out from
        self._quote: Quote | None = None                # the one that's showing, and those before it
        self._past: list[Quote] = []
        self._finders: dict[str, tuple[int, Finder]] = {}       # {a translation's file: (the library's stamp, it)}

    @property
    def _store(self):
        return self.reading.cards.store

    @property
    def _mine(self) -> MyTranslations:
        return MyTranslations(self._store)

    # ------------------------------------------------------------ what there is
    def sentences_choices(self, lang: str = "") -> Generator:
        """What there is to read, in small steps: the phone may have to go through its texts first, and says how far it is."""
        store, library, its = self._store, self.reading.library, self.sentences
        langs = store.languages()
        lang = next((x for x in (lang, store.setting("sentences_lang")) if x in langs), langs[0])
        if store.setting("sentences_lang") != lang:
            store.set_setting("sentences_lang", lang)
        its.bring_up_to_date(library.stamp)
        while its.busy:
            yield {"say": f"Going through your texts for sentences: {its.done + 1} of {its.total}. It’s done once for each."
                   if its.total else "Going through your texts for sentences…"}
            yield 0.15
        now = (lang, store.version, library.stamp, its.version)
        if self._line is None or now != self._looked:
            yield {"say": "Looking for sentences…"}
            vocab = sentences.snapshot(self.reading.cards.vocab)
            yield
            found = yield from sentences.reading_through(its.path, vocab, lang)
            line = sentences.LinedUp(library, lambda: self._mine.places(), max(0, min(sentences.MOST_NEW, store.setting_int("sentences_new"))),
                                     store.setting("sentences_kind") if store.setting("sentences_kind") in KINDS else "",
                                     store.setting("sentences_from") or "")
            if self._line is not None:
                line.seen = self._line.seen
            if lang != self._lang:
                self._quote, self._past = None, []
            line.found, self._line, self._lang, self._looked = found, line, lang, now
        places = self._places(lang)
        if self._line.origin not in dict(places):
            self._line.origin = ""
        self._line.line_up()
        return {"lang": lang, "langs": {x: LANG_NAMES[x] for x in langs}, "places": places, "texts": bool(library.works()),
                "mine": self._mine.count(), "trouble": its.error, **self._chosen()}

    def _places(self, lang: str) -> list[tuple[str, str]]:
        """What sentences can come from: any text, or one of those there are."""
        works = [w for w in self.reading.library.works() if lang_of_urn(w["urn"]) == lang]
        return [("", "All your texts"), *((w["urn"], ", ".join(filter(None, work_names(w)))) for w in works)]

    def _chosen(self) -> dict:
        its = self._line
        return {"new": its.new, "kind": its.kind, "from": its.origin, "counts": its.counts, "few": its.counts[its.new] < sentences.FEW}

    def choose_sentences(self, new: int, kind: str, origin: str) -> dict:
        """Read these from now on: how many there are."""
        its = self._line
        its.new, its.kind, its.origin = max(0, min(sentences.MOST_NEW, new)), kind if kind in KINDS else "", origin
        for key, value in (("sentences_new", its.new), ("sentences_kind", its.kind), ("sentences_from", its.origin)):
            if self._store.setting(key) != str(value):
                self._store.set_setting(key, value)
        self._looked = (self._looked[0], self._store.version, *self._looked[2:])           # (that changes nothing about your cards)
        its.line_up()
        return self._chosen()

    # ------------------------------------------------------------ one after another
    def sentences_on(self, lang: str, fresh: bool = False, number: int = 0) -> Generator:
        """Read on where somebody was; or with a `fresh` sentence; or with the one whose translation has this number."""
        if self._line is None or self._lang != lang:
            yield from self.sentences_choices(lang)
        if number:
            return self.open_sentence(number)
        return self.next_sentence() if fresh or self._quote is None else self.sentence_now()

    def next_sentence(self, seconds: float = 0) -> dict:
        """The next one. seconds: how long somebody has looked at the one before."""
        its = self._line
        if self._quote is not None:
            self._past = [*self._past, self._quote][-PAST:]
            if seconds >= A_LOOK:
                FirstWeeks(self._store).count_sentence(self._lang)
        its.queue = its.to_do(its.queue)                # (they may have been lined up before this one was translated)
        if not its.queue:
            its.line_up(-self._quote.id if self._quote else None)
        for found, self._quote in its.quotes():
            shown = self._shown()
            if len({w["unit"] for w in shown["words"] if w["new"]}) <= len(found.new):
                return shown
        self._quote = None
        return {"none": True, **self._chosen()}

    def sentence_before(self) -> dict:
        """The one before."""
        if self._past:
            self._quote = self._past.pop()
        return self.sentence_now()

    def sentence_now(self) -> dict:
        """The one that's showing, with its words as they're known now."""
        return self._shown() if self._quote is not None else {"none": True, **self._chosen()}

    def _words(self) -> tuple[list[tuple[int, int, dict]], int, tuple] | None:
        """What's known of the sentence's words, [(from which letter of it, to which, what's known)], which passage of its text is
        the first of its own, and where it is in those; or None if it isn't in its text any more."""
        quote, library, cards = self._quote, self.reading.library, self.reading.cards
        (i, _), (j, _) = quote.start, quote.end
        passages = library.passages(quote.urn, (i, j))
        found = in_text(quote, passages, library.sections(quote.urn)) if passages else None
        if found is None:
            return None
        vocab = cards.vocab
        vocab.refresh()
        parsed = vocab.parsed(quote.lang)
        first = library.q("SELECT COUNT(*) FROM passages WHERE urn = ? AND seq < ?", (quote.urn, passages[0][0])).fetchone()[0]
        words, part = found
        out = []
        for a, b, (k, token) in words:
            info = token_info(vocab, cards.lex, parsed, quote.urn, passages, k, token)
            info["name"] = about_name(cards.lex, passages, info, quote.urn) if info["kind"] == "name" else ""
            out.append((a, b, info))
        return out, first, part

    def _shown(self) -> dict:
        quote = self._quote
        got, mine = self._words(), self._mine.of(quote.urn, quote.text, quote.cite)
        words, first = (got[0], got[1]) if got else ([], 0)
        return {"text": quote.text, "verse": quote.verse, "lang": quote.lang, "urn": quote.urn, "source": f"{quote.source} {quote.cite}".rstrip(),
                "words": [{"a": a, "b": b, "p": first + w["pidx"], "s": w["start"], "unit": w["unit"], "level": w["level"],
                           "new": bool(w["unit"]) and w["level"] < KNOWN_FROM} for a, b, w in words],
                "mine": mine.mine if mine else "", "when": on_day(mine.changed) if mine else "", "past": bool(self._past),
                "translated": bool(translations.shared().of(quote.urn))}

    def sentence_place(self) -> dict | None:
        """Where it is in its text, to open it there."""
        got = self._words()
        if got is None:
            return None
        _, first, ((i, a), _) = got
        return {"urn": self._quote.urn, "page": self.reading._open(self._quote.urn).page_of(first + i), "p": first + i, "s": a}

    # ------------------------------------------------------------ in English
    def keep_sentence(self, mine: str) -> int:
        """Keep what somebody has made of the sentence. With nothing it's forgotten. How many there are."""
        if self._quote is not None:
            self._mine.save(self._quote, mine)
        return self._mine.count()

    def compare_sentence(self) -> Generator:
        """What the published translation has for the sentence, and what each of its words means, in small steps. If the translation isn't
        here yet: where to get it, and where it goes (as Reading.translation)."""
        quote, reading = self._quote, self.reading
        got = self._words()
        if got is None:
            return {"words": [], "said": "Its text isn’t on the phone any more, or it has changed."}
        words, first, ((i, a), (j, b)) = got
        out = {"words": [self._word(info, quote.lang) for _, _, info in words if info["kind"] != "skip"]}
        if not translations.shared().of(quote.urn):
            return {**out, "blocks": [], "said": "None of the translations the app can get is of this text."}
        text = reading._open(quote.urn)
        _, entry = reading._entries(quote.urn)
        folder = os.path.join(reading.folder, TRANSLATIONS)
        if not translation_tei.kept(entry, folder):
            return {"get": translation_tei.address(entry), "to": f"{TRANSLATIONS}/{entry.file}.xml", "name": entry.name()}
        yield {"say": "Looking in the translation…"}
        had = self._finders.get(entry.file)
        if had is None or had[0] != reading.library.stamp:
            if entry.file not in text.lined:
                its = translation_tei.get(entry, folder)
                yield
                text.lined[entry.file] = translations.Lined(text.numbering, its, entry.levels, entry.numbers)
                yield
            finder = yield from Finder.making(text.lined[entry.file], quote.lang)
            self._finders = {entry.file: (reading.library.stamp, finder)}       # (a long text's is large: only the last)
        finder = self._finders[entry.file][1]
        yield
        its = finder.shown(((first + i, a), (first + j, b)), quote.cite, text.lemmas, reading.lex.part(quote.lang).gloss)
        return {**out, "name": entry.name(), "said": its.said, "blocks": its.blocks, "marked": its.marked}

    def _word(self, info: dict, lang: str) -> dict:
        lemma = info["lemma"] or info["form"]
        return {"form": info["form"], "lemma": "" if lemma == info["form"] else lemma,
                "gloss": info["name"] or short_gloss(self.reading.lex.gloss(lemma), 60),
                "parse": describe_morph(info["pos"], info["feats"], lang) if info["pos"] not in ("", "X") else ""}

    # ------------------------------------------------------------ those that were translated
    def my_sentences(self) -> list[dict]:
        """The sentences somebody has translated, the latest first."""
        return [{"id": m.id, "text": m.quote.line, "lang": m.quote.lang, "mine": m.mine, "source": f"{m.quote.source} {m.quote.cite}".rstrip(),
                 "when": on_day(m.changed)} for m in self._mine.all()]

    def open_sentence(self, number: int) -> dict:
        """Show one of those."""
        its = next(m for m in self._mine.all() if m.id == number)
        if self._quote is not None and self._quote.text != its.quote.text:
            self._past = [*self._past, self._quote][-PAST:]
        self._quote = its.quote
        return self._shown()

    def forget_sentence(self, number: int) -> list[dict]:
        """Delete what somebody had made of one."""
        self._mine.remove(number)
        return self.my_sentences()
