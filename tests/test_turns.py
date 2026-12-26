"""Long work in small steps (turns.py), and what a phone's browser can't do (place.py, net.py): here with a clock that's made
up, and with the searches that are written this way. The browser itself: python -m tests.in_browser

Run with:  python -m unittest tests.test_turns -v
"""
import io
import json
import os
import queue
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
from unittest import mock

from scriptorium import net, place, turns
from scriptorium.core import backups
from scriptorium.core.vocab import lemma_unit
from scriptorium.lang.languages import match_key
from scriptorium.production import sentence_reader
from scriptorium.texts import concordance, search, sentences, word_profile
from scriptorium.texts.search import Part, Query
from tests import test_search, test_sentences
from tests.here import IN_BROWSER

LOGOS = match_key("λόγος")


def count(n: int, said: list, name: str = ""):
    """Steps that say each number."""
    for k in range(n):
        said.append(f"{name}{k}")
        yield
    return n


class Clock:
    """Each look at it takes a moment."""

    def __init__(self, moment: float = 0.0):
        self.t, self.moment = 0.0, moment

    def __call__(self) -> float:
        self.t += self.moment
        return self.t


class StepsTest(unittest.TestCase):
    def test_what_it_finds_and_what_it_answers(self):
        def steps():
            yield None
            yield "place", 1
            yield 0
            yield "place", 2
            return "all"
        self.assertEqual(list(turns.told(steps())), [("place", 1), ("place", 2)])
        self.assertEqual(turns.finish(steps()), "all")

    def test_told_to_stop(self):
        stop, said = threading.Event(), []

        def steps():
            try:
                for k in range(9):
                    yield k and ("found", k)
            finally:
                said.append("closed")
        for its in turns.told(steps(), stop):
            said.append(its[1])
            if its[1] == 3:
                stop.set()
        self.assertEqual(said, [1, 2, 3, "closed"])
        self.assertIsNone(turns.finish(steps(), stop))

    def test_whoever_stops_listening_ends_it(self):
        said = []

        def steps():
            try:
                yield "a", 1
                yield "a", 2
            finally:
                said.append("closed")
        its = turns.told(steps())
        next(its)
        its.close()
        self.assertEqual(said, ["closed"])

    def test_a_pause_is_waited_for(self):
        def steps():
            yield 2.5
            return "after it"
        with mock.patch.object(turns.time, "sleep") as sleep:
            self.assertEqual(turns.finish(steps()), "after it")
        sleep.assert_called_once_with(2.5)


class TurnsTest(unittest.TestCase):
    def test_each_has_its_turn(self):
        its, said = turns.Turns(Clock()), []
        a, b = its.begin(count(3, said, "a")), its.begin(count(2, said, "b"))
        self.assertIsNone(its.go_on(1))
        self.assertEqual((said, a.answer, b.answer), (["a0", "b0", "a1", "b1", "a2"], 3, 2))

    def test_only_a_little_at_a_time(self):
        its, said = turns.Turns(Clock(1.0)), []
        its.begin(count(100, said))
        self.assertEqual(its.go_on(5), 0.0, "there's more to do, at once")
        self.assertLess(len(said), 6)

    def test_what_nobody_waits_for_comes_last(self):
        its, said = turns.Turns(Clock()), []
        its.begin(count(2, said, "behind"), behind=True)
        its.begin(count(2, said, "first"))
        its.go_on(1)
        self.assertEqual(said, ["first0", "first1", "behind0", "behind1"])

    def test_waiting(self):
        clock, said = Clock(), []
        its = turns.Turns(clock)

        def later():
            said.append("begun")
            yield 3
            said.append("done")
        its.begin(later())
        its.begin(count(1, said))
        self.assertEqual((its.go_on(1), said), (3.0, ["begun", "0"]))
        self.assertEqual((its.go_on(1), len(said)), (3.0, 2))
        clock.t = 3.0
        self.assertEqual((its.go_on(1), said[-1]), (None, "done"))

    def test_found_done_and_wrong(self):
        its, said = turns.Turns(Clock()), []

        def steps(wrong):
            yield "place", 1
            yield None
            if wrong:
                raise ValueError("no")
            return 7
        for wrong in (False, True):
            its.begin(steps(wrong), "x", said.append, lambda job: said.append((job.answer, str(job.error))))
        its.go_on(1)
        self.assertEqual(said, [("place", 1), ("place", 1), (7, "None"), (None, "no")])

    def test_given_up(self):
        its, said = turns.Turns(Clock()), []
        job = its.begin(count(5, said), done=said.append)
        job.step(its.now)
        job.cancel()
        self.assertEqual((its.go_on(1), said, job.is_alive()), (None, ["0"], False))

    def test_waited_for(self):
        """As a thread is: then it's gone through at once."""
        its, said = turns.Turns(), []
        job = its.begin(count(4, said))
        job.join(20)
        self.assertEqual((job.is_alive(), job.answer, len(said)), (False, 4, 4))

    def test_beside_the_rest(self):
        for browser in (False, True):
            with self.subTest(browser=browser), mock.patch.object(turns, "IN_BROWSER", browser), \
                    mock.patch.object(turns, "TURNS", turns.Turns()):
                if IN_BROWSER and not browser:
                    continue
                said = []
                its = turns.in_background(count(3, said), "x")
                self.assertEqual(isinstance(its, turns.Job), browser)
                its.join(20)
                self.assertEqual((its.is_alive(), said), (False, ["0", "1", "2"]))
                with turns.several(4) as each:
                    self.assertEqual(list(each(str, range(5))), list("01234"))


class SearchesTest(test_search.Base):
    """The searches in turns find what they find in one go."""

    def turns(self, *jobs):
        """Go through these side by side: what each found, and its answer."""
        its, found = turns.Turns(), [[] for _ in jobs]
        done = [its.begin(steps, found=f.append) for steps, f in zip(jobs, found)]
        while its.go_on(0) is not None:
            pass
        for j in done:
            if j.error:
                raise j.error
        return [(f, j.answer) for f, j in zip(found, done)]

    def test_side_by_side(self):
        parsed, q = self.parsed("grc"), Query("grc", (Part("λόγος"),), "sentence", 10, False)
        two = Query("grc", (Part("μή"), Part("λέγω", asked=test_search.SUB)), "within", 5, False)
        every, morphs = self.lib.lemmas(), self.lib.morphs()
        (a, _), (b, _), (c, _), (_, d) = self.turns(
            search.finding(self.path, q, parsed), concordance.searching(self.path, lemma_unit(LOGOS), every, morphs),
            search.finding(self.path, two, parsed), word_profile.profiling(self.path, LOGOS, parsed))
        self.assertEqual(a, list(search.find(self.path, q, parsed)))
        self.assertEqual(b, list(concordance.search(self.path, lemma_unit(LOGOS), every, morphs)))
        self.assertEqual(c, list(search.find(self.path, two, parsed)))
        self.assertEqual(d, word_profile.profile(self.path, LOGOS, parsed))
        self.assertTrue(a and b and c and d.times)

    def test_a_long_search_stops_often(self):
        steps = list(search.finding(self.path, Query("grc", (Part("λόγος"),), "sentence", 10, False), self.parsed("grc")))
        self.assertIn(None, steps)
        self.assertEqual([x for x in steps if x is not None], self.find("λόγος"))


class SentencesTest(test_sentences.ListTest):
    """The list of sentences, made in turns while somebody reads it: the tests of the list, as a phone would make it."""

    def setUp(self):
        for where, name, its in ((turns, "IN_BROWSER", True), (sentences, "PATIENCE", 0), (turns, "TURNS", turns.Turns())):
            p = mock.patch.object(where, name, its)
            p.start()
            self.addCleanup(p.stop)
        super().setUp()

    def test_somebody_is_reading_it(self):
        """What's to be written then waits, instead of keeping everybody waiting."""
        its = sentences.Sentences(self.dir, self.library_path)
        self.addCleanup(its.close)
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA journal_mode = DELETE")
            db.execute("UPDATE texts SET stamp = 'old'")
        db.close()
        reading = sqlite3.connect(self.path)
        reading.execute("BEGIN")
        before = reading.execute("SELECT COUNT(*) FROM sentences").fetchone()
        with mock.patch.object(sentences, "journal", lambda db: db.execute("PRAGMA journal_mode = DELETE")):
            its.bring_up_to_date(1)
            waits = [turns.TURNS.go_on(5) for _ in range(3)]
            self.assertTrue(any(waits), "it's tried again after a while")
            self.assertEqual((its.busy, reading.execute("SELECT COUNT(*) FROM sentences").fetchone()), (True, before))
            reading.close()
            its._thread.join(20)
        self.assertEqual((its.busy, its.error), (False, ""))


class PlaceTest(unittest.TestCase):
    def test_nested_without_end(self):
        for text in ("[" * 100_000, "[" * 100_000 + "]" * 100_000, '{"a":' * 5000 + "1" + "}" * 5000, '[{"a":[' * 300,
                     "[" * 101 + "]" * 101):
            self.assertTrue(place.deeper_than(text, 100), text[:20])
        for text in ("[1,2,[3,{}]]", json.dumps("[" * 9999), "[" * 100 + "]" * 100, '["\\"[[[["]', "]" * 5000, "",
                     json.dumps([[1, {"x": []}]] * 5000)):
            self.assertFalse(place.deeper_than(text, 100), text[:20])

    def test_reading_what_anybody_made(self):
        for browser in (False, True):
            with self.subTest(browser=browser), mock.patch.object(place, "IN_BROWSER", browser):
                self.assertEqual(place.loads('{"a": [1, "[["]}'), {"a": [1, "[["]})
                self.assertEqual(place.loads('["μῆνις"]'.encode("utf-16")), ["μῆνις"])
                with self.assertRaises(ValueError):
                    place.loads("nonsense")
                if browser or not IN_BROWSER:           # (it would be the end of Python)
                    with self.assertRaises(RecursionError):
                        place.loads("[" * 100_000)

    def test_how_databases_are_written(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            for browser, mode in ((False, "wal"), (True, "truncate")):
                if IN_BROWSER and not browser:
                    continue
                with mock.patch.object(place, "IN_BROWSER", browser):
                    db = sqlite3.connect(os.path.join(folder, mode))
                    place.journal(db)
                    self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), (mode,))
                    db.close()


class NetTest(unittest.TestCase):
    @unittest.skipIf(IN_BROWSER, "there the browser does it")
    def test_on_a_computer(self):
        asked = []

        def urlopen(req, timeout):
            asked.append((req.full_url, dict(req.header_items()), timeout))
            return io.BytesIO(b"some text")
        with mock.patch("urllib.request.urlopen", urlopen):
            self.assertEqual(net.fetch("https://x.test/a", {"Accept": "text/plain"}, 5), b"some text")
            self.assertEqual(net.fetch("https://x.test/a", most=4), b"some")
        self.assertEqual(asked, [("https://x.test/a", {"Accept": "text/plain"}, 5), ("https://x.test/a", {}, 120)])

    @unittest.skipUnless(IN_BROWSER, "a browser's own way")
    def test_in_a_browser(self):
        import js
        here = f"{js.location.origin}/what.json"
        whole = net.fetch(here, {"User-Agent": "Scriptorium"})
        self.assertIn("names", json.loads(whole))
        self.assertEqual(net.fetch(here, most=5), whole[:5])
        with self.assertRaises(urllib.error.HTTPError) as e:
            net.fetch(f"{js.location.origin}/nothing-here")
        self.assertEqual(e.exception.code, 404)
        with self.assertRaises(urllib.error.URLError):
            net.fetch("http://127.0.0.1:1/")


class ModelTest(unittest.TestCase):
    def test_a_language_model_isnt_there(self):
        """It says so, whether a sentence is to be checked or only read."""
        with mock.patch.object(sentence_reader, "IN_BROWSER", True):
            its, got = sentence_reader.SentenceReader("grc", "", lambda: self.fail("it was started")), queue.Queue()
            its.read(["λόγος"], got)
            n = its.ask("ὁ λόγος")
        self.assertEqual((got.get_nowait().error, its.got.get_nowait().error), ("OdyCy only runs on a computer so far.",) * 2)
        self.assertEqual((n, its.loading), (2, False))


class BackupTest(unittest.TestCase):
    def test_in_turns(self):
        said = []
        with mock.patch.object(turns, "IN_BROWSER", True), mock.patch.object(turns, "TURNS", turns.Turns()), \
                mock.patch.object(backups, "make", lambda *_: "a copy"), \
                mock.patch.object(backups, "make_notes", lambda *_: None):
            backups.make_in_background("cards.db", "backups", lambda *its: said.append(its), "notes")
            self.assertEqual(said, [])
            turns.TURNS.go_on(5)
        self.assertEqual(said, [(True, "a copy", None)])


if __name__ == "__main__":
    unittest.main()
