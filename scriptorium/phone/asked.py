"""How the phone's pages ask Python for something: by a name, with plain things (text, numbers, lists) going in and coming
out. What crosses from JavaScript is always JSON text, so nothing of the one is left behind in the other."""
from __future__ import annotations

import json
import os
from collections.abc import Callable

from scriptorium.phone.words import Words
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.turns import TURNS
from scriptorium.version import VERSION


class Phone:
    """All that the pages can ask for, over the files in a folder."""

    def __init__(self, folder: str):
        self.folder = folder
        self.words = Words(Lexicon(os.path.join(folder, "lexicon.db")))
        self.questions: dict[str, Callable] = {
            "start": self.start,
            "came": self.came,
            "typed": self.words.typed,
            "english": self.words.english,
            "entry": self.words.entry,
        }

    def start(self) -> dict:
        """What the pages need to know at the beginning."""
        return {"version": VERSION, "here": self.words.here()}

    def came(self, lang: str) -> dict:
        """A dictionary of a language has come, or gone: open them again."""
        self.words.came(lang)
        return self.start()

    def ask(self, what: str, its: str = "{}") -> str:
        """Answer a question, given its name and what it's about, by name: ask("entry", '{"word": "μῆνις"}')."""
        return json.dumps(self.questions[what](**json.loads(its)), ensure_ascii=False)

    def go_on(self) -> float | None:
        """Do a little of what's to be done beside the questions. In how many seconds to ask again: turns.Turns.go_on()."""
        return TURNS.go_on()
