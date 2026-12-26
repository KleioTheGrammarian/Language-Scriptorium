"""The phone's exercises (scriptorium/phone: practice.py, form_questions.py and those after them), asked as its pages do.

Run with:  python -m unittest tests.test_phone_practice -v
"""
import json
import os
import shutil
import tempfile
import time
import unittest

from scriptorium.core.first_weeks import LETTERS, FirstWeeks
from scriptorium.core.vocab import lemma_unit
from scriptorium.forms.model import MOOD
from scriptorium.lang.languages import match_key
from scriptorium.phone.asked import Phone
from scriptorium.turns import TURNS
from tests.tables import make_forms
from tests.test_concordance import make_library
from tests.test_form_drill import TEXTS, WORDS


class PracticeTest(unittest.TestCase):
    texts, words = TEXTS, WORDS

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.made = os.path.join(tmp.name, "made")
        os.makedirs(cls.made)
        make_forms(cls.made)
        make_library(os.path.join(cls.made, "library.db"), cls.texts, [], cls.words)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.folder = os.path.join(tmp.name, "phone")
        shutil.copytree(self.made, self.folder)
        self.phone = Phone(self.folder)
        self.store = self.phone.cards.store
        self.addCleanup(self.phone.cards.close)
        self.addCleanup(self.phone.forms.stop_forms)

    def ask(self, what: str, **its):
        """Its answer, at once or in small steps."""
        answer = json.loads(self.phone.ask(what, json.dumps(its)))
        if not isinstance(answer, dict) or set(answer) != {"later"}:
            return answer
        said = []
        while not any(x["n"] == answer["later"] and "sofar" not in x for x in said):
            self.assertIsNotNone(TURNS.go_on(0), "it never answers")
            said += json.loads(self.phone.said())
        its = next(x for x in said if x["n"] == answer["later"] and "sofar" not in x)
        self.assertNotIn("no", its, its)
        return its["ok"]

    def know(self, *words):
        for word in words:
            card = self.store.add(word, "x", "Default")
            self.store.q("UPDATE cards SET state = 'review', interval = 60, difficulty = 5, reps = 3, word = ? WHERE id = ?",
                         (lemma_unit(match_key(word)), card))
        self.store.save()


class LettersTest(PracticeTest):
    def test_a_quiz_to_the_end(self):
        its = self.ask("letters", lang="grc")
        self.assertEqual((its["lang"], len(its["groups"][0]["letters"]), its["groups"][0]["letters"][0]["shown"]), ("grc", 24, "Α α"))
        self.assertEqual(self.store.setting("letters_lang"), "grc")
        q = self.ask("quiz_letters", lang="grc", group="alphabet")
        missed = q["letter"]["key"]
        n = 0
        while q["letter"]:
            self.assertEqual((q["answer"], q["of"]), ("", 24))
            right = q["letter"]["like"]
            q = self.ask("say_letter", choice=right if n else next(c for c in q["choices"] if c != right))
            n += 1
            q = self.ask("next_letter")
        self.assertEqual((n, q["first"], q["done"]), (25, 23, 24))
        self.assertTrue(missed and q["next"]["key"])
        self.assertIn(LETTERS, FirstWeeks(self.store).ticked("grc"))


class FormsTest(PracticeTest):
    def setUp(self):
        super().setUp()
        self.phone.sentences.bring_up_to_date()
        self.phone.sentences._thread.join(20)

    def begin(self, drill: str, lang: str = "grc", topics=(), **its) -> dict:
        return self.ask("begin_forms", lang=lang, drill=drill, topics=list(topics), **its)

    def test_what_there_is_to_choose(self):
        its = self.ask("forms_choices")
        self.assertEqual((its["lang"], its["drill"], its["chosen"], its["there"], its["greek"]), ("grc", "name", [], True, True))
        self.begin("give", "la", ["nouns3", "nouns"])
        its = self.ask("forms_choices")
        self.assertEqual((its["lang"], its["drill"], its["chosen"], its["greek"]), ("la", "give", ["nouns", "nouns3"], False))
        self.assertEqual(its["topics"]["nouns3"], "Nouns, 3rd to 5th declension")

    def test_naming_one_from_a_sentence(self):
        self.know("λόγος", "χώρα", "ὁ", "λύω")
        q = self.begin("name", topics=["nouns"])
        seen = {}
        while not q.get("over"):
            seen[q["form"]] = q
            its = self.phone.forms.round.question
            answer = {str(r["slot"]): next(iter(its.can_be))[r["slot"]] for r in q["rows"][""]}
            said = self.ask("say_form", answer=answer)
            self.assertTrue(said["right"], (q["form"], answer, said))
            self.assertEqual(said["right_is"], answer)
            q = self.ask("next_form")
        self.assertEqual((q["done"], q["first"], q["missed"]), (q["of"], q["of"], []))
        its = seen["χώρας"]
        self.assertEqual((its["lemma"], its["mood"]), ("χώρα", None))
        text = its["sentence"]
        self.assertEqual((text["text"][text["start"]:text["end"]], text["source"]), ("χώρας", "Plato, Republic 327a"))

    def test_a_verb_s_mood_comes_first(self):
        self.know("λόγος", "χώρα", "ὁ", "λύω")
        q = self.begin("name", topics=["present"])
        self.assertEqual((q["form"], q["mood"], [r["slot"] for r in q["rows"][""]]), ("λύει", MOOD, [MOOD]))
        self.assertGreater(len(q["rows"]["i"]), 3)
        said = self.ask("say_form", answer={str(MOOD): "n"})
        self.assertEqual((said["right"], said["mood"], said["heading"]), (False, "i", "Now you know."))
        self.assertIn("λύει", str([r for r in said["table"]["rows"] if any(lit for _, lit in r[1])]))
        self.assertEqual(self.ask("card_of_form", both=True), {"deck": "Forms", "cards": 2})
        self.assertEqual([tuple(r) for r in self.store.q("SELECT front, kind FROM cards WHERE deck = 'Forms'")][0], ("λύει", "form"))

    def test_giving_one(self):
        self.know("λόγος")
        q = self.begin("give", topics=["nouns"], accents=True)
        its = self.phone.forms.round.question
        form = its.paradigm.form(its.tag)
        self.assertIn(q["lemma"], (its.paradigm.lemma,))
        self.assertEqual(self.ask("say_form", answer=form + "ξξξ")["right"], False)
        n = self.phone.forms.round.size
        for _ in range(3 * n):
            q = self.ask("next_form")
            if q.get("over"):
                break
            its = self.phone.forms.round.question
            said = self.ask("say_form", answer=its.paradigm.form(its.tag))
            self.assertEqual((said["right"], said["how"]), (True, "right"))
        self.assertEqual((q["over"], q["first"], len(q["missed"])), (True, q["of"] - 1, 1))
        self.assertTrue(self.begin("give", topics=["nouns"])["before"], "what was missed comes first the next time")

    def test_filling_in_a_table(self):
        q = self.begin("table", "la", ["nouns"])
        its = self.phone.forms.round.question
        cells = [c for _, row in q["table"]["rows"] for c in row]
        asked = [c["tag"] for c in cells if c["ask"]]
        self.assertGreater(len(asked), 5)
        typed = {t: its.paradigm.form(t) for t in asked[1:]}
        said = self.ask("say_form", answer=typed)
        self.assertEqual((said["heading"], said["cells"][asked[0]]["form"], said["cells"][asked[1]]["how"], said["table"], said["card"]),
                         (f"{len(asked) - 1} of {len(asked)} right.", its.paradigm.form(asked[0]), "right", None, False))

    def test_nothing_is_thought_up_once_somebody_has_left(self):
        self.begin("give")
        self.ask("stop_forms")
        until = time.monotonic() + 5
        while TURNS.go_on(0) is not None:
            self.assertLess(time.monotonic(), until, "it goes on")
        self.assertIsNone(self.phone.forms.round)


if __name__ == "__main__":
    unittest.main()
