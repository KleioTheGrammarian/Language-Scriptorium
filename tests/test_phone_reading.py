"""Reading on the phone (scriptorium/phone/reading.py): texts that come ready-made, a page and its words, cards from them,
highlights and quotes, getting about, what's been finished, and translations."""
import os
import re
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing

from maintenance import build_phone
from scriptorium.core.reading import ReadingLog
from scriptorium.core.vocab import CASE_COLORS, LEVEL_COLORS, POS_COLORS
from scriptorium.importing import translation_tei
from scriptorium.phone.asked import TEXTS
from scriptorium.phone.reading import Reading
from scriptorium.texts import translations
from scriptorium.texts.library import Library
from scriptorium.texts.taking_in import set_apart
from tests import phone_data
from tests.here import IN_BROWSER
from tests.phone_data import GALLIC, ILIAD, LINES
from tests.test_phone_cards import PhoneTest


def word_for_word(library: Library, urn: str) -> list:
    """All that a library has of a text, whatever numbers it gives its headwords and parses."""
    lemmas, morphs = library.lemmas(), library.morphs()
    return [(*p[:4], [(s, e, lemmas.get(l), morphs.get(m)) for s, e, l, m in p[4]]) for p in library.passages(urn)]


class ReadingTest(PhoneTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.data = os.path.join(os.path.dirname(cls.packs), "data")

    def setUp(self):
        super().setUp()
        self.addCleanup(lambda: self.phone.reading.library.db and self.phone.reading.library.db.close())

    def text(self, urn: str = ILIAD, data: str = "") -> str:
        """A text is downloaded."""
        name = f"text-{urn.split(':')[-1]}.db"
        path = os.path.join(self.folder, name)
        if os.path.exists(path):
            os.remove(path)
        set_apart(os.path.join(data or self.data, "library.db"), urn, path)
        return self.ask("take_in", file=name)

    def page(self, page: int = 0, urn: str = ILIAD, **more) -> dict:
        return self.ask("page", urn=urn, page=page, **more)

    def pieces(self, page: dict, row: int) -> list:
        return page["rows"][row]["t"]


class ShelfTest(ReadingTest):
    def test_texts_come_and_go(self):
        self.assertEqual(self.ask("shelf"), [])
        self.assertEqual(self.text(), ILIAD)
        self.text(GALLIC)
        self.assertEqual([(t["author"], t["title"], t["language"], t["read"], t["done"]) for t in self.ask("shelf")],
                         [("Caesar", "Gallic War", "Latin", 0, ""), ("Homer", "Iliad", "Greek", 0, "")])
        self.page()
        self.assertEqual(self.ask("shelf")[0]["title"], "Iliad")            # (what was read last)
        self.assertEqual([t["title"] for t in self.ask("remove", urn=ILIAD)], ["Gallic War"])
        with self.assertRaisesRegex(LookupError, "isn’t on the phone any more"):
            self.page()

    def test_word_for_word(self):
        with tempfile.TemporaryDirectory() as tmp:
            phone_data.text(tmp, GALLIC)                # (where its headwords have the numbers that the Iliad's have here)
            self.text(GALLIC, tmp)
            self.text(ILIAD)
            os.remove(os.path.join(tmp, "library.db"))
            shutil.copy(os.path.join(self.data, "library.db"), tmp)
            theirs, ours = Library(os.path.join(tmp, "library.db")), self.phone.reading.library
            with closing(theirs.db):
                for urn in (ILIAD, GALLIC):
                    self.assertEqual(word_for_word(ours, urn), word_for_word(theirs, urn))
                    self.assertEqual(ours.sections(urn), theirs.sections(urn))
                    self.assertEqual(sorted(tuple(r)[2:] for r in ours.q("SELECT * FROM work_forms WHERE urn = ?", (urn,))),
                                     sorted(tuple(r)[2:] for r in theirs.q("SELECT * FROM work_forms WHERE urn = ?", (urn,))))
                self.assertNotEqual({k: v[0] for k, v in ours.lemmas().items()}, {k: v[0] for k, v in theirs.lemmas().items()})
                self.assertEqual(ours.outdated(), {})

    def test_the_same_text_makes_the_same_file(self):
        """Whatever else is in the library, and whenever the text was read."""
        with tempfile.TemporaryDirectory() as tmp:
            for urn in (GALLIC, ILIAD):                 # (the other way round than in the first one)
                phone_data.text(tmp, urn)
            files = []
            for n, folder in enumerate((self.data, tmp)):
                set_apart(os.path.join(folder, "library.db"), ILIAD, path := os.path.join(tmp, f"{n}.db"))
                with closing(sqlite3.connect(path)) as db:
                    self.assertEqual(db.execute("PRAGMA freelist_count").fetchone()[0], 0, "there's room in it that's empty")
                with open(path, "rb") as f:
                    files.append(f.read())
        self.assertEqual(files[0], files[1])

    def test_broken_off_and_begun_again(self):
        path = os.path.join(self.folder, "text-half.db")
        set_apart(os.path.join(self.data, "library.db"), ILIAD, path)
        steps = self.phone.reading.take_in("text-half.db")
        next(steps)
        next(steps)
        steps.close()
        self.assertEqual(self.ask("shelf"), [])         # (it isn't on the list until all of it is there)
        self.ask("take_in", file="text-half.db")
        self.assertEqual(self.phone.reading.library.q("SELECT COUNT(*) FROM passages").fetchone()[0], 65)

    def test_a_new_copy_of_a_text(self):
        """Your place, your highlights and the headwords you chose follow, when it has a line that the old one lacked."""
        self.text()
        self.page(1)
        self.ask("mark", urn=ILIAD, start=[1, 0], end=[1, 5], note="wrath")
        self.ask("choose", urn=ILIAD, p=1, s=6, lemma="ἵππος", pos="NOUN", here=True)
        with tempfile.TemporaryDirectory() as tmp:
            lines = phone_data.TEXTS[ILIAD][3]
            phone_data.text(tmp, ILIAD, [lines[0], ("1.0", "l", "a line that was left out"), *lines[1:]])
            self.text(data=tmp)
        self.assertEqual(len(self.ask("shelf")), 1)
        page = self.page()
        self.assertEqual([(m["from"], m["to"], m["text"]) for m in page["marks"]], [([2, 0], [2, 5], "wrath")])
        self.assertEqual([self.ask("word", urn=ILIAD, p=2, s=6)[x] for x in ("head", "fixed")], ["ἵππος", "here"])
        self.assertEqual(self.ask("word", urn=ILIAD, p=9, s=6)["head"], "ἀείδω")


class PageTest(ReadingTest):
    def setUp(self):
        super().setUp()
        self.text()

    def test_a_page(self):
        page = self.page()
        self.assertEqual([page[x] for x in ("page", "pages", "label", "title", "lang", "verse", "book")],
                         [0, 3, "1.1–45", "Iliad", "grc", True, ""])
        self.assertEqual([r["k"] for r in page["rows"][:3]], ["h", "l", "l"])
        self.assertEqual([(r["p"], r["n"]) for r in page["rows"][1:12] if r["n"]], [(1, "1"), (5, "5"), (10, "10")])
        self.assertEqual(self.pieces(page, 1), [["μῆνιν", "L0 Acc NOUN"], " ", ["ἄειδε", "unrec VERB"], " ",
                                                ["θεὰ", "L0 NOUN"], " ", ["Πηληϊάδεω", "name PROPN"], " ",
                                                ["Ἀχιλῆος", "name PROPN"]])
        for row, (_, _, words) in zip(page["rows"], phone_data.TEXTS[ILIAD][3]):       # (nothing's lost or doubled)
            self.assertEqual("".join(x if isinstance(x, str) else x[0] for x in row["t"]), words)

    def test_where_you_were(self):
        self.page(1)
        self.assertEqual(self.page(-1)["page"], 1)
        self.page(0, ahead=True)                        # (that's only got ready)
        self.assertEqual(self.page(-1)["page"], 1)
        self.ask("stay", urn=ILIAD, page=0)
        self.assertEqual(self.page(-1)["page"], 0)
        self.assertEqual(self.page(99)["page"], 2)

    def test_prose_has_its_sections(self):
        self.text(GALLIC)
        page = self.page(urn=GALLIC)
        self.assertEqual([(r["k"], r["n"]) for r in page["rows"]], [("p", "1.1.1"), ("p", "1.2.1")])
        self.assertEqual([x["c"] for x in self.pieces(page, 0) if isinstance(x, dict)], ["2"])
        self.assertEqual(self.pieces(page, 0)[-1], ".")
        self.assertFalse(page["verse"])

    def test_how_it_scans(self):
        row = self.page(scan=True)["rows"][1]
        self.assertEqual([name for _, _, name in row["feet"]], ["dactyl", "dactyl", "spondee", "dactyl", "dactyl", "spondee"])
        self.assertEqual("".join(sign for _, _, sign in row["marks"]), "–⏑⏑–⏑⏑–––⏑⏑–⏑⏑–×")
        self.assertEqual((row["feet"][0][0], row["feet"][-1][1], row["caesura"]), (0, len(LINES[0]), 15))
        for (_, a, _), (b, _, _) in zip(row["feet"], row["feet"][1:]):
            self.assertEqual(a, b)                      # (a foot ends where the next begins)
        page = self.page(scan=True)
        self.assertEqual((page["scans"], page["metre"]), (True, "Dactylic hexameter"))
        self.assertNotIn("feet", self.page()["rows"][1])
        self.assertIsNone(self.page()["scans"])

    def test_the_colours(self):
        self.assertEqual(self.ask("colors"), "1")
        self.assertEqual(self.ask("colors", by="2"), "2")
        self.assertEqual(self.ask("colors", by="nonsense"), "2")

    def test_how_much_is_known(self):
        self.assertEqual(self.ask("known", urn=ILIAD)["cards"], 0)
        self.ask("add_word", urn=ILIAD, p=1, s=0)
        self.assertGreater(self.ask("known", urn=ILIAD)["cards"], 0)


class WordTest(ReadingTest):
    def setUp(self):
        super().setUp()
        self.text()

    def word(self, p: int = 1, s: int = 0, urn: str = ILIAD) -> dict:
        return self.ask("word", urn=urn, p=p, s=s)

    def test_what_there_is_to_say(self):
        its = self.word()
        self.assertEqual([its[x] for x in ("form", "lemma", "parse", "gloss", "level", "can", "card", "cite")],
                         ["μῆνιν", "μῆνις", "noun · accusative feminine singular", "wrath, revengeful temper", 0, True, 0, "1.1"])
        its = self.word(7, 0)                           # Ἀτρεΐδης
        self.assertEqual((its["kind"], its["can"], its["lemma"]), ("name", False, ""))
        self.assertIn("name", its["said"])
        self.assertIn("No dictionary", self.word(1, 6)["said"])
        self.text(GALLIC)
        self.assertEqual([self.word(0, 40, GALLIC)[x] for x in ("form", "lemma", "gloss", "cite")],
                         ["Regem", "rex", "king", "1.1.2"])

    def test_a_card_from_it(self):
        made = self.ask("add_word", urn=ILIAD, p=1, s=0)
        self.assertEqual((made["front"], made["back"], made["deck"]), ("ἡ μῆνις", "wrath, revengeful temper", "My words"))
        its = self.word()
        self.assertEqual((its["card"], its["can"], its["level"]), (made["id"], False, 1))
        self.assertIn("My words", its["said"])
        self.assertEqual(self.pieces(self.page(), 1)[0], ["μῆνιν", "L1 Acc NOUN"])
        self.assertEqual(self.ask("card", card=made["id"])["front"], "ἡ μῆνις")
        self.ask("add_word", urn=ILIAD, p=7, s=17, deck="Homer")            # (the deck is the one for the next, too)
        self.assertEqual(self.store.setting("reading_deck"), "Homer")

    def test_a_card_that_sleeps_is_woken(self):
        made = self.ask("add_word", urn=ILIAD, p=1, s=0)["id"]
        self.phone.cards.turn(made, off=True)
        self.assertEqual([self.word()[x] for x in ("card", "can")], [0, True])
        self.assertEqual(self.ask("add_word", urn=ILIAD, p=1, s=0)["id"], made)
        self.assertEqual([self.word()[x] for x in ("card", "can")], [made, False])

    def test_another_headword(self):
        self.assertEqual([c["lemma"] for c in self.ask("headwords", urn=ILIAD, p=1, s=0)["can_be"]], ["μῆνις"])
        its = self.ask("headwords", urn=ILIAD, p=1, s=6)
        self.assertEqual((its["form"], its["read"], its["fixed"]), ("ἄειδε", "ἀείδω", ""))
        self.ask("choose", urn=ILIAD, p=1, s=6, lemma="ἵππος", pos="NOUN")
        self.assertEqual([(self.word(p, 6)["head"], self.word(p, 6)["fixed"]) for p in (1, 8)], [("ἵππος", "everywhere")] * 2)
        self.assertEqual(self.ask("headwords", urn=ILIAD, p=1, s=6)["read"], "ἀείδω")
        self.ask("choose", urn=ILIAD, p=8, s=6, lemma="λόγος", pos="NOUN", here=True)
        self.assertEqual([self.word(p, 6)["head"] for p in (1, 8)], ["ἵππος", "λόγος"])
        self.ask("choose", urn=ILIAD, p=8, s=6)         # back: this one first, and then everywhere
        self.assertEqual([self.word(p, 6)["head"] for p in (1, 8)], ["ἵππος", "ἵππος"])
        self.ask("choose", urn=ILIAD, p=8, s=6)
        self.assertEqual([self.word(p, 6)["head"] for p in (1, 8)], ["ἀείδω", "ἀείδω"])
        self.assertEqual(self.store.lemma_fixes(), [])


    def test_another_form(self):
        its = self.ask("forms", urn=ILIAD, p=1, s=0)
        self.assertEqual((its["now"], its["fixed"]), ("noun · accusative feminine singular", ""))
        self.assertEqual([c["said"] for c in its["can_be"]], ["noun · accusative feminine singular"])
        nominative = {"pos": "NOUN", "feats": "Case=Nom|Gender=Fem|Number=Sing"}
        self.ask("choose_form", urn=ILIAD, p=1, s=0, **nominative)
        self.assertEqual([(self.word(p)["parse"], self.pieces(self.page(), p)[0][1]) for p in (1, 8)],
                         [("noun · nominative feminine singular", "L0 Nom NOUN"),
                          ("noun · accusative feminine singular", "L0 Acc NOUN")])
        its = self.ask("forms", urn=ILIAD, p=1, s=0)
        self.assertEqual((its["read"], its["fixed"]), ("noun · accusative feminine singular", "here"))
        self.ask("choose_form", urn=ILIAD, p=1, s=0)
        self.assertEqual(self.store.parse_fixes(), [])
        self.ask("choose_form", urn=ILIAD, p=1, s=0, everywhere=True, **nominative)
        self.assertEqual([self.word(p)["parse"] for p in (1, 8)], ["noun · nominative feminine singular"] * 2)
        self.ask("choose_form", urn=ILIAD, p=8, s=0)
        self.assertEqual([self.word(p)["parse"] for p in (1, 8)], ["noun · accusative feminine singular"] * 2)


class MarksTest(ReadingTest):
    def setUp(self):
        super().setUp()
        self.text()

    def test_a_highlight(self):
        mark = self.ask("mark", urn=ILIAD, start=[1, 8], end=[2, 3], color="green")         # from within a word to within one
        its, = self.page()["marks"]
        self.assertEqual(its, {"id": mark, "color": "green", "text": "", "from": [1, 6], "to": [2, 9]})
        self.assertEqual(self.ask("word", urn=ILIAD, p=2, s=0)["mark"], {"id": mark, "color": "green", "text": ""})
        self.assertIsNone(self.ask("word", urn=ILIAD, p=1, s=0)["mark"])
        self.ask("change_mark", mark=mark, color="pink", note="What a wrath")
        self.assertEqual([self.page()["marks"][0][x] for x in ("color", "text")], ["pink", "What a wrath"])
        self.assertEqual(self.page(1)["marks"], [])
        self.ask("unmark", mark=mark)
        self.assertEqual(self.page()["marks"], [])

    def test_no_word_in_it(self):
        self.assertEqual(self.ask("mark", urn=ILIAD, start=[2, 9], end=[2, 10]), 0)
        self.assertEqual(self.ask("quote", urn=ILIAD, start=[2, 9], end=[2, 10]), "")
        self.assertEqual(self.ask("saved"), [])

    def test_a_quote(self):
        self.assertEqual(self.ask("quote", urn=ILIAD, start=[4, 0], end=[5, 2]), "Homer, Iliad 1.4–5")
        self.ask("mark", urn=ILIAD, start=[50, 0], end=[50, 4], note="later")
        mark, quote = sorted(self.ask("saved"), key=lambda x: x["kind"])        # (they may be as old as each other)
        self.assertEqual((quote["kind"], quote["text"], quote["here"]), ("quote", f"{LINES[3]}\nοἰωνοῖσί", True))
        self.assertTrue(quote["cited"].endswith("— Homer, Iliad 1.4–5"))
        self.assertEqual((mark["kind"], mark["note"], mark["color"]), ("mark", "later", "yellow"))
        self.assertEqual(self.ask("place_of", kind="mark", number=mark["id"]), {"urn": ILIAD, "page": 1, "p": 50, "s": 0})
        self.assertEqual(self.ask("place_of", kind="quote", number=quote["id"]), {"urn": ILIAD, "page": 0, "p": 4, "s": 0})
        self.ask("remove", urn=ILIAD)                   # they stay when the text goes
        self.assertEqual([x["here"] for x in self.ask("saved")], [False, False])
        self.assertIsNone(self.ask("place_of", kind="quote", number=quote["id"]))
        self.assertEqual([x["kind"] for x in self.ask("forget_saved", kind="quote", number=quote["id"])], ["mark"])
        self.assertEqual(self.ask("forget_saved", kind="mark", number=mark["id"]), [])


class AboutTest(ReadingTest):
    """Getting about in a text."""

    def setUp(self):
        super().setUp()
        self.text()

    def test_its_pages(self):
        its = self.ask("contents", urn=ILIAD)
        self.assertEqual((its["labels"], its["done"]), (["1.1–45", "1.46–60", "2.1–3"], [False] * 3))
        self.assertEqual(its["parts"], [{"name": "1", "page": 0}, {"name": "2", "page": 2}])

    def test_a_place(self):
        self.assertEqual(self.ask("go", urn=ILIAD, to="2.2"), {"page": 2, "p": 63, "s": 0, "cite": "2.2", "exact": True})
        self.assertEqual(self.ask("go", urn=ILIAD, to="50")["cite"], "1.50")             # (of the book you're in)
        self.assertIsNone(self.ask("go", urn=ILIAD, to="9.1"))

    def test_a_word(self):
        for typed in ("μῆνιν", "μηνιν", "menin", "mhnin"):
            its = self.ask("find_in", urn=ILIAD, text=typed)
            first = {"page": 0, "p": 1, "s": 0, "cite": "1.1", "before": "", "it": "μῆνιν", "after": LINES[0][5:]}
            self.assertEqual((its["total"], its["places"][0]), (10, first), typed)
        self.assertEqual(self.ask("find_in", urn=ILIAD, text="menin aeide")["total"], 10)
        self.assertEqual(self.ask("find_in", urn=ILIAD, text="xyzzy"), {"total": 0, "places": []})
        self.assertEqual(self.ask("find_in", urn=ILIAD, text=" "), {"total": 0, "places": []})
        self.text(GALLIC)
        self.assertEqual(self.ask("find_in", urn=GALLIC, text="lingua")["places"][0]["cite"], "1.1.2")


class FinishedTest(ReadingTest):
    def setUp(self):
        super().setUp()
        self.text()

    def lines(self) -> list[tuple]:
        return [(r.place, round(r.seconds), r.words) for r in ReadingLog(self.store).lines()]

    def test_a_page_that_was_read(self):
        self.assertIsNone(self.ask("leave", urn=ILIAD, page=0, seconds=3, going_on=True))         # (turned at once)
        self.assertEqual((self.lines(), self.page()["done"]), ([], False))
        its = self.ask("leave", urn=ILIAD, page=0, seconds=300, going_on=True)
        self.assertEqual((its["label"], its["time"]), ("1.1–45", "5 min"))
        self.assertEqual(self.lines(), [("1.1–45", 300, its["words"])])
        self.assertTrue(self.page()["done"])
        self.assertRegex(self.ask("shelf")[0]["done"], r"^\d+%$")

    def test_a_phone_that_went_dark(self):
        """What was read before counts when the page is turned, and is in the log once."""
        self.assertIsNone(self.ask("leave", urn=ILIAD, page=0, seconds=200))
        self.assertEqual(self.lines(), [("1.1–45", 200, 0)])
        self.assertEqual(self.ask("leave", urn=ILIAD, page=0, seconds=5, before=200, going_on=True)["time"], "3 min")
        (place, seconds, words), = self.lines()
        self.assertEqual((place, seconds, words > 0), ("1.1–45", 205, True))

    def test_the_log_can_be_off(self):
        self.store.set_setting("reading_log", "0")
        self.assertIsNone(self.ask("leave", urn=ILIAD, page=0, seconds=300, going_on=True))
        self.assertEqual(self.lines(), [])

    def test_by_hand(self):
        self.ask("finish", urn=ILIAD, page=0)
        self.assertEqual(self.ask("contents", urn=ILIAD)["done"], [True, False, False])
        self.ask("finish", urn=ILIAD, page=0, done=False)
        self.assertEqual(self.ask("contents", urn=ILIAD)["done"], [False, False, False])

    def test_a_whole_book(self):
        self.assertEqual([self.page(n)["book"] for n in range(3)], ["", "1", ""])       # (book 2 is only one page)
        self.ask("finish", urn=ILIAD, page=1, book=True)
        self.assertEqual(self.ask("contents", urn=ILIAD)["done"], [True, True, False])


class TranslationTest(ReadingTest):
    def setUp(self):
        super().setUp()
        self.text()
        self.addCleanup(translation_tei.get.cache_clear) if hasattr(translation_tei.get, "cache_clear") else None

    def put(self) -> dict:
        """The page fetches the file from where it's told, and puts it where it's told."""
        its = self.ask("translation", urn=ILIAD, page=0)
        path = os.path.join(self.folder, *its["to"].split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(phone_data.ENGLISH)
        return its

    def test_where_to_get_it(self):
        its = self.put()
        self.assertRegex(its["get"], r"^https://raw\.githubusercontent\.com/PerseusDL/canonical-greekLit/[\w./-]+\.xml$")
        self.assertEqual(its["to"], "translations/" + its["get"].rsplit("/", 1)[1])

    def test_a_page_of_it(self):
        self.put()
        its = self.ask("translation", urn=ILIAD, page=0)
        self.assertEqual(its["blocks"],
                         [["p", [["1.1"], "The wrath sing, goddess. ", ["1.5"], "The plan of Zeus came to pass. "]]])
        self.assertEqual((its["wanted"], its["covers"]), ("1.1–45", "1.1–45"))
        self.assertEqual(self.ask("translation", urn=ILIAD, page=1)["blocks"][0][1][-1].strip(), "The arrows rattled.")

    def test_the_passage_a_word_is_in(self):
        self.put()
        its = self.ask("translation", urn=ILIAD, page=0, p=6, s=0)
        self.assertEqual((its["wanted"], its["covers"], its["blocks"]),
                         ("1.6", "1.5–45", [["p", ["The plan of Zeus came to pass."]]]))

    def test_another_translator(self):
        first, second = (e.file for e in translations.shared().of(ILIAD)[:2])
        self.assertIn(first, self.ask("translation", urn=ILIAD, page=0)["to"])
        self.ask("pick_translation", urn=ILIAD, file=second)
        self.assertIn(second, self.ask("translation", urn=ILIAD, page=0)["to"])


class NamesTest(unittest.TestCase):
    def test_every_question_is_a_method(self):
        for name in TEXTS:
            self.assertTrue(getattr(Reading, name).__doc__, name)

    @unittest.skipIf(IN_BROWSER, "the pages are read where they're written")
    def test_the_colours_are_the_programs(self):
        with open(os.path.join(build_phone.PHONE, "style.css"), encoding="utf-8") as f:
            css = f.read()
        dark, light = (dict(re.findall(r"--(\w+): (#\w{6});", block)) for block in css.split(":root[data-theme=light]"))
        source = os.path.join(build_phone.ROOT, "scriptorium", "core", "vocab.py")
        with open(source, encoding="utf-8") as f:
            text = f.read()
        levels = re.findall(r'pick\("(#\w+)", "(#\w+)"\)', text[text.index("LEVEL_COLORS = ["):text.index("CASE_COLORS")])
        named = re.findall(r'"(\w+)": pick\("(#\w+)", "(#\w+)"\)', text[text.index("CASE_COLORS = {"):text.index("HEX_COLOR")])
        self.assertEqual((len(levels), {n for n, *_ in named}),
                         (sum(c is not None for c in LEVEL_COLORS), {*CASE_COLORS, *POS_COLORS}))
        for name, *its in [*((f"l{n}", *c) for n, c in enumerate(levels)), *named]:
            self.assertEqual([dark[name], light[name]], its, name)
            self.assertRegex(css, rf'\[data-by="\d"\] \.{name.upper() if name[1:].isdigit() else name} {{ color: var\(--{name}\)')


if __name__ == "__main__":
    unittest.main()
