"""The phone's exercise in writing: change a sentence, join two, or translate one (production/exercises.py, as on a computer's
Production tab). An answer is compared with the ones given, and never called wrong: there's often more than one way to say a
thing."""
from __future__ import annotations

import json

from scriptorium.grammar.links import BOOK_SHORT
from scriptorium.lang.first_forms import GRAMMAR
from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES
from scriptorium.phone.cards import Cards
from scriptorium.production.exercises import KINDS, LEVELS, Exercise, choose, compare, exercises
from scriptorium.texts.looking_up import to_greek


class Writing:
    """The exercises, one after another."""

    def __init__(self, cards: Cards):
        self.cards = cards
        self.now: Exercise | None = None
        self.lang = ""

    def _done(self) -> dict[str, list[str]]:
        try:
            its = json.loads(self.cards.store.setting("exercises_done") or "{}")
        except ValueError:
            its = {}
        return its if isinstance(its, dict) else {}

    def _wanted(self) -> tuple[set[str], int]:
        """(the kinds asked for, none for all; the level, 0 for any)"""
        store = self.cards.store
        level = store.setting("exercise_level")
        return ({k for k in store.setting("exercise_kinds").split(",") if k in KINDS},
                int(level) if level.isdigit() and int(level) in LEVELS else 0)

    def writing_choices(self, lang: str = "") -> dict:
        """What there is to choose from, and how many of those are done."""
        store = self.cards.store
        langs = store.languages()
        lang = next((x for x in (lang, store.setting("production_lang")) if x in langs), langs[0])
        if lang != store.setting("production_lang"):
            store.set_setting("production_lang", lang)
        kinds, level = self._wanted()
        done = set(self._done().get(lang, ()))
        return {"lang": lang, "langs": {x: LANG_NAMES[x] for x in langs}, "kinds": KINDS, "levels": LEVELS,
                "chosen": [k for k in KINDS if k in kinds], "level": level, "all": [[x.kind, x.level, x.id in done] for x in exercises(lang)]}

    def begin_writing(self, lang: str, kinds: list[str], level: int) -> dict:
        """The first one of these kinds and this level."""
        store = self.cards.store
        wanted = ",".join(k for k in KINDS if k in kinds) if len(kinds) < len(KINDS) else ""
        for key, value in (("production_lang", lang), ("exercise_kinds", wanted), ("exercise_level", str(level))):
            if store.setting(key) != value:
                store.set_setting(key, value)
        self.lang, self.now = lang, None
        return self.next_writing()

    def next_writing(self) -> dict:
        """Go on to another one."""
        kinds, level = self._wanted()
        its, done = exercises(self.lang), set(self._done().get(self.lang, ()))
        self.now = x = choose(its, kinds, level, done, self.now.id if self.now else "")
        those = [e for e in its if (not kinds or e.kind in kinds) and level in (0, e.level)]
        about = {"done": sum(e.id in done for e in those), "of": len(those), "lang": self.lang}
        return {**about, "none": True} if x is None else {
            **about, "what": KINDS[x.kind] if x.task else f"{KINDS[x.kind]} into {LANG_NAMES[self.lang]}", "level": LEVELS[x.level],
            "section": f"{BOOK_SHORT[GRAMMAR[self.lang]]} {x.ref}", "task": x.task, "given": x.given, "words": x.words,
            "english": x.kind == "t", "greek": LANGUAGES[self.lang].beta_code}

    def say_writing(self, typed: str) -> dict:
        """The model answer beside what somebody has written: whether it's one of those given, and where it's different. With
        nothing written it's just shown."""
        x, typed = self.now, nfc(typed.strip())
        typed = to_greek(typed) if LANGUAGES[self.lang].beta_code else typed
        its = self._done()
        if x.id not in its.get(self.lang, ()):
            self.cards.store.set_setting("exercises_done", json.dumps({**its, self.lang: [*its.get(self.lang, ()), x.id]}))
        found = compare(typed, x, self.lang) if typed else None
        n = found.n if found else 0
        return {"typed": typed, "same": bool(found and found.same), "moved": bool(found and found.moved), "answer": x.answers[n],
                "missing": found.missing if found else [], "accents": found.accents if found else [],
                "others": [a for k, a in enumerate(x.answers) if k != n], "right": bool(found and found.same)}
