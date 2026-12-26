"""The phone's exercises that need little: the letters, with a quiz, and the first weeks of a language. The others have
modules of their own (form_questions.py, reading_sentences.py, scanning.py, both.py). They're the computer's exercises, with
the same rounds."""
from __future__ import annotations

from collections.abc import Generator, Iterator

from scriptorium.core.first_weeks import DECKS, LEARNER, LETTERS, NAMES, FirstWeeks, deck_on, first_text, said
from scriptorium.core.form_drill import Round
from scriptorium.core.reading import ReadingLog
from scriptorium.lang.first_forms import FIRST_FORMS
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES, lang_of_urn
from scriptorium.phone.cards import Cards
from scriptorium.phone.reading import Reading
from scriptorium.speech.letters import ALPHABETS, Letter, Quiz
from scriptorium.texts.finished import Finished
from scriptorium.turns import TURNS, Job


def _letter(its: Letter) -> dict:
    return {**its._asdict(), "trap": ""}


class Rounds:
    """A round of questions (core/form_drill.py: Round) that take a while to think up. The first is asked as soon as it's
    there, and the others are thought up while somebody answers. What's made of this says with _asked() what the page is told
    of a question."""
    WHAT = "practice"                                   # what thinking them up is called in turns.TURNS

    def __init__(self):
        self.round: Round | None = None
        self._thinking: Iterator | None = None          # what thinks up the questions of the round,
        self._job: Job | None = None                    # and what goes on with that in between

    def begin(self, its: Round, thinking: Iterator) -> Generator:
        """Begin this round: the first question, in small steps. thinking: its questions, with None now and then."""
        self.stop()
        self.round, self._thinking = its, thinking
        return self._wait()

    def go_on(self) -> Generator:
        """The next question, once one has been answered, or how the round went."""
        self.round.next()
        return self._wait()

    def stop(self) -> None:
        """Somebody has left, or begins anew: nothing more is thought up."""
        self.round = self._thinking = None

    def about(self) -> dict:
        """How far the round is."""
        its = self.round
        return {"done": its.done, "of": its.there if its.all_in else its.size}

    def _asked(self) -> dict:
        raise NotImplementedError

    def _wait(self) -> Generator:
        """The question that's asked now, thought up if it hasn't been. The others follow by themselves."""
        its = self.round
        while its.waiting:
            self._think()
            yield
        if not its.all_in and (self._job is None or self._job.ended):
            self._job = TURNS.begin(self._think_on(its), self.WHAT)
        return self._asked()

    def _think_on(self, its: Round) -> Generator:
        while self.round is its and not its.all_in:
            self._think()
            yield 0.05                                  # (whatever somebody taps comes first)

    def _think(self) -> None:
        for q in self._thinking:
            if q is not None:
                self.round.add(q)
            return
        self.round.add(None)                            # (there are no more)


class Weeks:
    """The first weeks of a language, in five steps, and which of the exercises there's somebody for."""

    def __init__(self, reading: Reading):
        self.reading, self.cards = reading, reading.cards

    def exercises(self) -> dict:
        """Whether to show those that aren't for everybody: the first weeks, and Greek and Latin together."""
        store = self.cards.store
        return {"weeks": FirstWeeks(store).shown(self.cards.vocab), "both": set(LANGUAGES) <= set(store.languages())}

    def first_weeks(self, lang: str = "") -> dict:
        """The steps of a language, how far somebody is, and what each has to be done with."""
        store, vocab, library = self.cards.store, self.cards.vocab, self.reading.library
        its = FirstWeeks(store)
        if store.setting("first_weeks") == "":          # (it's been seen now, so it doesn't go away by itself)
            its.show(True)
        langs = [x for x in store.languages() if x in FIRST_FORMS] or list(FIRST_FORMS)
        chosen, kept = lang, store.setting("first_weeks_lang")
        lang = next((x for x in (chosen, kept) if x in langs), "") or next(
            (x for x in langs if vocab.words_known(x) < LEARNER), langs[0])
        if chosen and lang != kept:
            store.set_setting("first_weeks_lang", lang)
        urn, title = first_text(lang)
        steps = its.steps(lang, vocab, ReadingLog(store).texts() | Finished(store).texts())
        return {"lang": lang, "name": LANG_NAMES[lang], "langs": {x: LANG_NAMES[x] for x in langs},
                "steps": [{**s._asdict(), "name": said(NAMES[s.key], lang)} for s in steps],
                "tables": [t._asdict() for t in FIRST_FORMS[lang]], "deck": {"name": DECKS[lang], "on": deck_on(store, lang)},
                "text": {"urn": urn, "title": title, "here": library.work(urn) is not None},
                "texts": any(lang_of_urn(w["urn"]) == lang for w in library.works())}

    def tick_step(self, lang: str, step: str, on: bool) -> None:
        """Somebody can do a step already, or can't after all."""
        FirstWeeks(self.cards.store).tick(lang, step, on)


class Letters:
    """The letters of a language, and a quiz on them."""

    def __init__(self, cards: Cards):
        self.cards = cards
        self.quiz: Quiz | None = None
        self._lang = ""

    def letters(self, lang: str = "") -> dict:
        """The letters of a language, by groups, and which languages there are."""
        store = self.cards.store
        langs = [x for x in store.languages() if x in ALPHABETS] or list(ALPHABETS)
        kept = store.setting("letters_lang")
        lang = next((x for x in (lang, kept) if x in langs), langs[0])
        if lang != kept:
            store.set_setting("letters_lang", lang)
        its = ALPHABETS[lang]
        return {"lang": lang, "langs": {x: LANG_NAMES[x] for x in langs}, "about": its.about, "often": its.often, "groups": [
            {"key": g.key, "name": g.name, "about": g.about, "quiz": g.quiz, "letters": [_letter(x) for x in g.letters]}
            for g in its.groups]}

    def quiz_letters(self, lang: str, group: str) -> dict:
        """Ask a group's letters, one after another."""
        self._lang, self.quiz = lang, Quiz(next(g for g in ALPHABETS[lang].groups if g.key == group))
        return self._asked()

    def say_letter(self, choice: str) -> dict:
        """Answer: what's right."""
        self.quiz.say(choice)
        return self._asked()

    def next_letter(self) -> dict:
        """Go on to the next one. At the end the letters to learn first are done, for the first weeks."""
        self.quiz.next()
        if self.quiz.letter is None and self.quiz.group.key == ALPHABETS[self._lang].first:
            FirstWeeks(self.cards.store).tick(self._lang, LETTERS)
        return self._asked()

    def _asked(self) -> dict:
        quiz, group = self.quiz, self.quiz.group
        others = [g for g in ALPHABETS[self._lang].groups if g.quiz]
        k = next(i for i, g in enumerate(others) if g.key == group.key) + 1
        return {"lang": self._lang, "group": group.key, "name": group.name, "marks": group.key == "marks",
                "of": len(group.letters), "done": len(group.letters) - len(quiz.left), "first": quiz.first,
                "letter": _letter(quiz.letter) if quiz.letter else None, "choices": quiz.choices, "answer": quiz.answer,
                "next": {"key": others[k].key, "name": others[k].name} if k < len(others) else None}
