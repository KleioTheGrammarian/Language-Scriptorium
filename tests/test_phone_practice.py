"""The phone's exercises (scriptorium/phone: practice.py, form_questions.py and those after them), asked as its pages do.

Run with:  python -m unittest tests.test_phone_practice -v
"""
import json
import os
import shutil
import tempfile
import time
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.first_weeks import LETTERS, STEPS, FirstWeeks
from scriptorium.core.vocab import lemma_unit
from scriptorium.forms.model import MOOD
from scriptorium.lang.languages import match_key
from scriptorium.importing import translation_tei
from scriptorium.phone.asked import Phone
from scriptorium.texts import greek_and_latin, scansion_drill, sentences, translations
from scriptorium.turns import TURNS
from tests.tables import make_forms
from tests.test_concordance import make_library
from tests.test_form_drill import TEXTS, WORDS
from tests.test_scansion_drill import ILIAD, OVID
from tests.test_scansion_drill import TEXTS as VERSE
from tests.test_sentences import FIN, HOMER, PLATO

real = greek_and_latin.half_known


class PracticeTest(unittest.TestCase):
    texts, words, dictionaries = TEXTS, WORDS, True

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.made = os.path.join(tmp.name, "made")
        os.makedirs(cls.made)
        if cls.dictionaries:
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
        said, more = [], 0.0
        while not any(x["n"] == answer["later"] and "sofar" not in x for x in said):
            self.assertIsNotNone(more, "it never answers")
            time.sleep(min(more, 0.05))
            more = TURNS.go_on(0)
            said += json.loads(self.phone.said())
        its = next(x for x in said if x["n"] == answer["later"] and "sofar" not in x)
        self.assertNotIn("no", its, its)
        return its["ok"]

    def gone_through(self):
        """Wait till the sentences of the texts are known."""
        its = self.phone.sentences
        its.bring_up_to_date(self.phone.reading.library.stamp)
        until = time.monotonic() + 20
        while its.busy:
            self.assertLess(time.monotonic(), until, "it never ends")
            TURNS.go_on(0)
            time.sleep(0.01)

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
        self.gone_through()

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


class WritingTest(PracticeTest):
    def test_an_exercise(self):
        its = self.ask("writing_choices")
        self.assertEqual((its["lang"], its["chosen"], its["level"], len(its["all"]) > 100, any(x[2] for x in its["all"])), ("grc", [], 0, True, False))
        q = self.ask("begin_writing", lang="grc", kinds=["c"], level=1)
        self.assertEqual((q["what"], q["level"], q["section"], q["task"], q["given"], q["done"]), ("Change", "Simple", "Smyth 949", "Make it plural.", "ὁ παῖς τρέχει.", 0))
        said = self.ask("say_writing", typed="τρεχουσιν οι παιδες")
        self.assertEqual((said["same"], said["moved"], said["missing"], said["answer"]), (True, True, [], "οἱ παῖδες τρέχουσιν."))
        self.assertEqual(self.ask("writing_choices")["chosen"], ["c"])
        q = self.ask("next_writing")
        self.assertEqual((q["given"], q["done"]), ("ὁ ξένος καλός ἐστιν.", 1), "another comes, as that one's done")
        said = self.ask("say_writing", typed="οἱ ξένοι καλοί")
        self.assertEqual((said["same"], [said["answer"][a:b] for a, b in said["missing"]]), (False, ["εἰσιν"]))
        self.assertEqual(self.ask("say_writing", typed="")["typed"], "")

    def test_translating_into_latin(self):
        q = self.ask("begin_writing", lang="la", kinds=["t"], level=0)
        self.assertEqual((q["what"], q["english"], q["greek"], q["section"].split()[0] != ""), ("Translate into Latin", True, False, True))


class WeeksTest(PracticeTest):
    def test_the_five_steps(self):
        self.assertEqual(self.ask("exercises"), {"weeks": True, "both": True})
        its = self.ask("first_weeks")
        self.assertEqual((its["lang"], [s["key"] for s in its["steps"]], [s["done"] for s in its["steps"]]), ("grc", list(STEPS), [False] * 5))
        self.assertEqual((its["steps"][0]["name"], its["steps"][1]["want"], its["deck"], its["text"]["title"], its["texts"]),
                         ("The letters", 50, {"name": "Greek Top 1000", "on": False}, "the Gospel of John", True))
        self.ask("tick_step", lang="grc", step="letters", on=True)
        self.ask("begin", deck="Greek Top 1000")
        its = self.ask("first_weeks", lang="grc")
        self.assertEqual((its["steps"][0]["ticked"], its["steps"][0]["done"], its["deck"]["on"]), (True, True, True))
        self.assertEqual(self.ask("first_weeks", lang="la")["steps"][0]["name"], "The sounds")
        self.assertEqual(self.ask("first_weeks")["lang"], "la", "the language is remembered")

    def test_it_can_be_hidden_and_brought_back(self):
        self.assertEqual(self.ask("settings")["first_weeks"], 1)
        self.ask("set", name="first_weeks", value=0)
        self.assertFalse(self.ask("exercises")["weeks"])
        self.assertEqual(self.ask("set", name="first_weeks", value=1)["first_weeks"], 1)
        self.assertTrue(self.ask("exercises")["weeks"])


class BothTest(PracticeTest):
    """Greek and Latin together, with the file that comes with the program."""
    def test_pairs_and_cards_of_them(self):
        self.assertEqual(self.ask("both"), {"wanted": True, "here": True})
        its = self.ask("begin_pairs")
        self.assertEqual((len(its["greek"]), len(its["latin"]), its["over"]), (7, 7, False))
        pairs = {p.greek: p.latin for p in self.phone.both.round.pairs}
        a, b, *rest = pairs
        its = self.ask("match_pair", greek=a, latin=pairs[b])
        self.assertEqual((its["right"], its["wrong"]), (False, 1))
        for greek in pairs:
            its = self.ask("match_pair", greek=greek, latin=pairs[greek])
            self.assertTrue(its["right"])
        self.assertTrue(its["over"])
        self.assertEqual({p["greek"] for p in its["pairs"] if p["missed"]}, {a, b})
        self.assertEqual(self.ask("cards_of_pairs", front="grc"), {"made": 2, "deck": "Greek and Latin"})
        self.assertEqual(self.ask("cards_of_pairs", front="grc")["made"], 0, "they're there already")
        self.assertEqual(self.ask("begin_pairs", mine=True)["greek"][0]["done"], False)

    def test_a_verse(self):
        its = self.ask("a_verse", to="la", book="JOH")
        self.assertTrue(its["name"].startswith("John "))
        self.assertIn(["PSA", "Psalms"], its["books"])
        latin = self.phone.both.verse.latin
        got = self.ask("compare_verse", typed=latin.lower())
        self.assertEqual((got["right"], {how for *_, how in got["yours"][1]}), (got["of"], {"same"}))
        self.assertEqual(self.ask("compare_verse", typed="")["right"], 0)

    def test_words_half_known(self):
        with mock.patch.object(greek_and_latin, "half_known", lambda across, lang, level, folder: real(across, lang, level)):
            self.assertEqual(self.ask("half_known", lang="la")["total"], 0)
            self.know("πατήρ", "φιλοσοφία", "λόγος")
            its = self.ask("half_known", lang="la")
        self.assertIn(("pater", "πατήρ", "of one origin"), [(w["word"], w["by"], w["how"]) for w in its["words"]])
        self.assertEqual(self.ask("learn_half", lang="la", words=["pater", "nothing"]), {"made": 1, "deck": "Pre-read::Latin from Greek"})

    def test_forms_beside_each_other(self):
        its = self.ask("beside", greek="χώρα", latin="stella")
        self.assertEqual((its["words"], its["said"]), ({"grc": "χώρα", "la": "stella"}, ""))
        greek, latin = its["tables"][0]["sides"]
        self.assertEqual((greek["lemma"], latin["lemma"]), ("χώρα", "stella"))
        self.assertTrue(any(lit for _, row in greek["table"]["rows"] for _, lit in row))
        self.assertIn("verb", self.ask("beside", greek="λύω", latin="stella")["said"])
        self.assertEqual(self.ask("beside", greek="ζζζ", latin="stella")["said"], "There’s no table of the forms of ζζζ here.")

    def test_the_bible_and_the_texts(self):
        its = self.ask("bible", book="JOH", chapter="1")
        self.assertEqual((its["chapters"][-1], its["verses"][0]["cite"]), ("21", "1"))
        greek = its["verses"][0]["greek"]
        k = next(k for k, (_, word, _) in enumerate(greek) if word == "λόγος")
        said = self.ask("bible_word", book="JOH", chapter="1", verse=0, side=0, start=greek[k][2])
        self.assertIn("λόγος", said["said"])
        self.assertEqual(next(w for _, w, at in its["verses"][0]["latin"] if at == said["other"]).lower(), "verbum")
        models = self.ask("models")
        self.assertEqual([s["lang"] for s in models[0]["sides"]], ["la", "grc"])
        self.assertGreater(len(self.ask("lookalikes")), 20)


class ScansionTest(PracticeTest):
    texts, words, dictionaries = VERSE, {}, False

    def test_what_there_is_to_choose(self):
        its = self.ask("scan_choices")
        self.assertEqual((its["lang"], its["way"], its["there"], list(its["kinds"])), ("grc", "mark", True, ["hexameter", "pentameter", "iambic"]))
        self.ask("begin_scan", lang="la", way="feet", kinds=["pentameter"])
        its = self.ask("scan_choices")
        self.assertEqual((its["lang"], its["way"], its["chosen"], its["kinds"]["iambic"]), ("la", "feet", ["pentameter"], "Iambic senarius"))

    def test_a_round_of_marking(self):
        with mock.patch.object(scansion_drill, "SIZE", 3):
            q = self.ask("begin_scan", lang="grc", way="mark", kinds=[])
        self.assertEqual((q["done"], q["of"], q["metre"], q["source"].rpartition(".")[0]), (0, 3, "Dactylic hexameter", "Homer, Iliad 1"))
        self.assertEqual("".join(q["text"][a:b] for a, b, *_ in q["syllables"]), q["text"])
        n, asked = len(q["syllables"]), 0
        said = self.ask("say_scan", given=None)
        self.assertEqual((said["right"], said["heading"], said["explain"], len(said["whys"]), len(said["wrong"])),
                         (False, "How it scans:", [], n, n - said["lengths"].count("X")))
        self.assertEqual(self.ask("scan_place")["urn"], ILIAD)
        while not self.phone.scanning.round.all_in:
            TURNS.go_on(0)                              # (or the one that was missed comes straight back)
        while not (q := self.ask("next_scan")).get("over"):
            asked += 1
            line = self.phone.scanning.round.question
            right = ["" if k in line.either else s.length for k, s in enumerate(line.scansion.syllables)]
            if asked == 1:
                k = next(k for k, m in enumerate(right) if m)
                right[k] = "S" if right[k] == "L" else "L"
            said = self.ask("say_scan", given=right)
            self.assertEqual((said["right"], len(said["explain"])), (asked > 1, int(asked == 1)))
        self.assertEqual((asked, q["done"], q["of"], q["first"]), (4, 3, 3, 1))

    def test_choosing_the_feet(self):
        q = self.ask("begin_scan", lang="la", way="feet", kinds=["hexameter"])
        line = self.phone.scanning.round.question
        self.assertEqual(line.urn, OVID)
        self.assertEqual(q["feet"].count(None), len(line.feet))
        self.assertEqual(q["rest"] + sum(len(line.foot(i)) for i in range(len(q["feet"]))), len(q["syllables"]))
        feet = [line.foot(i) for i in line.feet]
        wrong = ["LL" if feet[0] == "LSS" else "LSS", *feet[1:]]
        said = self.ask("say_scan", given=wrong)
        self.assertEqual((said["heading"], said["wrong"], said["about"][:7]), ("1 foot wrong.", [0], "Foot 1 "))
        self.assertEqual(said["explain"], list(range(len(feet[0]))))

    def test_without_verse_in_it(self):
        q = self.ask("begin_scan", lang="grc", way="mark", kinds=["iambic"])
        self.assertEqual((q["over"], q["of"]), (True, 0))


class GapsTest(PracticeTest):
    """Cards asked for in a sentence, with their word missing."""
    def setUp(self):
        super().setUp()
        self.gone_through()
        self.know("λόγος", "ὁ", "λύω")
        self.card = self.store.q("SELECT id FROM cards WHERE front = 'λόγος'").fetchone()[0]
        self.store.q("UPDATE cards SET due = 1, back = 'word, speech' WHERE id = ?", (self.card,))
        self.store.save()

    def test_one_is_a_sentence_until_its_answered(self):
        self.assertIsNone(self.ask("next")["card"]["sentence"])
        its = self.ask("in_a_sentence", card=self.card, on=True)
        self.assertEqual((its["gap"], its["can_gap"]), (True, True))
        card = self.ask("next")["card"]
        its = card["sentence"]
        (a, b), *_ = its["spans"]
        self.assertIn("_____", its["asked"])
        self.assertEqual((its["whole"][a:b], its["means"]), (its["word"], "word, speech"))
        self.assertEqual(self.ask("next", keep=self.card)["card"]["sentence"], its, "it's still the same when you come back to it")
        self.assertGreaterEqual(self.ask("check", card=self.card, text=its["word"])["rating"], 7)
        self.assertLess(self.ask("check", card=self.card, text="χώρα")["rating"], 4)

    def test_a_pop_up_has_the_sentence_too(self):
        self.ask("in_a_sentence", card=self.card, on=True)
        front, back = self.ask("pop_ups").split("\x1e")[0].split("\x1f")[2:4]
        self.assertIn("_____", front)
        self.assertTrue(front.endswith("\n\nword, speech") and back.endswith("\nλόγος\nword, speech"), (front, back))

    def test_without_a_sentence_it_s_as_its_written(self):
        its = self.store.add("οὐδαμῶς", "in no way", "Default")
        self.ask("in_a_sentence", card=its, on=True)
        self.assertEqual((self.ask("card", card=its)["sentence"], self.ask("card", card=its)["looking"]), (None, False))


class SentencesTest(PracticeTest):
    dictionaries = False                                # (so that every headword is taken for one)
    texts = {PLATO: ("Plato", "Republic", [("327a", "p", "ὁ λόγος λέγει καλός. καὶ λόγον ἔχει ὁ Σωκράτης. ὁ θεὸς λόγον"),
                                           ("327b", "p", "ἔχει καλός. ὁ ἀνὴρ λόγον λέγει κακός.")]),
             HOMER: ("Homer", "Iliad", [("1.1", "l", "ὁ θεὸς ἄειδε"), ("1.2", "l", "λόγον καλός.")])}
    words = {"λόγον": ("λόγος", "NOUN"), "λέγει": ("λέγω", "VERB", FIN), "ἔχει": ("ἔχω", "VERB", FIN), "ὁ": ("ὁ", "DET"),
             "καὶ": ("καί", "CCONJ"), "Σωκράτης": ("Σωκράτης", "PROPN"), "ἄειδε": ("ἀείδω", "VERB", FIN)}
    english = translations.Translation(
        [translations.Block("p", "The word speaks well. And Socrates has a word."), translations.Block("p", "The god has one.")],
        [translations.Mark((("section", "327a"),), 0, 0), translations.Mark((("section", "327b"),), 1, 0)],
        {"publisher": "A Press", "licence": ""})

    def setUp(self):
        super().setUp()
        self.there = True
        entry = translations.Listed(PLATO, "greekLit", "tlg0059.tlg030.eng", "A. Translator", "1900")
        for p in (mock.patch.object(sentences.random, "shuffle", lambda its: its.sort(key=lambda f: (f.urn, -f.id))),
                  mock.patch.object(translations, "shared", lambda: NS(of=lambda urn: [entry] if urn == PLATO else [])),
                  mock.patch.object(translation_tei, "kept", lambda e, folder: self.there),
                  mock.patch.object(translation_tei, "get", lambda e, folder: self.english)):
            p.start()
            self.addCleanup(p.stop)
        self.know("ὁ", "λόγος", "λέγω", "ἔχω", "καί")

    def begin(self, **chosen) -> dict:
        its = self.ask("sentences_choices", lang="grc")
        self.ask("choose_sentences", **{"new": its["new"], "kind": its["kind"], "origin": its["from"], **chosen})
        return self.ask("sentences_on", lang="grc", fresh=True)

    def test_what_there_is_to_choose(self):
        its = self.ask("sentences_choices")
        self.assertEqual((its["lang"], its["counts"], its["new"], its["few"], its["mine"], its["trouble"]), ("grc", [1, 1, 2, 1], 1, True, 0, ""))
        self.assertEqual([name for _, name in its["places"]], ["All your texts", "Homer, Iliad", "Plato, Republic"])
        self.assertEqual(self.ask("choose_sentences", new=2, kind="verse", origin="")["counts"], [0, 0, 0, 1])
        its = self.ask("sentences_choices")
        self.assertEqual((its["new"], its["kind"], its["from"], its["counts"]), (2, "verse", "", [0, 0, 0, 1]))

    def test_one_after_another_and_back(self):
        first = self.begin(new=2)
        self.assertEqual([w["new"] for w in first["words"]].count(True), 2)
        self.assertEqual((first["lang"], first["verse"], first["past"], first["translated"]), ("grc", False, False, True))
        second = self.ask("next_sentence", seconds=9)
        self.assertNotEqual(second["text"], first["text"])
        self.assertEqual(FirstWeeks(self.store).sentences_read("grc"), 1)
        self.assertEqual(self.ask("next_sentence", seconds=1)["text"], first["text"], "it begins again")
        self.assertEqual(FirstWeeks(self.store).sentences_read("grc"), 1, "one that's passed over isn't read")
        self.assertEqual(self.ask("sentence_before")["text"], second["text"])

    def test_a_word_is_where_the_reader_has_it(self):
        its = self.begin(new=1)
        for w in its["words"]:
            self.assertEqual(self.ask("word", urn=its["urn"], p=w["p"], s=w["s"])["form"], its["text"][w["a"]:w["b"]])
        new = next(w for w in its["words"] if w["new"])
        self.ask("add_word", urn=its["urn"], p=new["p"], s=new["s"])
        self.assertEqual([w["level"] for w in self.ask("sentence_now")["words"] if w["new"]], [1])
        at = self.ask("sentence_place")
        self.assertEqual((at["urn"], at["p"], at["s"]), (its["urn"], its["words"][0]["p"], its["words"][0]["s"]))

    def test_a_translation_of_ones_own(self):
        its = self.begin(new=0)
        self.assertEqual((its["text"], its["mine"]), ("καὶ λόγον ἔχει ὁ Σωκράτης.", ""))
        self.assertEqual(self.ask("keep_sentence", mine=" And Socrates has a word. "), 1)
        self.assertTrue(self.ask("next_sentence")["none"], "what's been translated doesn't come again")
        mine = self.ask("my_sentences")
        self.assertEqual([(m["text"], m["mine"], m["source"]) for m in mine], [(its["text"], "And Socrates has a word.", "Plato, Republic 327a")])
        self.assertEqual(self.ask("sentences_on", lang="grc", number=mine[0]["id"])["mine"], "And Socrates has a word.")
        self.assertEqual(self.ask("sentences_on", lang="grc")["text"], its["text"], "and it's still there when you come back")
        self.assertEqual(self.ask("forget_sentence", number=mine[0]["id"]), [])

    def test_the_published_translation(self):
        self.begin(new=0)
        self.there = False
        self.assertEqual(self.ask("compare_sentence")["to"], "translations/tlg0059.tlg030.eng.xml")
        self.there = True
        its = self.ask("compare_sentence")
        self.assertEqual([[t for t, yours in block if yours] for block in its["blocks"]], [["And Socrates has a word."]])
        self.assertTrue(its["said"].startswith("This translates all of 327a. The marked part is your sentence"))
        self.assertEqual([(w["form"], w["lemma"]) for w in its["words"]], [("καὶ", "καί"), ("λόγον", "λόγος"), ("ἔχει", "ἔχω"), ("ὁ", ""), ("Σωκράτης", "")])

    def test_without_texts(self):
        for urn in (PLATO, HOMER):
            self.ask("remove", urn=urn)
        its = self.ask("sentences_choices")
        self.assertEqual((its["counts"], len(its["places"])), ([0, 0, 0, 0], 1))
        self.assertTrue(self.ask("sentences_on", lang="grc", fresh=True)["none"])


if __name__ == "__main__":
    unittest.main()
