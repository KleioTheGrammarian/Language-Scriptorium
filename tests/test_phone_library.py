"""The phone's Library (scriptorium/phone/catalogue.py, searching.py and by_itself.py): every text there is, what to read
next, reading sets, words to learn, searching, and the texts that the phone reads by itself, your own among them."""
import json
import os
import re
import unittest

from scriptorium.phone.asked import LIBRARY, READING, SEARCH, USES
from scriptorium.phone.by_itself import ByItself
from scriptorium.phone.catalogue import Catalogue, catalogue_file
from scriptorium.phone.searching import Searching
from scriptorium.phone.uses import Uses
from scriptorium.texts import recommend
from tests import phone_data
from tests.phone_data import GALLIC, HANNIBAL, ILIAD, LINES, MEDEA
from tests.test_phone_reading import ReadingTest


class LibraryTest(ReadingTest):
    def told(self, what: str, **its) -> tuple[list, object]:
        """What it tells on the way, and its answer."""
        answer = json.loads(self.phone.ask(what, json.dumps(its)))
        while self.phone.go_on() is not None:
            pass
        said = json.loads(self.phone.said())
        self.assertEqual({x["n"] for x in said}, {answer["later"]})
        self.assertNotIn("no", said[-1], said[-1])
        return [x["sofar"] for x in said[:-1]], said[-1]["ok"]

    def fails(self, message: str, what: str, **its):
        """It doesn't work, and says why."""
        answer = json.loads(self.phone.ask(what, json.dumps(its)))
        while self.phone.go_on() is not None:
            pass
        self.assertIn(message, json.loads(self.phone.said())[-1]["no"], answer)

    def play(self) -> tuple[list, str]:
        """A play that nobody has read for the phone is downloaded, and read."""
        with open(os.path.join(self.folder, self.ask("where", urn=MEDEA)["to"]), "w", encoding="utf-8") as f:
            f.write(phone_data.PLAY)
        return self.told("read_in", urn=MEDEA, file="coming.xml")


class CatalogueTest(LibraryTest):
    def test_who_there_is(self):
        self.assertEqual(self.ask("authors", lang="grc"), [
            {"name": "Aeschylus", "texts": 1}, {"name": "Euripides", "texts": 1}, {"name": "Homer", "texts": 1}])
        os.remove(catalogue_file(self.folder, "la"))
        self.assertEqual(self.ask("authors", lang="la"), [])            # (the list hasn't been downloaded)
        self.assertEqual(self.ask("browse", lang="la"), {"total": 0, "texts": []})

    def test_finding_one(self):
        def found(**its):
            return [t["title"] for t in self.ask("browse", lang="grc", **its)["texts"]]
        self.assertEqual(found(), ["Seven Against Thebes", "Medea", "Iliad"])
        self.assertEqual([found(text=x) for x in ("aesch theb", "Εὐριπ", "ευριπιδης", "MEDEA", "nobody")],
                         [["Seven Against Thebes"], ["Medea"], ["Medea"], ["Medea"], []])
        self.assertEqual(found(author="Euripides"), ["Medea"])
        self.assertEqual((found(most=1), self.ask("browse", lang="grc", most=1)["total"]), (["Seven Against Thebes"], 3))
        self.assertEqual([found(band=n) for n in range(1, 6)], [[], [], ["Medea"], ["Iliad"], ["Seven Against Thebes"]])
        self.assertEqual(len(self.ask("bands")), 5)

    def test_what_there_is_to_say_of_one(self):
        its = self.ask("text", urn=MEDEA)
        self.assertEqual([its[x] for x in ("title", "author_own", "words", "here", "own", "known", "goal", "lang")],
                         ["Medea", "Εὐριπίδης", 300, False, False, 0, recommend.GOAL, "grc"])
        self.assertRegex(its["level"], r"^\d · \w+$")
        self.text()
        its = self.ask("text", urn=ILIAD)
        self.assertEqual([its[x] for x in ("here", "known", "parts", "simply", "done")], [True, None, ["1", "2"], True, ""])
        with self.assertRaisesRegex(LookupError, "no such text"):
            self.ask("text", urn="urn:cts:greekLit:tlg0000.tlg000")

    def know(self, *words: tuple[str, str]):
        """Have cards for these, and know them well."""
        for front, back in words:
            self.store.add(front, back, "Greek")
        self.store.db.execute("UPDATE cards SET state='review', interval=400, stability=400, reps=9, due=9e9, last_review=1.7e9")
        self.store.db.commit()
        self.phone.cards.vocab.refresh(force=True)
        self.assertEqual(self.phone.cards.vocab.level("L:λόγος"), 4)

    def test_how_much_you_would_know(self):
        self.know(("λόγος", "word"))
        self.assertEqual(self.ask("text", urn=MEDEA)["known"], 67)                  # 200 of 300
        self.know(("ἀνήρ", "man"))
        self.assertEqual(self.ask("text", urn=MEDEA)["known"], 97)

    def test_what_to_read_next(self):
        self.assertEqual(self.ask("recommended", lang="grc"), {"known": 0, "start": recommend.START, "lists": [], "hidden": 0})
        self.know(("λόγος", "word"), ("ἀνήρ", "man"), *((f"λόγο{a}{b}", "x") for a in "αβγδεζηθικ" for b in "αβγδεζηθικ"))
        its = self.ask("recommended", lang="grc")
        self.assertGreaterEqual(its["known"], recommend.START)
        first = its["lists"][0]
        self.assertEqual((first["kind"], [(t["title"], t["known"], t["here"]) for t in first["texts"]]),
                         ("now", [("Medea", 97, False)]))
        self.assertNotIn("Scholia", json.dumps(its))        # (it's in no collection that a phone can reach)
        self.ask("hide", urn=MEDEA)
        its = self.ask("recommended", lang="grc")
        self.assertEqual((its["hidden"], "Medea" in json.dumps(its)), (1, False))
        self.ask("bring_back", lang="grc")
        self.assertIn("Medea", json.dumps(self.ask("recommended", lang="grc")))

    def test_reading_sets(self):
        self.text()
        its = {x["id"]: x for x in self.ask("sets", lang="grc")}
        self.assertEqual([(t["title"], t["part"], t["here"]) for t in its["troy"]["texts"][:2]],
                         [("Iliad", "1", True), ("Iliad", "6", True)])
        self.assertTrue(all(t["why"] for x in its.values() for t in x["texts"]))
        self.assertIn("first-latin", {x["id"] for x in self.ask("sets", lang="la")})


class LearnTest(LibraryTest):
    def test_the_words_of_a_text(self):
        self.text()
        its = self.ask("to_learn", urn=ILIAD)
        self.assertEqual((its["title"], its["parts"], its["have"], its["deck"]), ("Iliad", ["1", "2"], 0, "Pre-read::Iliad"))
        times = [w["times"] for w in its["words"]]
        self.assertEqual((times, len(times)), (sorted(times, reverse=True), its["total"]))
        self.assertIn(("ἡ μῆνις", "wrath, revengeful temper", 10), [(w["front"], w["back"], w["times"]) for w in its["words"]])
        self.assertEqual([m["pct"] for m in its["marks"]], [80, 90, 95, 98])
        unit = next(w["unit"] for w in its["words"] if w["front"] == "ἡ μῆνις")
        self.assertEqual(self.ask("learn", urn=ILIAD, units=[unit, "L:nothing"]), {"made": 1, "deck": "Pre-read::Iliad"})
        after = self.ask("to_learn", urn=ILIAD)
        self.assertEqual((after["total"], after["have"] > 0), (its["total"] - 1, True))
        self.assertEqual(self.ask("to_learn", urn=ILIAD, part="2")["deck"], "Pre-read::Iliad::2")


class SearchTest(LibraryTest):
    def setUp(self):
        super().setUp()
        self.text()
        self.text(GALLIC)

    def found(self, *parts: dict, lang: str = "grc", **more) -> tuple[list, dict]:
        told, its = self.told("search", lang=lang, parts=list(parts), **more)
        return [x for x in told if "places" in x], its

    def test_a_word_in_all_its_forms(self):
        told, its = self.found({"text": "μῆνις"})
        self.assertEqual((its["said"], its["total"], its["more"]), ("μῆνις", 10, False))
        self.assertEqual((told[-1]["title"], told[-1]["times"], sum(len(t["places"]) for t in told)), ("Iliad", 10, 10))
        first = told[0]["places"][0]
        a, b = first["words"][0]
        self.assertEqual((first["p"], first["s"], first["cite"], first["text"][a:b]), (1, 0, "1.1", "μῆνιν"))

    def test_as_it_sounds(self):
        self.assertEqual([self.found({"text": x})[1]["said"] for x in ("menis", "aeido", "logos")], ["μῆνις", "ἀείδω", "λόγος"])
        self.assertEqual(self.found({"text": "logos"})[1].get("unknown"), "λόγος")
        self.assertEqual(self.found({"text": "rex"}, lang="la")[1]["total"], 2)

    def test_two_of_them(self):
        self.assertEqual(self.found({"text": "μῆνις"}, {"text": "ἀείδω"}, near="next")[1]["total"], 10)
        self.assertEqual(self.found({"text": "ἀείδω"}, {"text": "μῆνις"}, near="next", ordered=True)[1]["total"], 0)
        self.assertEqual(self.found({"text": "μῆνις", "asked": {"case": "Acc"}})[1]["total"], 10)
        self.assertEqual(self.found({"text": "μῆνις", "asked": {"case": "Gen"}})[1]["total"], 0)
        self.assertEqual(self.found({"text": "", "asked": {"mood": "Imp"}})[1]["total"], 10)
        self.assertEqual(self.found({"text": "μηνι*", "exact": True})[1]["total"], 10)

    def test_in_one_text_or_for_nothing(self):
        self.assertEqual(self.found({"text": "μῆνις"}, urn=GALLIC)[1]["total"], 0)
        self.assertEqual(self.ask("search", lang="grc", parts=[{"text": " "}]), {"said": "", "total": 0, "more": False})

    def test_every_place_of_a_word(self):
        told, its = self.told("places", urn=ILIAD, p=1, s=0)
        self.assertEqual((its["said"], its["total"], told[0]["places"][1]["cite"]), ("μῆνις", 10, "1.8"))
        self.assertEqual(self.ask("places", urn=ILIAD, p=7, s=0)["total"], 0)       # (a name)

    def test_what_can_be_asked(self):
        its = self.ask("can_ask", lang="la")
        self.assertIn(["Abl", "ablative"], its["case"])
        self.assertNotIn(["Abl", "ablative"], self.ask("can_ask", lang="grc")["case"])


class UsesTest(LibraryTest):
    def test_a_family(self):
        its = self.ask("family", word="λόγος")
        self.assertIn({"word": "λέγω", "kind": "word"}, its["from"])
        self.assertIn("λογίζομαι", its["made"])
        self.assertIn("logic", its["english"][0]["english"])
        self.assertEqual(self.ask("family", word="βρεκεκεκέξ")["made"], [])

    def test_how_a_word_is_used(self):
        self.assertEqual(self.ask("used", word="μῆνις")["times"], 0)
        self.text()
        its = self.ask("used", word="μῆνις")
        self.assertEqual((its["times"], [(u["title"], u["times"]) for u in its["uses"]]), (10, [("Iliad", 10)]))
        self.assertEqual((its["forms"][0]["spelt"], its["forms"][0]["times"]), (["μῆνιν"], 10))
        self.assertIn("ἀείδω", [b["word"] for b in its["beside"]])
        self.assertEqual((its["listed"], its["out_of"], its["most"][0]["title"]), (1, 4, "Iliad"))

    def test_rare_words(self):
        self.text()
        its = self.ask("rare", urn=ILIAD)
        self.assertEqual((its["title"], its["others"], its["only"], its["out_of"]), ("Iliad", 0, [], 3))
        self.assertIn(("μῆνις", 10, "wrath, revengeful temper", 0),
                      [(w["word"], w["times"], w["gloss"], w["listed"]) for w in its["few"]])


class ByItselfTest(LibraryTest):
    def test_a_text_that_nobody_has_read(self):
        where = self.ask("where", urn=MEDEA)
        self.assertRegex(where["get"], r"^https://raw\.githubusercontent\.com/PerseusDL/.+/tlg0006/tlg003/tlg0006\.tlg003\.per"
                                       r"seus-grc2\.xml$")
        told, urn = self.play()
        self.assertEqual((urn, told[0]), (MEDEA, {"far": 0}))
        page = self.ask("page", urn=MEDEA, page=0)
        self.assertEqual([(r["k"], r.get("n")) for r in page["rows"]],
                         [("sp", None), ("l", "1"), ("l", ""), ("sp", None), ("l", "")])
        self.assertEqual(self.pieces(page, 1), [["τοῦ", "L0 DET"], " ", ["λόγου", "L0 Gen NOUN"], " ", ["ἀνδρῶν", "L0 NOUN"]])
        its = self.ask("text", urn=MEDEA)
        self.assertEqual([its[x] for x in ("here", "simply", "words", "author_own")], [True, True, 9, "Εὐριπίδης"])
        self.assertRegex(its["level"], "Intermediate")              # (the catalogue's own)
        self.ask("remove", urn=MEDEA)
        self.assertFalse(self.ask("text", urn=MEDEA)["here"])

    def test_a_better_copy_takes_its_place(self):
        lines = "".join(f'<l n="1.{n}">{line}</l>' for n, line in enumerate(LINES, 1))
        with open(os.path.join(self.folder, "coming.xml"), "w", encoding="utf-8") as f:
            f.write(re.sub("(?s)<body>.*</body>", f'<body><div type="edition">{lines}</div></body>', phone_data.PLAY))
        self.ask("read_in", urn=ILIAD, file="coming.xml")
        self.ask("mark", urn=ILIAD, start=[0, 0], end=[0, 5], note="wrath")
        self.assertEqual(len(self.ask("page", urn=ILIAD, page=0)["rows"]), 7)
        self.text()
        page = self.ask("page", urn=ILIAD, page=0)
        self.assertEqual((len(page["rows"]), [(m["from"], m["text"]) for m in page["marks"]]), (46, [([1, 0], "wrath")]))
        self.assertEqual(len(self.ask("shelf")), 1)

    def test_what_is_no_text(self):
        with open(os.path.join(self.folder, "coming.xml"), "w", encoding="utf-8") as f:
            f.write(re.sub("(?s)<body>.*</body>", "<body><p>nothing in Greek</p></body>", phone_data.PLAY))
        self.fails("There’s no Greek in it", "read_in", urn=MEDEA, file="coming.xml")
        self.assertEqual(self.ask("shelf"), [])

    def test_a_text_of_your_own(self):
        text = "Regem deligere\n\nRex est. Regem Galli appellant."
        its = self.ask("look_at", text=text)
        self.assertEqual([its[x] for x in ("lang", "verse", "numbered", "passages", "last")], ["la", False, False, 2, "2"])
        self.assertEqual(self.ask("look_at", text="λόγου ἀνδρῶν")["lang"], "grc")
        urn = self.ask("keep_own", text=text, title="", author="Me", lang="la", verse=False)
        self.assertEqual(self.ask("unread"), [{"urn": urn, "title": "Regem deligere"}])
        self.assertEqual(self.ask("shelf"), [])
        self.assertEqual(self.ask("read_own", urn=urn), urn)
        self.assertEqual((self.ask("unread"), [t["title"] for t in self.ask("shelf")]), ([], ["Regem deligere"]))
        self.assertEqual(self.ask("word", urn=urn, p=1, s=0)["head"], "rēx")
        about = self.ask("text", urn=urn)
        self.assertEqual((about["own"], about["here"], about["known"]), (True, True, None))
        self.assertEqual(self.ask("own", urn=urn)["text"], text)
        self.ask("mark", urn=urn, start=[1, 0], end=[1, 3], note="a king")
        again = self.ask("keep_own", text="Gallia omnis\n\n" + text, title="Kings", author="Me", lang="la", verse=False, urn=urn)
        self.assertEqual((again, [t["title"] for t in self.ask("unread")]), (urn, ["Kings"]))
        self.ask("read_own", urn=urn)
        self.assertEqual([m["from"] for m in self.ask("page", urn=urn, page=0)["marks"]], [[2, 0]])
        self.ask("forget_own", urn=urn)
        self.assertEqual((self.ask("shelf"), self.ask("unread")), ([], []))
        with self.assertRaises(LookupError):
            self.ask("own", urn=urn)

    def test_how_far_it_is(self):
        text = "\n\n".join(["λόγου ἀνδρῶν ἵππος " * 20] * 30)
        urn = self.ask("keep_own", text=text, title="Long", author="", lang="grc", verse=False)
        told, _ = self.told("read_own", urn=urn)
        far = [x["far"] for x in told]
        self.assertEqual((far, len(set(far)) > 5, far[0], 0.8 < far[-1] < 1), (sorted(far), True, 0, True))
        self.assertEqual(self.ask("text", urn=urn)["words"], 1800)

    def test_nothing_of_the_language_in_it(self):
        with self.assertRaisesRegex(ValueError, "no Greek"):
            self.ask("keep_own", text="only this", title="", author="", lang="grc", verse=False)
        self.assertEqual(self.ask("look_at", text="only this", lang="grc")["passages"], 0)

    def test_latin_has_a_level_of_its_own(self):
        self.assertIsNotNone(self.ask("text", urn=HANNIBAL)["level"])


class NamesTest(unittest.TestCase):
    def test_every_question_is_a_method(self):
        for whose, names in ((Catalogue, LIBRARY), (ByItself, READING), (Searching, SEARCH), (Uses, USES)):
            for name in names:
                self.assertTrue(getattr(whose, name).__doc__, name)


if __name__ == "__main__":
    unittest.main()
