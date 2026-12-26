"""Cards on the phone (scriptorium/phone/cards.py): what's due, answering and undoing, decks, writing cards, catching up, and
copies that a computer can open."""
import glob
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
import unittest
from unittest import mock

from maintenance import build_phone
from scriptorium.core import backups
from scriptorium.core.scheduler import CardState
from scriptorium.core.store import Store
from scriptorium.phone import cards as phone_cards
from scriptorium.phone.asked import (BOTH, CARDS, FORMS, GRAPHS, LETTERS, LIBRARY, NOTES, READING, SCANSION, SEARCH, SENTENCES, TEXTS,
                                     TOGETHER, USES, WEEKS, WRITING, Phone)
from scriptorium.phone.cards import Cards
from tests import phone_data
from tests.here import IN_BROWSER
from tests.phone_data import WITHOUT_MODELS

PNG = b"\x89PNG\r\n\x1a\nnot much of a picture"


class PhoneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.packs = os.path.join(tmp.name, "packs")
        data = os.path.join(tmp.name, "data")
        os.makedirs(cls.packs)
        os.makedirs(data)
        phone_data.make(data)
        for pack in WITHOUT_MODELS:
            build_phone.make(pack, data, os.path.join(cls.packs, pack.file))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.folder = os.path.join(tmp.name, "phone")
        shutil.copytree(self.packs, self.folder)
        self.phone = self.start()

    def start(self) -> Phone:
        phone = Phone(self.folder)

        def close():
            phone.cards.close()
            for part in phone.words.lex.parts.values():
                for db in (part.db, part._morph.db if part._morph else None):
                    if db is not None:
                        db.close()
        self.addCleanup(close)
        return phone

    @property
    def store(self) -> Store:
        return self.phone.cards.store

    def ask(self, what: str, **its):
        """What the page gets, all of it by way of JSON."""
        answer = json.loads(self.phone.ask(what, json.dumps(its)))
        if isinstance(answer, dict) and "later" in answer:
            while self.phone.go_on() is not None:
                pass
            *_, said = json.loads(self.phone.said())     # (before it, there may be what it had found so far)
            self.assertNotIn("no", said, said)
            return said["ok"]
        return answer

    def add(self, *fronts: str, deck: str = "Mine") -> list[int]:
        return [self.ask("save", front=f, back=f"meaning of {f}", deck=deck, sure=True)["id"] for f in fronts]

    def study(self, card: int, due: float, interval: float = 10.0, lapses: int = 0, ago: float = 5):
        """Have a card be one that was learned some time ago."""
        now = time.time()
        learned = CardState("review", interval, interval, 5.0, 3, lapses, now + due, now - ago * 86400)
        self.store.save_review(self.store.get(card), learned, 7)


class ReviewTest(PhoneTest):
    def test_a_days_reviews(self):
        self.add("one", "two", "three")
        self.assertEqual((self.ask("today")["due"], self.ask("today")["total"]), (3, 3))
        its, given = self.ask("next"), []
        while its["card"]:
            given.append(its["card"]["front"])
            self.assertEqual(set(its["card"]["when"]), {str(n) for n in range(1, 11)})
            its = self.ask("answer", card=its["card"]["id"], rating=7, reps=its["card"]["reps"])
        self.assertEqual((given, its["left"], its["undo"]), (["one", "two", "three"], 0, True))
        self.assertEqual((self.ask("today")["answered"], self.ask("today")["due"]), (3, 0))
        self.assertTrue(its["next"].endswith(("h", "day", "days")), its["next"])

    def test_the_same_answer_counts_once(self):
        """The phone went off after an answer was saved, and before the page heard of it: it's sent again."""
        card, = self.add("one")
        for _ in range(2):
            self.ask("answer", card=card, rating=7, reps=0)
        self.assertEqual(len(self.store.history(card)), 1)

    def test_a_rating_that_there_is_not(self):
        card, = self.add("one")
        self.ask("answer", card=card, rating=11, reps=0)
        self.assertEqual(self.store.get(card).sched.state, "new")

    def test_undo(self):
        first, second = self.add("one", "two")
        self.ask("answer", card=first, rating=1, reps=0)
        its = self.ask("undo")
        self.assertEqual((its["card"]["id"], its["card"]["again"], its["undo"]), (first, True, False))
        self.assertEqual((self.store.get(first).sched.state, self.store.history(first)), ("new", []))
        self.assertIsNone(self.ask("undo")["card"])

    def test_a_forgotten_card_comes_back(self):
        card, = self.add("one")
        its = self.ask("answer", card=card, rating=2, reps=0)
        self.assertEqual((its["card"], its["next"]), (None, "15 min"))
        with mock.patch.object(phone_cards.time, "time", lambda now=time.time() + 16 * 60: now):
            self.assertEqual(self.ask("next")["card"]["id"], card)

    def test_the_card_that_was_showing(self):
        first, second = self.add("one", "two")
        self.assertEqual(self.ask("next", keep=second)["card"]["id"], second)
        self.ask("turn", card=second, off=True)
        self.assertEqual(self.ask("next", keep=second)["card"]["id"], first)

    def test_practice_changes_nothing(self):
        card, = self.add("one")
        self.study(card, due=5 * 86400)
        its = self.ask("next", seen=True)["card"]
        self.assertEqual((its["practice"], its["when"], its["due"]), (True, {}, "5 days"))
        before = self.store.get(card).sched
        self.ask("answer", card=card, rating=1, reps=its["reps"], practice=True, seen=True)
        self.assertEqual(self.store.get(card).sched, before)
        self.assertTrue(self.ask("undo")["card"]["practice"])

    def test_one_deck(self):
        self.add("one", deck="A")
        b, = self.add("two", deck="B::C")
        its = self.ask("next", deck="B")
        self.assertEqual((its["card"]["id"], its["left"], self.ask("due", deck="B")), (b, 1, 1))

    def test_what_was_typed(self):
        card = self.ask("save", front="ἡ μῆνις", back="wrath", deck="Mine")["id"]
        self.assertFalse(self.ask("next")["card"]["typing"])
        self.ask("set", name="type_answers", value=1)
        self.assertTrue(self.ask("next")["card"]["typing"])
        self.assertEqual(self.ask("check", card=card, text="Wrath")["rating"], 7)
        self.assertEqual(self.ask("check", card=card, text="")["rating"], 1)

    def test_pictures(self):
        card, = self.add("one")
        self.store.set_card_images(card, {"back": PNG})
        self.store.set_card_pictures(card, {"front": 12})
        its = self.ask("next")["card"]
        self.assertTrue(its["images"]["back"].startswith("data:image/png;base64,"))
        self.assertEqual((list(its["images"]), its["cutouts"]), (["back"], ["front"]))

    def test_languages(self):
        self.add("μῆνις", "λόγος", deck="Mine")
        self.ask("save", front="rēx, rēgis, m.", back="king", deck="Mine")
        self.assertEqual(self.ask("today")["langs"], [{"name": "Greek", "due": 2}, {"name": "Latin", "due": 1}])


class DecksTest(PhoneTest):
    def test_the_decks_that_come_with_it(self):
        self.assertEqual(self.ask("today")["total"], 0)
        self.assertEqual([d["deck"] for d in self.ask("starters")], ["Greek Top 1000", "Latin Top 1000"])
        decks = {d["deck"]: d for d in self.ask("begin", deck="Greek Top 1000")}
        self.assertEqual((decks["Greek Top 1000"]["off"], decks["Latin Top 1000"]["off"]), (False, True))
        self.assertEqual((decks["Greek Top 1000"]["total"], decks["Greek Top 1000::1–100"]["depth"]), (1000, 1))
        self.assertEqual(self.ask("today")["due"], 10)
        self.assertEqual(self.ask("next")["card"]["front"], "ὁ, ἡ, τό")

    def test_decks_within_decks(self):
        self.add("one", "two", deck="Books::Iliad")
        self.add("three", deck="Books::Odyssey")
        decks = self.ask("decks")
        self.assertEqual([(d["deck"], d["depth"], d["total"], d["new"]) for d in decks],
                         [("Books", 0, 3, 3), ("Books::Iliad", 1, 2, 2), ("Books::Odyssey", 1, 1, 1)])
        self.assertEqual([d["off"] for d in self.ask("pause", deck="Books::Iliad", on=True)], [False, True, False])
        self.assertEqual([d["off"] for d in self.ask("pause", deck="Books", on=True)], [True, True, True])
        self.assertEqual([d["deck"] for d in self.ask("rename", deck="Books", name="Homer")],
                         ["Homer", "Homer::Iliad", "Homer::Odyssey"])
        self.assertEqual([d["deck"] for d in self.ask("delete_deck", deck="Homer::Iliad")], ["Homer", "Homer::Odyssey"])

    def test_finding_cards(self):
        ids = self.add(*(f"word {n}" for n in range(70)))
        first, rest = self.ask("find"), self.ask("find", start=60)
        self.assertEqual((first["total"], len(first["cards"]), len(rest["cards"])), (70, 60, 10))
        self.assertEqual([c["front"] for c in self.ask("find", text="Word 33")["cards"]], ["word 33"])
        self.ask("turn", card=ids[3], off=True)
        self.assertEqual([(c["id"], c["when"]) for c in self.ask("find", which="off")["cards"]], [(ids[3], "off")])
        self.study(ids[4], due=-60)
        self.assertEqual([(c["id"], c["when"]) for c in self.ask("find", which="due")["cards"]], [(ids[4], "due")])
        self.assertEqual(phone_cards.one_line("a\n\nb"), "a · b")


class WritingTest(PhoneTest):
    def test_a_new_card_and_one_like_it(self):
        made = self.ask("save", front="ἡ μῆνις", back="wrath", deck="Mine", hint="Homer’s first word")
        self.assertEqual(self.ask("card", card=made["id"])["hint"], "Homer’s first word")
        had = self.ask("save", front="ἡ μῆνις", back="anger", deck="Mine")
        self.assertEqual(had["already"]["id"], made["id"])
        self.assertIn("id", self.ask("save", front="ἡ μῆνις", back="anger", deck="Mine", sure=True))
        self.assertEqual(self.ask("save", front=" ", back="anger", deck="Mine"), {"trouble": "Each side needs some text."})

    def test_changing_one(self):
        card, = self.add("one")
        self.assertEqual(self.ask("save", card=card, front="uno", back="1", deck="Numbers", hint="eins"), {"id": card})
        its = self.ask("card", card=card)
        self.assertEqual([its[k] for k in ("front", "back", "deck", "hint", "when")], ["uno", "1", "Numbers", "eins", "new"])
        self.store.set_card_images(card, {"front": PNG})
        self.assertEqual(self.ask("save", card=card, front="", back="1", deck="Numbers"), {"id": card}, "it has a picture")

    def test_from_the_dictionary(self):
        its = self.ask("offer", word="μῆνις")
        self.assertEqual((its["front"], its["unit"]), ("ἡ μῆνις", "L:μῆνις"))
        made = self.ask("save", **its)["id"]
        self.assertEqual(self.ask("offer", word="μῆνις"), {"have": made})

    def test_one_that_sleeps_is_woken(self):
        """A word in a deck that's turned off isn't put on a second card."""
        self.ask("begin", deck="Latin Top 1000")
        before = self.ask("today")["total"]
        its = self.ask("offer", word="λόγος")
        made = self.ask("save", **its)["id"]
        self.assertEqual((self.ask("today")["total"], self.ask("card", card=made)["deck"]), (before, "My words"))

    def test_what_can_be_done_with_one(self):
        card, = self.add("one")
        self.study(card, due=3 * 86400, lapses=2)
        its = self.ask("card", card=card)
        self.assertEqual((its["when"], its["lapses"], [h["band"] for h in its["history"]]), ("in 3 days", 2, ["Good"]))
        self.assertTrue(0 < its["chance"] <= 100)
        self.assertEqual(self.ask("forget", card=card)["when"], "in 15 min")
        self.assertTrue(self.ask("card", card=card)["history"][0]["marked"])
        self.assertEqual(self.ask("reset", card=card)["when"], "new")
        self.ask("delete", card=card)
        self.assertIsNone(self.ask("card", card=card))


class RulesTest(PhoneTest):
    def test_settings_stay_within_reason(self):
        self.assertEqual(self.ask("set", name="new_per_day", value=-3)["new_per_day"], 0)
        self.assertEqual(self.ask("set", name="retention", value=100)["retention"], 97)
        with self.assertRaises(KeyError):
            self.ask("set", name="sync_folder", value=1)

    def test_a_limit_for_each_language(self):
        self.ask("set", name="new_by_language", value=1)
        its = self.ask("set", name="new_per_day", value=3, lang="la")
        self.assertEqual([(x["name"], x["new"]) for x in its["limits"]], [("Greek", 5), ("Latin", 3)])

    def test_catching_up(self):
        for n, card in enumerate(self.add(*(f"word {n}" for n in range(120)))):
            self.study(card, due=-86400, ago=5 + n % 40)
        self.assertEqual(self.ask("today")["offer"], 120)
        ways = self.ask("ways")
        self.assertTrue(ways["ways"] and ways["waiting"] == 120 and ways["now"] == 0)
        pace = ways["ways"][0]["pace"]
        its = self.ask("catch_up", pace=pace)
        self.assertEqual((its["due"], its["held"], its["catching"], its["offer"]), (pace, 120 - pace, True, 0))
        self.assertEqual(self.ask("catch_up", more=True)["due"], pace + its["more"])
        self.assertEqual(self.ask("catch_up")["due"], 120)

    def test_statistics(self):
        first, second = self.add("one", "two")
        self.study(first, due=86400)
        self.ask("answer", card=second, rating=7, reps=0)
        its = self.ask("statistics")
        self.assertEqual([its[k] for k in ("review", "new", "streak", "aim")], [2, 0, 1, 90])
        self.assertEqual((len(its["days"]), len(its["forecast"])), (30, 14))
        self.assertEqual(its["days"][-1]["answers"], its["reviewed_today"])


class CopiesTest(PhoneTest):
    def test_a_copy_that_a_computer_opens(self):
        self.add("one", "two")
        made = self.ask("copy")
        path = os.path.join(self.folder, *made["path"].split("/"))
        # what Settings → Go back to a copy lists on a computer, and does
        computer = os.path.join(self.folder, "computer")
        os.makedirs(os.path.join(computer, "backups"))
        shutil.copy(path, os.path.join(computer, "backups"))
        copy, = backups.all_copies(os.path.join(computer, "backups"))
        self.assertEqual((copy.cards, copy.why), (2, "made by you"))
        backups.go_back(copy.path, os.path.join(computer, "cards.db"))
        backups.put_in_place(os.path.join(computer, "cards.db"))
        store = Store(os.path.join(computer, "cards.db"))
        self.addCleanup(store.db.close)
        self.assertEqual([c.front for c in store.search()], ["one", "two"])

    def test_the_cards_of_a_computer(self):
        self.add("here")
        store = Store(os.path.join(self.folder, "came.db"))
        store.add("there", "x")
        store.set_setting("sync_on", "1")
        store.set_setting("sync_me", '{"id": "the computer"}')
        store.set_setting("retention", "85")
        store.db.close()
        its = self.ask("look_into", name="came.db")
        self.assertEqual((its["cards"], its["now"]["cards"]), (1, 1))
        self.assertEqual(self.ask("go_back", name="came.db")["total"], 1)
        self.assertEqual([c["front"] for c in self.ask("find")["cards"]], ["there"])
        self.assertEqual([self.store.setting(k) for k in ("sync_on", "sync_me", "retention")], ["0", "", "85"])
        self.assertFalse(os.path.exists(os.path.join(self.folder, "came.db")))
        # and what was here can be had back
        before = next(c for c in self.ask("copies") if c["why"] == "before going back to a copy")
        self.ask("go_back", name=before["name"])
        self.assertEqual([c["front"] for c in self.ask("find")["cards"]], ["here"])

    def test_something_else_is_refused(self):
        self.add("here")
        with open(os.path.join(self.folder, "came.db"), "wb") as f:
            f.write(b"a letter to somebody" * 100)
        self.assertIn("isn’t a copy", self.ask("look_into", name="came.db")["trouble"])
        with closing_after(sqlite3.connect(os.path.join(self.folder, "came.db.2"))) as db:
            db.execute("CREATE TABLE something (x)")
        os.replace(os.path.join(self.folder, "came.db.2"), os.path.join(self.folder, "came.db"))
        self.assertIn("trouble", self.ask("look_into", name="came.db"))
        self.assertEqual(self.ask("find")["total"], 1)

    def test_a_copy_outside_the_folder_cannot_be_named(self):
        self.assertEqual(os.path.dirname(self.phone.cards._copy("../../elsewhere.db")), self.phone.cards.copies_folder)

    def test_only_the_last_few_of_your_own_stay(self):
        self.add("one")
        for n in range(5):
            with mock.patch.object(time, "strftime", lambda f, *a, n=n: f"-2026010{n + 1}-120000.db"):
                self.store.backup(self.phone.cards.copies_folder)
        self.ask("copy")
        mine = [n for n in os.listdir(self.phone.cards.copies_folder) if phone_cards.MINE.fullmatch(n)]
        self.assertEqual(len(mine), phone_cards.MINE_KEPT)

    def test_the_daily_copy(self):
        self.ask("daily_copy")                          # (there's nothing to copy)
        self.assertEqual(self.ask("copies"), [])
        self.add("one")
        done = []
        with mock.patch.object(backups, "make_in_background", lambda path, folder, then: done.append(backups.make(path, folder))):
            self.ask("daily_copy")
            self.ask("daily_copy")
        self.assertEqual((bool(done[0]), done[1]), (True, None), "nothing had changed")


class closing_after:
    """Commits and closes a database."""

    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, *_):
        self.db.commit()
        self.db.close()


class AheadTest(PhoneTest):
    """How many cards there'll be, for the Android app's reminders and its widget."""

    def ahead(self, now: float, at: str = "18:00") -> list[list[int]]:
        with mock.patch("time.time", return_value=now):
            answer = json.loads(self.phone.ask("ahead", json.dumps({"at": at})))
            while self.phone.go_on() is not None:
                pass
        its = json.loads(self.phone.said())[-1]
        self.assertEqual(its["n"], answer["later"])
        return its["ok"]

    def test_the_coming_days(self):
        noon = time.mktime((2026, 12, 26, 12, 0, 0, 0, 0, -1))
        self.store.set_setting("new_per_day", "2")
        for n in range(5):
            self.store.add(f"λόγος {n}", str(n), "Greek")
        for card, days in ((1, 0.1), (2, 1), (3, 1), (4, 40)):
            self.store.q("UPDATE cards SET state = 'review', due = ? WHERE id = ?", (noon + days * 86400, card))
        its = self.ahead(noon)
        self.assertEqual(its[0], [int(noon), 1])                        # one is new, and there's room for it today
        self.assertEqual([t for t, _ in its], sorted({t for t, _ in its}))
        evening = {time.strftime("%d.%m. %H:%M", time.localtime(t)): n for t, n in its}
        self.assertEqual([evening[d] for d in ("26.12. 18:00", "27.12. 18:00", "28.12. 18:00", "25.01. 18:00")], [2, 4, 4, 4])
        self.assertEqual(evening["26.12. 15:00"], 2)                    # (every few hours on the first days)
        self.assertLess(len(its), 60)
        self.assertEqual(dict(map(tuple, its))[int(noon + 6 * 3600)], 2)

    def test_the_time_that_was_chosen(self):
        noon = time.mktime((2026, 12, 26, 12, 0, 0, 0, 0, -1))
        its = [time.strftime("%H:%M", time.localtime(t)) for t, _ in self.ahead(noon, "07:45")]
        self.assertEqual(its.count("07:45"), 30)                        # (today's is over)
        self.store.add("λόγος", "word", "Greek")
        self.assertEqual({n for _, n in self.ahead(noon)}, {1})
        self.store.db.execute("INSERT INTO paused_decks (name) VALUES ('Greek')")
        self.assertEqual({n for _, n in self.ahead(noon)}, {0})


class PopUpsTest(PhoneTest):
    """The cards that the Android app brings up by itself, and the answers it brings back."""

    def setUp(self):
        super().setUp()
        self.now = time.mktime((2026, 12, 26, 12, 0, 0, 0, 0, -1))
        for n in range(6):
            self.store.add(f"λόγος {n}", str(n), "Greek")
        for card, days in ((1, -2), (2, -3), (3, 1), (4, 30)):
            its, then = self.store.get(card), self.now - 9 * 86400
            self.store.save_review(its, self.store.after_answer(its, 7, then), 7)
            self.store.q("UPDATE cards SET due = ? WHERE id = ?", (self.now + days * 86400, card))
        self.store.set_setting("new_per_day", "1")

    def at(self, now: float, what: str, **its):
        with mock.patch("time.time", return_value=now):
            return json.loads(self.phone.ask(what, json.dumps(its)))

    def cards(self) -> list[list[str]]:
        text = self.at(self.now, "pop_ups")
        return [c.split(phone_cards.PART) for c in text.split(phone_cards.CARD)] if text else []

    def test_which_there_are(self):
        its = self.cards()
        self.assertEqual([c[2] for c in its], ["λόγος 1", "λόγος 0", "λόγος 4", "λόγος 2"])      # (waiting longest, one new, tomorrow's)
        self.assertEqual({len(c) for c in its}, {9})
        self.assertEqual(int(its[-1][1]), int(self.now + 86400))
        self.assertEqual(its[0][5:], [self.store.previews(self.store.get(2), self.now)[n] for n in (2, 5, 7, 10)])
        self.store.set_card_images(2, {"back": PNG})
        self.store.set_off([1], True)
        self.assertEqual([c[2] for c in self.cards()], ["λόγος 4", "λόγος 2"])

    def test_tomorrow_s_new_ones(self):
        its = self.store.get(5)
        self.store.save_review(its, self.store.after_answer(its, 7, self.now - 60), 7)      # (today's is done)
        self.assertEqual([c[2] for c in self.cards() if int(c[1]) > self.now], ["λόγος 5", "λόγος 2", "λόγος 4"])

    def test_an_answer_counts_from_when_it_was_given(self):
        uid, at = self.store.get(1).uid, self.now - 3 * 3600
        right = self.store.after_answer(self.store.get(1), 7, at)
        its = self.at(self.now, "popped", answers=[[uid, 7, at]])
        self.assertEqual(self.store.get(1).sched, right)
        self.assertEqual((its["answered"], its["due"]), (1, 2))
        self.at(self.now, "popped", answers=[[uid, 7, at]])             # (told again, as the first time wasn't heard)
        self.assertEqual(self.store.q("SELECT COUNT(*) FROM reviews WHERE card_id = 1").fetchone()[0], 2)
        self.assertEqual(self.at(self.now, "undo")["card"]["id"], 1)
        self.assertEqual(self.store.get(1).sched.reps, 1)

    def test_forgotten_and_known_again(self):
        uid = self.store.get(1).uid
        self.at(self.now, "popped", answers=[[uid, 2, self.now - 3000], [uid, 7, self.now - 1200]])
        its = self.store.get(1).sched
        self.assertEqual((its.reps, its.lapses, its.state, its.last_review), (3, 1, "review", self.now - 1200))

    def test_answered_on_the_computer_since(self):
        """Then both count, as if each had been known of in time."""
        uid, first, then = self.store.get(1).uid, self.now - 7200, self.now - 3600
        self.at(first, "popped", answers=[[uid, 2, first]])
        self.at(then, "popped", answers=[[uid, 7, then]])
        right, trail = self.store.get(1).sched, self.store.q("SELECT ts, rating, prev_state, stability, difficulty FROM reviews "
                                                             "WHERE card_id = 1 ORDER BY ts").fetchall()
        for _ in range(2):
            self.at(self.now, "undo")
        self.at(then, "popped", answers=[[uid, 7, then]])               # what came from the computer
        self.at(self.now, "popped", answers=[[uid, 2, first]])          # and only now the one before it
        self.assertEqual(self.store.get(1).sched, right)
        self.assertEqual([tuple(r) for r in self.store.q("SELECT ts, rating, prev_state, stability, difficulty FROM reviews "
                                                         "WHERE card_id = 1 ORDER BY ts")], [tuple(r) for r in trail])

    def test_nothing_goes_wrong_with_odd_ones(self):
        uid = self.store.get(1).uid
        before = self.store.q("SELECT COUNT(*) FROM reviews").fetchone()[0]
        self.at(self.now, "popped", answers=[["nobody", 7, self.now], [uid, 0, self.now], [uid, 99, self.now]])
        self.assertEqual(self.store.q("SELECT COUNT(*) FROM reviews").fetchone()[0], before)
        self.at(self.now, "popped", answers=[[uid, 7, self.now + 9e6]])                     # (the phone's clock was wrong)
        self.assertEqual(self.store.get(1).sched.last_review, self.now)


class NamesTest(unittest.TestCase):
    def test_every_question_is_a_method(self):
        for name in CARDS:
            self.assertTrue(getattr(Cards, name).__doc__, name)

    @unittest.skipIf(IN_BROWSER, "the pages are read where they're written")
    def test_the_pages_import_what_they_use_of_each_other(self):
        texts = {}
        for path in glob.glob(os.path.join(build_phone.PHONE, "*.js")):
            with open(path, encoding="utf-8") as f:
                texts[os.path.basename(path)] = f.read()
        shared = {name for text in texts.values() for name in re.findall(r"^export (?:async )?(?:function|const) (\w+)", text, re.M)}
        for file, text in texts.items():
            code = re.sub(r"//.*|/\*[\s\S]*?\*/|'(?:[^'\\\n]|\\.)*'", "", text)
            # what's imported, or made in the file itself: by name, as what a function is given, or as a method
            there = {x for its in re.findall(r"^import \{([^}]*)\}", text, re.M) for x in re.findall(r"\w+", its)}
            for made in (r"\b(?:const|let|function)\s+(\w+)", r"[({,]\s*(\w+)\s*(?=[,)}=:])", r"(?:^|[{,])\s*(?:static |async )*(\w+)(?=\(.*\) \{)"):
                there |= set(re.findall(made, code, re.M))
            used = set(re.findall(r"(?<![\w.])(\w+)\(", code))
            self.assertEqual((used & shared) - there, set(), file)

    @unittest.skipIf(IN_BROWSER, "the pages are read where they're written")
    def test_the_pages_ask_only_what_there_is(self):
        folder = build_phone.PHONE
        known = {*CARDS, *TEXTS, *LIBRARY, *READING, *SEARCH, *USES, *TOGETHER, *LETTERS, *FORMS, *SENTENCES, *SCANSION, *BOTH, *WEEKS, *WRITING,
                 *NOTES, *GRAPHS} | {"start", "came", "typed", "english", "entry"}
        for name in os.listdir(folder):
            if name.endswith(".js") and name != "worker.js":
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    asked = set(re.findall(r"\bask\('(\w+)'|asking\('[^']+', '(\w+)'|\bgo\('(\w+)'|act\('(\w+)'", f.read()))
                self.assertEqual({x for its in asked for x in its if x} - known, set(), name)


if __name__ == "__main__":
    unittest.main()
