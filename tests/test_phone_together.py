"""The phone and a computer in step (scriptorium/phone/together.py): a phone, and made-up computers beside it (computers.py).
Dropbox, and the page about all this, are tested in a browser (tests/in_browser/test_app.js).

Run with:  python -m unittest tests.test_phone_together -v """
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.core import sync, sync_file
from scriptorium.phone import together
from scriptorium.phone.asked import Phone
from scriptorium.turns import TURNS
from tests.computers import Desk


class TogetherTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.phone = self.new_phone("phone")
        self.desk = Desk(tmp.name, "Desk")
        self.addCleanup(self.desk.stop)
        self.desk.turn_on(os.path.join(self.desk.dir, "shared"))

    def new_phone(self, name: str) -> Phone:
        folder = os.path.join(self.dir, name)
        os.makedirs(folder)
        its = Phone(folder)
        its.cards.store.set_setting("new_per_day", "500")
        self.addCleanup(lambda: (its.cards.close(), its.notes.close(), its.reading.library.db and its.reading.library.db.close()))
        its.cards.store.db.execute("PRAGMA journal_mode = TRUNCATE")    # (as in a browser: nobody reads there beside a writer)
        return its

    def ask(self, what: str, phone: Phone | None = None, between=lambda: None, **its):
        """Its answer, at once or in small steps. between: called between them."""
        phone = phone or self.phone
        answer = json.loads(phone.ask(what, json.dumps(its)))
        if not isinstance(answer, dict) or set(answer) != {"later"} or answer["later"] is True:
            return answer
        while TURNS.go_on(0) is not None:               # (a step at a time, however quick it is here)
            between()
        said = json.loads(phone.said())[-1]
        if "no" in said:
            raise RuntimeError(said["no"])
        return said["ok"]

    def card(self, front: str, back: str = "meaning", phone: Phone | None = None) -> int:
        return self.ask("save", phone, front=front, back=back, deck="Mine", sure=True)["id"]

    def cards(self, phone: Phone | None = None) -> dict[str, str]:
        return dict(tuple(r) for r in (phone or self.phone).cards.store.q("SELECT front, back FROM cards"))

    def on_the_desk(self) -> dict[str, str]:
        return dict(tuple(r) for r in self.desk.store.q("SELECT front, back FROM cards"))

    def bring(self, phone: Phone | None = None) -> list[str]:
        """A file from the computer is opened on the phone."""
        self.desk.sync()
        its = phone or self.phone
        sync_file.pack(self.desk.step.folder, self.desk.step.me[0], os.path.join(its.cards.folder, together.CAME))
        return [c["name"] for c in self.ask("step_bring", its)]

    def take(self, phone: Phone | None = None) -> list[str]:
        """And one from the phone on the computer."""
        its = self.ask("step_file", phone)
        path = os.path.join((phone or self.phone).cards.folder, its["path"])
        out = [c.name for c in sync_file.unpack(path, self.desk.step.folder, self.desk.step.me[0])]
        self.desk.sync()
        return out

    # ------------------------------------------------------------ the first time
    def test_nothing_unless_it_s_turned_on(self):
        its = self.ask("step_state")
        self.assertEqual((its["on"], its["name"], its["mine"], its["others"], its["changed"]), (False, "Phone", "", [], False))
        self.assertEqual(self.ask("step_kept"), [])

    def test_what_it_s_called(self):
        self.assertEqual(self.ask("step_name", name=" Pixel / 9: mine ")["name"], "Pixel 9 mine")
        self.assertEqual(self.ask("step_name", name="  ")["name"], "Pixel 9 mine")
        self.ask("step_begin")
        self.assertRegex(self.ask("step_state")["mine"], r"^Pixel 9 mine-[0-9a-f]{8}$")
        self.assertEqual(self.ask("step_name", name="Other")["name"], "Pixel 9 mine")       # (the others know it by that now)
        self.assertEqual(self.take(), ["Pixel 9 mine"])

    def test_it_shows_what_would_be_put_together(self):
        self.card("ὁ λόγος", "word")
        self.card("ὁ νόμος", "law")
        self.desk.card("ἡ ὁδός", "way")
        self.assertEqual(self.bring(), ["Desk"])
        its = self.ask("step_look")
        self.assertEqual((its["here"]["cards"], its["others"][0]["counts"]["cards"], its["together"]["cards"]), (2, 1, 3))
        self.assertEqual((its["differ"], its["deleted"], its["waiting"], its["newer"]), (0, 0, [], []))
        self.assertEqual(len(self.cards()), 2)
        self.assertFalse(self.ask("step_state")["on"])
        self.assertIn("cards", self.ask("step_begin")["changed"])
        self.assertEqual(len(self.cards()), 3)
        self.assertTrue(any(n.startswith("cards-before-in-step") for n in os.listdir(self.phone.cards.copies_folder)))
        self.assertEqual([c["name"] for c in self.ask("step_state")["others"]], ["Desk"])

    def copied(self, phone: Phone, known: bool):
        """A copy of the computer's cards is opened on a phone. known: also what was the same on all when it was made."""
        path = os.path.join(phone.cards.folder, "came.db")
        self.desk.store.db.execute("VACUUM INTO ?", (path,))
        if not known:
            db = sqlite3.connect(path)
            db.execute("DELETE FROM sync_state")
            db.commit()
            db.close()
        self.ask("go_back", phone, name="came.db")

    def test_which_side_counts(self):
        """The same card is on both, from a copy, and says something else on each."""
        self.desk.card("ὁ λόγος", "word")
        for n, (mine, says) in enumerate(((False, "word"), (True, "speech"))):
            with self.subTest(mine=mine):
                phone = self.new_phone(str(n))
                self.copied(phone, known=False)
                its = phone.cards.store.q("SELECT id FROM cards").fetchone()[0]
                self.ask("save", phone, card=its, front="ὁ λόγος", back="speech", deck="Greek")
                self.bring(phone)
                self.assertEqual(self.ask("step_look", phone)["differ"], 1)
                self.ask("step_begin", phone, mine=mine)
                self.assertEqual(self.cards(phone), {"ὁ λόγος": says})

    def test_a_copy_that_knows_when_they_were_the_same(self):
        """Then it's known who changed something since, and nothing has to be asked."""
        self.desk.card("ὁ λόγος", "word")
        self.desk.sync()
        self.copied(self.phone, known=True)
        self.ask("save", card=self.phone.cards.store.q("SELECT id FROM cards").fetchone()[0], front="ὁ λόγος", back="speech",
                 deck="Greek")
        self.bring()
        self.assertEqual(self.ask("step_look")["differ"], 0)
        self.take()
        self.assertEqual((self.cards(), self.on_the_desk()), ({"ὁ λόγος": "speech"}, {"ὁ λόγος": "speech"}))

    # ------------------------------------------------------------ and from then on
    def test_what_s_done_on_one_comes_to_the_other(self):
        its = self.card("ὁ λόγος", "word")
        self.assertEqual(self.take(), ["Phone"])
        self.assertEqual(self.on_the_desk(), {"ὁ λόγος": "word"})
        uid = self.desk.store.q("SELECT uid FROM cards").fetchone()[0]
        self.desk.answer(uid, 3, sync.time.time())
        self.desk.card("ὁ νόμος", "law")
        self.assertFalse(self.ask("step_state")["changed"])
        self.bring()
        self.assertIn("cards", self.ask("step_round")["changed"])
        self.assertEqual(self.cards(), {"ὁ λόγος": "word", "ὁ νόμος": "law"})
        self.assertEqual(self.phone.cards.store.get(its).sched.reps, 1)
        self.ask("delete", card=its)
        self.assertTrue(self.ask("step_state")["changed"])
        self.take()
        self.assertEqual(self.on_the_desk(), {"ὁ νόμος": "law"})

    def test_answers_from_both(self):
        its = self.card("ὁ λόγος", "word")
        self.take()
        uid = self.desk.store.q("SELECT uid FROM cards").fetchone()[0]
        self.desk.answer(uid, 3, sync.time.time() - 60)
        self.ask("answer", card=its, rating=3, reps=0)
        self.bring()
        self.take()
        stores = self.phone.cards.store, self.desk.store
        self.assertEqual([store.q("SELECT COUNT(*) FROM reviews").fetchone()[0] for store in stores], [2, 2])
        both = [store.q("SELECT due, stability, reps FROM cards").fetchone() for store in stores]
        self.assertEqual(tuple(both[0]), tuple(both[1]))

    def test_changed_on_both(self):
        its = self.card("ὁ λόγος", "word")
        self.take()
        store = self.desk.store
        self.ask("save", card=its, front="ὁ λόγος", back="speech", deck="Mine")
        self.ask("step_round")
        store.update_text(store.q("SELECT id FROM cards").fetchone()[0], "ὁ λόγος", "account", "Mine")
        self.bring()
        self.ask("step_round")
        self.assertEqual(self.cards(), {"ὁ λόγος": "account"})
        kept = self.ask("step_kept")
        said = [[k[x] for x in ("kind", "name", "text", "computer")] for k in kept]
        self.assertEqual(said, [["cards", "ὁ λόγος", "speech", "Phone"]])
        self.assertEqual(self.ask("step_state")["kept"], 1)
        self.assertEqual(self.ask("step_forget", ids=[kept[0]["id"]]), [])

    def test_a_text_of_your_own(self):
        urn = self.ask("keep_own", text="λόγος καὶ λόγος", title="Two words", author="", lang="grc", verse=False)
        self.ask("read_own", urn=urn)
        self.take()
        other = self.new_phone("other")
        self.bring(other)
        self.ask("step_begin", other)
        self.assertEqual(self.ask("unread", other), [{"urn": urn, "title": "Two words"}])
        self.ask("read_own", other, urn=urn)
        self.assertEqual([t["urn"] for t in other.reading.library.works()], [urn])
        self.take(other)
        self.ask("forget_own", urn=urn)
        self.take()
        self.bring(other)
        self.ask("step_round", other)
        self.assertEqual(self.ask("unread", other), [])
        self.assertEqual(other.reading.library.works(), [])             # (it's gone from its Library too)

    def test_texts_that_are_only_on_the_computer(self):
        self.bring()
        self.ask("step_begin")
        self.assertEqual(self.ask("step_state")["texts"], sorted(w["urn"] for w in self.desk.library.works()))

    def test_something_done_while_it_s_working(self):
        """At every pause somebody may answer a card: it's never refused, and never lost."""
        for n in range(30):
            self.desk.card(f"λόγος {n}", str(n))
        ids = [self.card(f"νόμος {n}", str(n)) for n in range(120)]
        self.bring()
        left, store = list(ids), self.phone.cards.store
        count = [0]

        def between():
            count[0] += 1
            if count[0] % 4 == 1 and left and count[0] < 60:
                self.ask_now("answer", card=left.pop(), rating=3, reps=0)
        self.assertNotIn("later", self.ask("step_begin", between=between))
        answered = 120 - len(left)
        self.assertGreater(answered, 3)
        self.assertEqual(store.q("SELECT COUNT(*) FROM reviews").fetchone()[0], answered)
        self.assertEqual(len(self.cards()), 150)
        self.take()
        self.assertEqual(self.desk.store.q("SELECT COUNT(*) FROM reviews").fetchone()[0], answered)

    def ask_now(self, what: str, **its):
        return json.loads(self.phone.ask(what, json.dumps(its)))

    # ------------------------------------------------------------ what can go wrong
    def test_not_everything_has_arrived(self):
        self.desk.card("ὁ λόγος", "word")
        self.bring()
        self.ask("step_begin")
        before = next(c for c in sync.computers(self.desk.step.folder) if c.name == "Desk").pieces
        self.desk.card("ὁ νόμος", "law")
        self.bring()
        there = next(c for c in sync.computers(sync.the_folder(os.path.join(self.phone.cards.folder, together.FOLDER)))
                     if c.name == "Desk")
        piece = os.path.join(there.folder, sync.PIECES, next(s for name, s in there.pieces.items() if before.get(name) != s))
        shutil.move(piece, piece + ".away")
        self.assertEqual(self.ask("step_round")["waiting"], ["Desk"])
        self.assertEqual(self.ask("step_state")["waiting"], ["Desk"])
        shutil.move(piece + ".away", piece)
        self.assertEqual(self.ask("step_round")["waiting"], [])
        self.assertEqual(len(self.cards()), 2)

    def test_an_older_copy_put_back(self):
        """One that the app made beside it, not one that somebody opened: that's as if the phone were new."""
        self.card("ὁ λόγος", "word")
        self.ask("step_begin")
        self.phone.cards.close()
        for name in ("one", "two"):
            shutil.copy(self.phone.cards.path, os.path.join(self.dir, name))
        self.card("ὁ νόμος", "law")
        self.take()
        for name, back, left in (("one", "theirs", 2), ("two", "mine", 1)):
            with self.subTest(back=back):
                self.phone.cards.close()
                shutil.copy(os.path.join(self.dir, name), self.phone.cards.path)
                self.assertEqual(self.ask("step_round"), {"older": True})
                self.assertEqual(self.ask("step_file"), {"older": True})
                self.assertNotIn("older", self.ask("step_round", back=back))
                self.assertEqual(len(self.cards()), left)
                self.take()
                self.assertEqual(len(self.on_the_desk()), left)

    def test_a_copy_of_its_own_is_opened(self):
        """It's still the same phone, and asks what counts."""
        self.card("ὁ λόγος", "word")
        name = self.ask("copy")["name"]                 # (from before it was ever turned on)
        self.take()
        self.card("ὁ νόμος", "law")
        self.take()
        its = self.ask("step_state")["mine"]
        for back, left in (("theirs", 2), ("mine", 1)):
            with self.subTest(back=back):
                self.ask("go_back", name=name)
                self.assertEqual((self.ask("step_state")["on"], self.ask("step_state")["mine"]), (True, its))
                self.assertEqual(self.ask("step_round"), {"older": True})
                self.ask("step_round", back=back)
                self.take()
                self.assertEqual((len(self.cards()), len(self.on_the_desk())), (left, left))
        self.assertEqual([n for n in os.listdir(self.desk.step.folder) if n.startswith("Phone")], [its])

    def test_a_copy_from_the_computer_is_opened(self):
        """While they're in step: what's there comes back, and nothing is deleted anywhere."""
        self.card("ὁ λόγος", "word")
        self.take()
        self.desk.card("ἡ ὁδός", "way")
        self.desk.sync()
        its = self.ask("step_state")["mine"]
        self.copied(self.phone, known=True)
        self.assertEqual(self.ask("step_state")["mine"], its)
        self.desk.card("ὁ νόμος", "law")
        self.bring()
        self.assertNotIn("older", self.ask("step_round"))
        self.take()
        self.assertEqual((len(self.cards()), len(self.on_the_desk())), (3, 3))
        self.assertEqual([n for n in os.listdir(self.desk.step.folder) if n.startswith("Phone")], [its])

    def test_another_name_the_second_time(self):
        self.card("ὁ λόγος", "word")
        self.take()
        its = self.ask("step_state")["mine"]
        self.ask("step_off")
        self.assertEqual(self.ask("step_name", name="Pixel")["name"], "Pixel")
        self.assertEqual(self.take(), ["Pixel"])
        self.assertEqual(self.ask("step_state")["mine"], its)           # (its folder keeps its name)
        self.assertEqual([c.name for c in sync.computers(self.desk.step.folder)], ["Desk", "Pixel"])

    def test_turned_off_and_on_again(self):
        self.card("ὁ λόγος", "word")
        self.take()
        self.assertFalse(self.ask("step_off")["on"])
        self.card("ὁ νόμος", "law")
        self.desk.card("ἡ ὁδός", "way")
        self.bring()
        self.assertEqual(len(self.cards()), 2)
        self.ask("step_begin")
        self.take()
        self.assertEqual(len(self.on_the_desk()), 3)
        self.assertEqual(len([n for n in os.listdir(self.desk.step.folder) if n.startswith("Phone-")]), 1)

    def test_a_file_that_isn_t_one(self):
        path = os.path.join(self.phone.cards.folder, together.CAME)
        with open(path, "wb") as f:
            f.write(b"PK nothing")
        with self.assertRaisesRegex(RuntimeError, "isn’t a file that Scriptorium made"):
            self.ask("step_bring")
        self.assertFalse(os.path.exists(path))

    def test_it_goes_in_small_steps(self):
        for n in range(200):
            self.phone.cards.store.add(f"λόγος {n}", str(n), "Greek")
        steps = []
        self.ask("step_begin", between=lambda: steps.append(1))
        self.assertGreater(len(steps), 20)


if __name__ == "__main__":
    unittest.main()
