"""How the phone's pages ask Python for something: by a name, with plain things (text, numbers, lists) going in and coming
out. What crosses from JavaScript is always JSON text, so nothing of the one is left behind in the other."""
from __future__ import annotations

import json
import os
from collections.abc import Callable, Generator

from scriptorium.phone.both import Both
from scriptorium.phone.by_itself import ByItself
from scriptorium.phone.cards import Cards
from scriptorium.phone.catalogue import Catalogue
from scriptorium.phone.form_questions import FormQuestions
from scriptorium.phone.graphs import Graphs
from scriptorium.phone.notes import Notes
from scriptorium.phone.practice import Letters, Weeks
from scriptorium.phone.reading import Reading
from scriptorium.phone.reading_sentences import ReadingSentences
from scriptorium.phone.scanning import Scanning
from scriptorium.phone.searching import Searching
from scriptorium.phone.together import Together
from scriptorium.phone.uses import Uses
from scriptorium.phone.words import Words
from scriptorium.phone.writing import Writing
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import Library
from scriptorium.texts.sentences import Sentences
from scriptorium.turns import TURNS
from scriptorium.version import VERSION

# what can be asked about cards: each is a method of Cards
CARDS = ("today", "next", "answer", "undo", "check", "decks", "starters", "begin", "due", "pause", "rename", "delete_deck",
         "find", "card", "save", "offer", "forget", "turn", "reset", "delete", "settings", "set", "ways", "catch_up", "statistics",
         "copies", "copy", "look_into", "go_back", "daily_copy", "ahead", "pop_ups", "popped", "in_a_sentence")

# and about texts, of Reading
TEXTS = ("shelf", "take_in", "remove", "known", "page", "stay", "colors", "word", "add_word", "headwords", "choose", "forms",
         "choose_form", "mark", "change_mark", "unmark", "quote", "saved", "forget_saved", "place_of", "contents", "go", "find_in",
         "leave", "finish", "translation", "pick_translation")

# about all the texts there are, of Catalogue; about those the phone reads by itself, of ByItself; and about words in them
LIBRARY = ("authors", "browse", "bands", "text", "recommended", "hide", "bring_back", "sets", "to_learn",
           "learn")
READING = ("where", "read_in", "look_at", "own", "keep_own", "read_own", "unread", "forget_own")
SEARCH = ("can_ask", "search", "places")
USES = ("family", "used", "rare")                        # (of Uses)
# and about keeping in step with a computer, of Together
TOGETHER = ("step_state", "step_name", "step_look", "step_begin", "step_off", "step_round", "step_file", "step_bring", "step_kept",
            "step_forget")

# the exercises: the letters (of Letters)
LETTERS = ("letters", "quiz_letters", "say_letter", "next_letter")
# and the first weeks (of Weeks)
WEEKS = ("exercises", "first_weeks", "tick_step")
# and forms (of FormQuestions)
FORMS = ("sentences_there", "forms_choices", "begin_forms", "say_form", "next_form", "card_of_form", "stop_forms")

# and sentences to read (of ReadingSentences)
SENTENCES = ("sentences_choices", "choose_sentences", "sentences_on", "next_sentence", "sentence_before", "sentence_now",
             "sentence_place", "keep_sentence", "compare_sentence", "my_sentences", "forget_sentence")

# and verse to scan (of Scanning)
SCANSION = ("scan_choices", "begin_scan", "say_scan", "next_scan", "scan_place", "stop_scan")

# and the two languages together (of Both)
BOTH = ("both", "begin_pairs", "match_pair", "cards_of_pairs", "a_verse", "compare_verse", "half_known", "learn_half", "beside",
        "models", "bible", "bible_word", "lookalikes")

# and in writing (of Writing)
WRITING = ("writing_choices", "begin_writing", "next_writing", "say_writing")

# your notes (of Notes), and the graphs of them (of Graphs)
NOTES = ("notes_in", "find_notes", "note_tags", "note_folders", "note", "note_text", "note_save", "note_tick", "note_shown", "note_make",
         "note_missing", "folder_make", "note_rename", "note_move", "note_delete", "note_trash", "note_restore", "empty_notes_trash",
         "notes_copy", "notes_bring", "note_line", "note_format", "note_links", "word_in_note")
GRAPHS = ("graph", "graph_words", "graph_add", "graph_write", "graph_carried", "graph_follow", "graph_move", "graph_connect", "graph_delete",
          "graph_undo", "note_on_graph")


class Phone:
    """All that the pages can ask for, over the files in a folder."""

    def __init__(self, folder: str):
        self.folder = folder
        lex = Lexicon(os.path.join(folder, "lexicon.db"))
        library = Library(os.path.join(folder, "library.db"))
        self.sentences = Sentences(folder, library.path)
        self.words, self.cards = Words(lex), Cards(folder, lex, library, self.sentences)
        self.reading = Reading(folder, library, self.cards, lex)
        self.catalogue = Catalogue(folder, self.reading)
        self.by_itself, self.searching = ByItself(folder, self.catalogue), Searching(self.reading, self.words)
        self.notes = Notes(folder, self.catalogue)
        self.graphs = Graphs(self.notes)
        self.uses, self.together = Uses(folder, self.reading), Together(folder, self.reading, self.notes)
        self.letters, self.forms = Letters(self.cards), FormQuestions(self.cards, self.sentences)
        self.reading_sentences = ReadingSentences(self.reading, self.sentences)
        self.weeks, self.writing = Weeks(self.reading), Writing(self.cards)
        self.scanning, self.both = Scanning(self.reading), Both(self.reading, self.forms)
        self._later, self._said = 0, []                 # answers that take a while: how many there were, and those that are ready
        self.questions: dict[str, Callable] = {
            "start": self.start,
            "came": self.came,
            "catalogue_came": self.catalogue_came,
            "typed": self.words.typed,
            "english": self.words.english,
            "entry": self.words.entry,
        } | {name: getattr(self.cards, name) for name in CARDS} | {name: getattr(self.reading, name) for name in TEXTS} | {
            name: getattr(whose, name) for whose, names in (
                (self.catalogue, LIBRARY), (self.by_itself, READING), (self.searching, SEARCH), (self.uses, USES),
                (self.together, TOGETHER), (self.letters, LETTERS),
                (self.forms, FORMS), (self.reading_sentences, SENTENCES),
                (self.scanning, SCANSION), (self.both, BOTH), (self.weeks, WEEKS),
                (self.writing, WRITING), (self.notes, NOTES), (self.graphs, GRAPHS))
            for name in names}

    def start(self) -> dict:
        """What the pages need to know at the beginning."""
        return {"version": VERSION, "here": self.words.here()}

    def came(self, lang: str) -> dict:
        """A dictionary of a language has come, or gone: open them again. lang: "both" for the words of both."""
        if lang == "both":
            self.words.lex.reload_across()
            return self.start()
        self.words.came(lang)
        self.cards.dictionaries_changed()
        self.by_itself.tables_changed()
        self.notes.dictionaries_changed()
        return self.start()

    def catalogue_came(self, lang: str) -> None:
        """The list of a language's texts has come, or a newer one, or it's gone."""
        self.catalogue.catalogue_came(lang)
        self.by_itself.tables_changed()
        self.notes.dictionaries_changed()

    def ask(self, what: str, its: str = "{}") -> str:
        """Answer a question, given its name and what it's about, by name: ask("entry", '{"word": "μῆνις"}'). One that's
        answered in small steps gets {"later": its number}, and said() has the answer when it's there, and before that what's been
        found so far, if it's one that tells."""
        answer = self.questions[what](**json.loads(its))
        if isinstance(answer, Generator):
            self._later += 1
            n = self._later
            TURNS.begin(answer, what, lambda its: self._said.append({"n": n, "sofar": its}), lambda job: self._said.append(
                {"n": n, "ok": job.answer} if job.error is None else {"n": n, "no": f"{type(job.error).__name__}: {job.error}"}))
            answer = {"later": n}
        return json.dumps(answer, ensure_ascii=False)

    def said(self) -> str:
        """The answers that have come since it was asked last."""
        its, self._said = self._said, []
        return json.dumps(its, ensure_ascii=False)

    def go_on(self) -> float | None:
        """Do a little of what's to be done beside the questions. In how many seconds to ask again: turns.Turns.go_on()."""
        return TURNS.go_on()
