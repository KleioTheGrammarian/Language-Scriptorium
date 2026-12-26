"""One device's part of the shared folder in a file, to be carried over (core/sync_file.py).

Run with:  python -m unittest tests.test_sync_file -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
import zlib
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.core import sync, sync_file
from scriptorium.core.sync_file import NotOne
from tests.computers import ILIAD, Desk, contents


class Case(unittest.TestCase):
    """Two computers that see no folder in common."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.a, self.b = Desk(tmp.name, "Phone"), Desk(tmp.name, "Desk")
        for desk in (self.a, self.b):
            self.addCleanup(desk.stop)
            desk.turn_on(os.path.join(desk.dir, "step"))

    def file(self, desk: Desk, name: str = "its.zip") -> str:
        """What this one has, in a file."""
        desk.sync()
        path = os.path.join(self.dir, name)
        sync_file.pack(desk.step.folder, desk.step.me[0], path)
        return path

    def carry(self, one: Desk, other: Desk) -> list[str]:
        """Take a file from one to the other: whose it was."""
        its = sync_file.unpack(self.file(one), other.step.folder, other.step.me[0])
        other.sync()
        return [c.name for c in its]

    def changed(self, path: str, how) -> str:
        """A file as it is after how(name, data) -> (name, data), or None to leave it out."""
        out = os.path.join(self.dir, "changed.zip")
        with zipfile.ZipFile(path) as was, zipfile.ZipFile(out, "w") as z:
            for name in was.namelist():
                if its := how(name, was.read(name)):
                    z.writestr(*its)
        return out

    def no(self, path: str, says: str):
        """It isn't taken, and nothing has come of it."""
        before = [c.name for c in sync.computers(self.b.step.folder)]
        with self.assertRaisesRegex(NotOne, says):
            sync_file.unpack(path, self.b.step.folder, self.b.step.me[0])
        self.assertEqual([c.name for c in sync.computers(self.b.step.folder)], before)


class ThereAndBackTest(Case):
    def test_both_come_to_the_same(self):
        its = self.a.card("ὁ λόγος", "word")
        self.a.answer(its, 3, 1_790_000_100.0)
        self.a.note(ILIAD, 3, "wrath")
        self.a.cutout(1)
        self.b.card("ὁ νόμος", "law")
        self.b.quote(ILIAD, 5)
        self.assertEqual(self.carry(self.a, self.b), ["Phone"])
        self.assertEqual(self.carry(self.b, self.a), ["Desk"])
        self.assertEqual(contents(self.a), contents(self.b))
        self.assertEqual(len(contents(self.a)["cards"]), 2)
        self.assertEqual(len(contents(self.a)["cutouts"]), 1)

    def test_again_and_again(self):
        its = self.a.card("ὁ λόγος", "word")
        self.carry(self.a, self.b)
        old = shutil.copy(self.file(self.b), os.path.join(self.dir, "old.zip"))
        self.a.store.delete([self.a.id_of(its)])
        self.a.card("ὁ νόμος", "law")
        for _ in range(2):                              # (the second time there's nothing new in it)
            self.carry(self.a, self.b)
            self.carry(self.b, self.a)
        self.assertEqual(contents(self.a), contents(self.b))
        self.assertEqual([c["front"] for c in contents(self.a)["cards"].values()], ["ὁ νόμος"])
        sync_file.unpack(old, self.a.step.folder, self.a.step.me[0])        # an older file doesn't bring back what was there then
        self.a.sync()
        self.assertEqual([c["front"] for c in contents(self.a)["cards"].values()], ["ὁ νόμος"])

    def test_the_whole_folder_in_a_file_of_somebody_s_own(self):
        self.a.card("ὁ λόγος", "word")
        self.carry(self.a, self.b)
        for start, slash in (("", "/"), ("My things/", "/"), ("", "\\")):
            with self.subTest(start=start, slash=slash):
                path, up = os.path.join(self.dir, "all.zip"), os.path.dirname(self.b.step.folder)
                with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                    for folder, _, names in os.walk(self.b.step.folder):
                        for name in names:
                            its = start + os.path.relpath(os.path.join(folder, name), up).replace(os.sep, "/")
                            z.write(os.path.join(folder, name), its.replace("/", slash))
                there = os.path.join(self.dir, f"new {start.strip('/')}{ord(slash)}", sync.FOLDER)
                os.makedirs(there)
                self.assertEqual(sorted(c.name for c in sync_file.unpack(path, there)), ["Desk", "Phone"])
                shutil.rmtree(there)
                os.makedirs(there)
                self.assertEqual([c.name for c in sync_file.unpack(path, there, self.a.step.me[0])], ["Desk"])     # (not its own)

    def test_only_what_is_in_use(self):
        self.a.card("ὁ λόγος", "word")
        self.a.sync()
        self.a.card("ὁ νόμος", "law")
        path = self.file(self.a)
        with zipfile.ZipFile(path) as z:
            index = json.loads(z.read(next(n for n in z.namelist() if n.endswith(sync.INDEX))))
            pieces = {n.rpartition("/")[2] for n in z.namelist() if f"/{sync.PIECES}/" in n}
        self.assertEqual(pieces, set(index["pieces"].values()))


class NotesTest(Case):
    """Your notes and graphs go along."""

    def carry(self, one: Desk, other: Desk, **how) -> dict[str, str]:
        """Take a file from one to the other, with its notes: what's there then."""
        one.sync()
        one.sync_notes()
        sync_file.unpack(self.file(one, **how), other.step.folder, other.step.me[0])
        other.sync()
        other.sync_notes()
        return other.notes_there()

    def test_there_and_back(self):
        self.a.write("Homer/Iliad.md", "from the phone")
        self.b.write("Latin.md", "from the desk")
        self.assertEqual(self.carry(self.a, self.b), {"Homer/Iliad.md": "from the phone", "Latin.md": "from the desk"})
        self.assertEqual(self.carry(self.b, self.a), self.b.notes_there())
        self.b.write("Homer/Iliad.md", "changed at the desk")
        self.b.book.delete("Latin.md")
        old = shutil.copy(self.file(self.a), os.path.join(self.dir, "old.zip"))
        self.assertEqual(self.carry(self.b, self.a), {"Homer/Iliad.md": "changed at the desk"})
        self.carry(self.a, self.b)
        sync_file.unpack(old, self.b.step.folder, self.b.step.me[0])        # (an older file doesn't bring back what was there then)
        self.b.sync_notes()
        self.assertEqual(self.b.notes_there(), {"Homer/Iliad.md": "changed at the desk"})

    def test_what_only_another_has_written_down_goes_along(self):
        """A file that's in the folder already isn't put there again. A third device has only what's in the file."""
        self.b.write("x.md", "from the desk")
        self.carry(self.b, self.a)
        self.a.sync_notes()
        third = Desk(self.dir, "Tablet")
        self.addCleanup(third.stop)
        third.turn_on(os.path.join(third.dir, "step"))
        self.assertEqual(self.carry(self.a, third, name="third.zip"), {"x.md": "from the desk"})

    def test_large_ones_stay(self):
        self.a.write("x.md", "small")
        self.a.book.write("Pictures/large.png", os.urandom(5000))
        with mock.patch.object(sync_file, "LARGE", 4000):
            self.assertEqual(self.carry(self.a, self.b), {"x.md": "small"})
        self.assertFalse(self.b.book.exists("Pictures/large.png"))
        self.assertEqual(self.carry(self.a, self.b), {"x.md": "small"})
        self.assertTrue(self.b.book.exists("Pictures/large.png"))

    def test_something_else_than_it_says(self):
        self.a.write("x.md", "one")
        self.a.sync_notes()
        its = self.file(self.a)
        self.no(self.changed(its, lambda n, d: (n, zlib.compress(b"two") if "/notes/" in n else d)), "damaged")
        self.no(self.changed(its, lambda n, d: (n, d[:-3] if "/notes/" in n else d)), "damaged")
        self.no(self.changed(its, lambda n, d: (n, b"{}" if n.endswith("notes.list") else d)), "damaged")
        self.assertEqual(self.b.notes_there(), {})


class FromOutsideTest(Case):
    def setUp(self):
        super().setUp()
        self.a.card("ὁ λόγος", "word")
        self.its = self.file(self.a)

    def test_what_isn_t_one(self):
        with open(self.its, "rb") as f:
            whole = f.read()
        for name, data in (("text", b"hello"), ("nothing", b""), ("cut", whole[:-300])):
            with self.subTest(name), open(os.path.join(self.dir, name), "wb") as f:
                f.write(data)
            self.no(os.path.join(self.dir, name), "isn’t a file that Scriptorium made")
        with zipfile.ZipFile(os.path.join(self.dir, "other.zip"), "w") as z:
            z.writestr("photos/me.png", b"\x89PNG")
        self.no(os.path.join(self.dir, "other.zip"), "isn’t a file that Scriptorium made")
        self.no(self.file(self.b, "mine.zip"), "from this device itself")

    def test_a_piece_that_s_missing_or_not_what_it_says(self):
        self.no(self.changed(self.its, lambda n, d: None if f"/{sync.PIECES}/" in n else (n, d)), "missing")
        self.no(self.changed(self.its, lambda n, d: (n, b"x" + d if f"/{sync.PIECES}/" in n else d)), "damaged")
        self.no(self.changed(self.its, lambda n, d: (n, b"{}" if n.endswith(sync.INDEX) else d)), "damaged")
        other = self.changed(self.its, lambda n, d: (n.replace(self.a.step.me[0], "0" * 8), d))
        self.no(other, "damaged")                       # (it says it's from another than the folder's name does)

    def test_nothing_is_put_anywhere_else(self):
        def also(name, data):
            return (name, data)
        path = self.changed(self.its, also)
        whose = f"Phone-{self.a.step.me[0]}"
        with zipfile.ZipFile(path, "a") as z:
            for bad in ("../../up.txt", f"{sync.FOLDER}/../out.txt", f"{sync.FOLDER}/{whose}/pieces/../../../out.txt",
                        f"{sync.FOLDER}/{whose}/pieces/readme.txt", f"{sync.FOLDER}/{whose}/other.list", "/etc/out.txt",
                        f"{sync.FOLDER}/{whose}/run.exe", f"{sync.FOLDER}/..-0123abcd/index.json", "C:/out.txt"):
                z.writestr(bad, b"{}")
        before = {os.path.join(d, f) for d, _, fs in os.walk(self.dir) for f in fs}
        try:
            sync_file.unpack(path, self.b.step.folder, self.b.step.me[0])
        except NotOne:
            pass
        news = {os.path.join(d, f) for d, _, fs in os.walk(self.dir) for f in fs} - before
        its = os.path.join(self.b.step.folder, whose)
        self.assertTrue(news)
        self.assertEqual({p for p in news if not p.startswith(its + os.sep)}, set())
        self.assertEqual({os.path.basename(p) for p in news if len(os.path.basename(p)) != 64}, {sync.INDEX})

    def test_one_that_s_far_too_large(self):
        path = os.path.join(self.dir, "large.zip")
        whose = f"{sync.FOLDER}/Phone-{self.a.step.me[0]}"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"{whose}/{sync.INDEX}", b" " * (sync_file.LARGEST + 1))
        self.no(path, "too large")

    def test_broken_off_it_can_be_done_again(self):
        steps = sync_file.unpacking(self.its, self.b.step.folder, self.b.step.me[0])
        next(steps)
        next(steps)
        steps.close()
        self.assertEqual([c.name for c in sync.computers(self.b.step.folder)], ["Desk"])
        self.assertEqual([c.name for c in sync_file.unpack(self.its, self.b.step.folder, self.b.step.me[0])], ["Phone"])
        self.b.sync()
        self.assertEqual(len(contents(self.b)["cards"]), 1)


if __name__ == "__main__":
    unittest.main()
