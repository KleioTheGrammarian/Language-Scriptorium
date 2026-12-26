"""The phone's exercises on the forms of words: name this form, give the form, fill in the table (core/form_drill.py, as on a
computer). A round's first question is asked as soon as it's been thought up, and the others are while somebody answers."""
from __future__ import annotations

from collections.abc import Generator

from scriptorium.core.form_drill import (ALLOWED, DECK, DRILLS, GIVE, NAME, RIGHT, TABLE, TITLES, TOPICS, Maker, Misses, Question,
                                         Round, check, filled_in, given, here_said, in_a_table, its_table, kind_of, named,
                                         names_of, rows_of, sides, to_ask, turned_round, words_known)
from scriptorium.forms.model import MOOD, Paradigm, Table
from scriptorium.forms.words import Forms
from scriptorium.grammar.links import BOOK_SHORT
from scriptorium.lang.first_forms import GRAMMAR
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES
from scriptorium.phone.cards import Cards
from scriptorium.texts import sentences
from scriptorium.turns import TURNS

FEW = 60                        # with fewer words than this, the commonest are asked about too


class FormQuestions:
    """A round of them. `sentences` is the list of sentences of the phone's texts."""

    def __init__(self, cards: Cards, its_sentences: sentences.Sentences):
        self.cards, self.sentences = cards, its_sentences
        self._forms: Forms | None = None
        self.round: Round | None = None
        self._thinking = None                           # what thinks up the questions of the round,
        self._job = None                                # and what goes on with that in between
        self._here: list[str] = []                      # what the form is in its sentence, and that sentence with where it's from
        self._sentence = ("", "")
        self._answered: Question | None = None

    @property
    def forms_there(self) -> Forms:
        """What makes the forms, with the dictionaries that are there now."""
        if self._forms is None or self._forms.lexicon is not self.cards.lex:
            self._forms = Forms(self.cards.lex)
        return self._forms

    # ------------------------------------------------------------ what to practise
    def sentences_there(self) -> dict:
        """How far the phone is with going through its texts for whole sentences."""
        its = self.sentences
        return {"busy": its.busy, "done": its.done, "of": its.total, "version": its.version, "trouble": its.error}

    def forms_choices(self, lang: str = "") -> dict:
        """What there is to practise, and what was chosen the last time."""
        store = self.cards.store
        self.sentences.bring_up_to_date(self.cards.library.stamp)
        langs = store.languages()
        lang = next((x for x in (lang, store.setting("forms_lang")) if x in langs), langs[0])
        drill, chosen = store.setting("forms_drill"), store.setting("forms_topics").split(",")
        return {"lang": lang, "langs": {x: LANG_NAMES[x] for x in langs}, "drill": drill if drill in DRILLS else NAME,
                "drills": DRILLS, "topics": {t: names[lang] for t, names in TOPICS.items()},
                "chosen": [t for t in TOPICS if t in chosen], "accents": store.setting("type_accents") == "1",
                "greek": LANGUAGES[lang].beta_code, "there": self.forms_there.available(lang)}

    def begin_forms(self, lang: str, drill: str, topics: list[str], accents: bool = False) -> Generator:
        """Begin a round of new questions, in small steps: the first one."""
        store = self.cards.store
        for key, value in (("forms_lang", lang), ("forms_drill", drill), ("forms_topics", ",".join(t for t in TOPICS if t in topics)),
                           ("type_accents", int(accents))):
            if store.setting(key) != str(value):
                store.set_setting(key, value)
        self.stop_forms()
        misses = Misses(store)
        self.round = its = Round(drill, misses)
        yield
        vocab = sentences.snapshot(self.cards.vocab)
        yield
        known = words_known(store, vocab, lang)
        self._few = len(known)
        maker = Maker(self.forms_there, vocab, lang, frozenset(topics), known, misses.of(lang, drill), self.sentences.path,
                      stopped=lambda: self.round is not its)
        if drill == NAME:
            yield from maker.looking_through()
        self._thinking = maker.thinking(drill)
        return (yield from self._wait())

    def stop_forms(self) -> None:
        """Somebody has left, or begins anew: nothing more is thought up."""
        self.round = self._thinking = self._answered = None

    def _wait(self) -> Generator:
        """The next question, thought up now if it hasn't been. The others follow by themselves."""
        its = self.round
        while its.waiting:
            self._think()
            yield
        if not its.all_in and (self._job is None or self._job.ended):
            self._job = TURNS.begin(self._go_on(its), "forms")
        return self._asked()

    def _go_on(self, its: Round) -> Generator:
        while self.round is its and not its.all_in:
            self._think()
            yield 0.05                                  # (whatever somebody taps comes first)

    def _think(self) -> None:
        for q in self._thinking:
            if q is not None:
                self.round.add(q)
            return
        self.round.add(None)                            # (there are no more)

    # ------------------------------------------------------------ a question
    def _about(self) -> dict:
        its = self.round
        return {"done": its.done, "of": its.there if its.all_in else its.size}

    def _asked(self) -> dict:
        """What's asked now, or how the round went."""
        its, q = self.round, self.round.question
        self._answered, self._here, self._sentence = None, [], ("", "")
        if q is None:
            return {**self._about(), "over": True, "first": its.first, "tables": its.drill == TABLE,
                    "missed": [m.in_short() for m in its.missed]}
        p = q.paradigm
        out = {**self._about(), "drill": q.drill, "lang": p.lang, "lemma": p.lemma, "gloss": self.cards.lex.gloss(p.lemma),
               "again": any(m is q for m in its.missed), "before": q.before, "few": self._few < FEW, "none": not self._few}
        if q.drill == NAME:
            moods = q.moods()
            out |= {"form": q.form, "sentence": self._shown(q), "mood": MOOD if moods else None,
                    "rows": {m: self._rows(q, m) for m in ("", *moods)}}
        elif q.drill == GIVE:
            out |= {"wanted": q.wanted()}
        else:
            asked = set(to_ask(p, q.table))
            out |= {"table": {"title": q.table.title, "head": q.table.head, "rows": [
                [name, [{"tag": t, "form": "" if t in asked else p.form(t or "") or "—", "ask": t in asked} for t in cells]]
                for name, cells in rows_of(p, q.table) if any(t in asked for t in cells)]}}
        return out

    @staticmethod
    def _rows(q: Question, mood: str) -> list[dict]:
        return [{"slot": r.slot, "title": TITLES[r.slot], "its": names_of(r)} for r in q.rows(mood)]

    def _shown(self, q: Question) -> dict | None:
        """The sentence that a form to be named is from."""
        quote = sentences.as_quote(q.found, self.cards.library) if q.found and q.listed else None
        if quote is None:
            return None
        where = sentences.form_in(q.found, quote, self.cards.vocab, q.listed)
        self._here = here_said(q, where.feats if where else "")
        source = f"{quote.source} {quote.cite}".rstrip()
        self._sentence = quote.line, source
        text = quote.text if quote.verse else quote.text.replace("\n", " ")
        return {"text": text, "start": where.start if where else 0, "end": where.end if where else 0, "source": source,
                "urn": quote.urn, "seq": where.seq if where else q.found.start[0]}

    # ------------------------------------------------------------ an answer
    def say_form(self, answer: dict | str) -> dict:
        """Check an answer: {which letter of a tag: what was chosen}, what was typed, or {a cell of the table: what was typed there}.
        With nothing in it, it's just shown what's right."""
        q, store = self.round.question, self.cards.store
        p, accents, out = q.paradigm, store.setting("type_accents") == "1", {}
        if q.drill == NAME:
            chosen = {int(k): x for k, x in answer.items()} if answer else {}
            rows = q.rows(chosen.get(MOOD, ""))
            answered = all(r.slot in chosen for r in rows) and (not q.moods() or len(rows) > 1)
            marked, its = named(q, chosen, answered, self._here), q.nearest(chosen)
            out = {"right_is": {r.slot: its[r.slot] for r in q.rows(its[MOOD] if q.moods() else "")}, "mood": its[MOOD]}
            table, lit = its_table(q, chosen)
        elif q.drill == GIVE:
            verdict = check(self.forms_there, p, q.tag, answer or "", accents)
            marked, out = given(q, verdict), {"how": verdict.how}
            table, lit = its_table(q, {})
        else:
            answer = answer or {}
            verdicts = {t: check(self.forms_there, p, t, answer.get(t, ""), accents) for t in to_ask(p, q.table)}
            marked = filled_in(verdicts.values(), any(x.strip() for x in answer.values()))
            out = {"cells": {t: {"how": v.how, "form": p.form(t) if v.how != RIGHT or v.said == ALLOWED else ""}
                             for t, v in verdicts.items()}}
            table, lit = None, set()
        self.round.answer(marked.right)
        self._answered = q
        return {**self._about(), **out, "right": marked.right, "heading": marked.heading, "said": marked.said, "kind": kind_of(p),
                "table": self._table(p, table, lit) if table else None, "card": q.drill != TABLE,
                "section": f"{BOOK_SHORT[GRAMMAR[p.lang]]} {p.section}" if p.section else ""}

    @staticmethod
    def _table(p: Paradigm, table: Table, lit: set[str]) -> dict:
        return {"title": table.title, "head": table.head, "rows": [
            [name, [[in_a_table(p.forms.get(t or "", ())), t in lit] for t in cells]] for name, cells in rows_of(p, table)]}

    def next_form(self) -> Generator:
        """Go on to the next question, in small steps, as it may still have to be thought up."""
        self.round.next()
        return (yield from self._wait())

    def card_of_form(self, both: bool = False) -> dict:
        """Make a card of the form that was just asked. both: also one that asks for the form."""
        q, store = self._answered, self.cards.store
        p = q.paradigm
        form, said = q.form or p.form(q.tag), (self._here or q.said()) if q.drill == NAME else [q.wanted()]
        gloss, deck = self.cards.lex.gloss(p.lemma), store.setting("forms_deck") or DECK
        store.add(*sides(form, p.lemma, said, gloss, *self._sentence), deck, kind="form")
        if both:
            store.add(*turned_round(form, p.lemma, said, gloss), deck, kind="form")
        return {"deck": deck, "cards": 2 if both else 1}
