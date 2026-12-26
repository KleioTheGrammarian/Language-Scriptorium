"""The phone's exercises that need little: the letters, with a quiz, and the first weeks of a language. The others have modules of their
own (form_questions.py, reading_sentences.py, scanning.py, both.py). They're the computer's exercises, with the same rounds."""
from __future__ import annotations

from scriptorium.core.first_weeks import LETTERS, FirstWeeks
from scriptorium.lang.languages import LANG_NAMES
from scriptorium.phone.cards import Cards
from scriptorium.speech.letters import ALPHABETS, Letter, Quiz


def _letter(its: Letter) -> dict:
    return {**its._asdict(), "trap": ""}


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
