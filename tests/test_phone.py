"""The phone app: what its screens ask of the core (scriptorium/phone), dictionaries in parts, Greek typed with Latin letters, and
what's built for the phone (maintenance/build_phone.py). The app itself is tried in a browser: tests/in_browser/test_app.js."""
import base64
import contextlib
import filecmp
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

from maintenance import build_phone, build_site, make_texts
from scriptorium.lang import parts, typed
from scriptorium.lang.latin_morph import LatinMorph
from scriptorium.phone.asked import Phone
from scriptorium.phone.senses import senses
from scriptorium.texts import looking_up
from tests import phone_data
from tests.here import IN_BROWSER
from tests.phone_data import WITHOUT_MODELS

PAGES = build_phone.PHONE


def read(*names: str) -> str:
    with open(os.path.join(PAGES, *names), encoding="utf-8") as f:
        return f.read()


def closed(phone: Phone):
    """Close every file that a Phone has open, so that Windows lets go of them."""
    for part in phone.words.lex.parts.values():
        for db in (part.db, part._morph.db if part._morph else None):
            if db is not None:
                db.close()


class Folder(unittest.TestCase):
    """A folder with small dictionaries in it, and the same as a phone has them."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.data, cls.packs = os.path.join(tmp.name, "computer"), os.path.join(tmp.name, "phone")
        os.makedirs(cls.data)
        os.makedirs(cls.packs)
        phone_data.make(cls.data)
        for pack in WITHOUT_MODELS:
            build_phone.make(pack, cls.data, os.path.join(cls.packs, pack.file))

    def phone(self, folder: str, *only: str) -> Phone:
        """The core over a folder, or over a copy with only some of its packs."""
        if only:
            to = tempfile.mkdtemp(dir=self.packs)
            self.addCleanup(shutil.rmtree, to, True)
            for pack in WITHOUT_MODELS:
                if pack.name in only:
                    shutil.copy(os.path.join(folder, pack.file), to)
            folder = to
        phone = Phone(folder)
        self.addCleanup(closed, phone)
        return phone

    @staticmethod
    def ask(phone: Phone, what: str, **its):
        return json.loads(phone.ask(what, json.dumps(its)))


class AskedTest(Folder):
    def test_what_is_here(self):
        here = self.ask(self.phone(self.packs), "start")["here"]
        self.assertEqual({lang: [d["dict"] for d in its] for lang, its in here.items()}, {"grc": ["lsj"], "la": ["lewis", "ls"]})
        self.assertEqual(self.ask(self.phone(self.packs, "greek-forms"), "start")["here"], {"grc": [], "la": []})

    def test_a_form_is_found_however_it_is_typed(self):
        phone = self.phone(self.packs)
        for text in ("μῆνιν", "μηνιν", "menin", "mhnin", "mh=nin", " Menin "):
            its = self.ask(phone, "typed", text=text, lang="grc")
            self.assertEqual([(f["head"], f["form"]) for f in its["forms"]], [("μῆνις", "μῆνιν")], text)
        self.assertEqual([f["head"] for f in self.ask(phone, "typed", text="regem", lang="la")["forms"]], ["rex"])

    def test_headwords_that_begin_so(self):
        phone = self.phone(self.packs)
        heads = [h["head"] for h in self.ask(phone, "typed", text="log", lang="grc")["heads"]]
        self.assertEqual(sorted(heads), ["λογοθέτης", "λόγος"])
        self.assertEqual([h["head"] for h in self.ask(phone, "typed", text="hodos", lang="grc")["heads"]], ["ὁδός", "ὀδός"])
        its = self.ask(phone, "typed", text="andron", lang="grc")           # (it's a headword, and a form of a commoner one)
        self.assertEqual(([h["head"] for h in its["heads"]], [(f["head"], f["form"]) for f in its["forms"]]),
                         (["ἀνδρών"], [("ἀνήρ", "ἀνδρῶν")]))
        self.assertEqual([h["whole"] for h in its["heads"]], [True])
        self.assertEqual([h["whole"] for h in self.ask(phone, "typed", text="andr", lang="grc")["heads"]], [False])
        self.assertEqual(self.ask(phone, "typed", text="  ", lang="grc"), {"heads": [], "forms": []})

    def test_the_meaning_that_may_be_passed_on(self):
        its = self.ask(self.phone(self.packs), "typed", text="logos", lang="grc")["heads"][0]
        words = dict(build_phone.common_words())
        self.assertEqual(its["gloss"], words["λόγος"])
        self.assertIn("ποτε", words)                    # ("ποτε (enclitic)" in the deck)
        self.assertEqual([w for w in words if not w.isalpha()], [])

    def test_common_words_come_first_in_english(self):
        phone = self.phone(self.packs)
        greek, latin = (self.ask(phone, "english", text=text) for text in ("a horse", "king"))
        self.assertEqual([h["head"] for h in greek[0]["heads"]][:2], ["ἵππος", "κόττος"])
        self.assertEqual([h["head"] for h in latin[1]["heads"]][:1], ["rēx"])
        self.assertEqual(self.ask(phone, "english", text=" "), [])

    def test_an_entry(self):
        phone = self.phone(self.packs)
        its = self.ask(phone, "entry", word="μῆνιν")
        self.assertEqual((its["dict"], [e["head"] for e in its["entries"]], its["forms"]), ("lsj", ["μῆνις"], ["μῆνις"]))
        self.assertEqual(its["gloss"], "wrath, revengeful temper")
        self.assertEqual([e["head"] for e in self.ask(phone, "entry", word="ἀνδρῶν")["entries"]], ["ἀνήρ"])
        self.assertEqual([e["head"] for e in self.ask(phone, "entry", word="ἀνδρών")["entries"]], ["ἀνδρών"])
        self.assertEqual(self.ask(phone, "entry", word="rex", d="ls")["also"], [{"dict": "lewis", "name": "Lewis"}])
        name = self.ask(phone, "entry", word="Ταλθυβίου")
        self.assertEqual((name["entries"], name["of"]), ([], ["Ταλθύβιος"]))

    def test_each_dictionary_works_by_itself(self):
        for pack, lang, word, dictionary in (("lsj", "grc", "μῆνις", "lsj"), ("lewis", "la", "rēx", "lewis"),
                                             ("ls", "la", "rex", "ls")):
            with self.subTest(pack):
                phone = self.phone(self.packs, pack)
                self.assertEqual(self.ask(phone, "typed", text=word, lang=lang)["heads"][0]["head"], word)
                self.assertEqual(self.ask(phone, "entry", word=word)["dict"], dictionary)
                self.ask(phone, "english", text="king")
        nothing = self.phone(self.packs, "latin-forms")
        self.assertEqual(self.ask(nothing, "typed", text="rex", lang="la"), {"heads": [], "forms": []})
        self.assertEqual(self.ask(nothing, "entry", word="rex")["entries"], [])

    def test_a_dictionary_that_comes_later(self):
        phone = self.phone(self.packs, "lewis")
        self.assertEqual(self.ask(phone, "start")["here"]["grc"], [])
        shutil.copy(os.path.join(self.packs, "lexicon-lsj.db"), phone.folder)
        self.assertEqual([d["dict"] for d in self.ask(phone, "came", lang="grc")["here"]["grc"]], ["lsj"])
        self.assertEqual(self.ask(phone, "entry", word="λόγος")["entries"][0]["head"], "λόγος")

    def test_a_computer_has_them_whole(self):
        phone = self.phone(self.data)
        self.assertEqual([d["dict"] for d in self.ask(phone, "start")["here"]["grc"]], ["ml", "lsj"])


class PartsTest(Folder):
    def test_together_they_are_like_the_one_file(self):
        with contextlib.closing(parts.opened(os.path.join(self.packs, "latin.db"))) as its, \
                contextlib.closing(sqlite3.connect(os.path.join(self.data, "latin.db"))) as whole:
            for table in ("entries", "shortdefs", "core", "wh_entries", "wh_stems", "wh_infl"):
                self.assertEqual(*(sorted(db.execute(f"SELECT * FROM {table}")) for db in (its, whole)), table)
        self.assertEqual(sorted(parts.parts(os.path.join(self.packs, "latin.db"))), ["lewis", "ls", "words"])
        self.assertEqual(parts.parts(os.path.join(self.data, "latin.db")), {})
        self.assertFalse(parts.there(os.path.join(self.data, "greek.db")))
        self.assertFalse(parts.there(os.path.join(self.data, "nowhere", "latin.db")))

    def test_the_forms_are_the_same_in_less_room(self):
        with contextlib.closing(sqlite3.connect(os.path.join(self.packs, "morph.db"))) as its, \
                contextlib.closing(sqlite3.connect(os.path.join(self.data, "morph.db"))) as whole:
            for ask in ("SELECT key, bare, lemma, tag FROM forms", "SELECT lemma, tag FROM forms WHERE key='μῆνιν'",
                        "SELECT lemma, tag FROM forms WHERE bare='μηνιν'", "SELECT value FROM meta WHERE key='version'"):
                self.assertEqual(its.execute(ask).fetchall(), whole.execute(ask).fetchall(), ask)
            plan = " ".join(r[3] for r in its.execute("EXPLAIN QUERY PLAN SELECT lemma, tag FROM forms WHERE bare='μηνιν'"))
            self.assertIn("each_bare", plan)

    def test_latin_forms_in_parts(self):
        morph = LatinMorph(os.path.join(self.packs, "latin.db"))
        self.addCleanup(morph.db.close)
        self.assertEqual([lemma for lemma, _ in morph.headwords("regem")], ["rex"])


class TypedTest(unittest.TestCase):
    def test_letters_by_their_sound(self):
        for text, glob in (("menis", "μ[εη]νισ"), ("logos", "λ[οω]γ[οω]σ"), ("psyche", "ψυχ[εη]"), ("Achilleus", "αχιλλ[εη]υσ"),
                           ("angelos", "αγγ[εη]λ[οω]σ"), ("hodos", "[οω]δ[οω]σ"), ("rhētōr", "ρητωρ"), ("Pyrrhos", "πυρρ[οω]σ"),
                           ("enkephalos", "[εη]γκ[εη]φαλ[οω]σ"), ("synchronos", "συγχρ[οω]ν[οω]σ"), ("xenos", "ξ[εη]ν[οω]σ")):
            self.assertEqual(typed.glob(typed.pattern(text)), glob, text)

    def test_what_is_not_a_word(self):
        for text in ("mh=nis", "a b", "1", "", "h"):
            self.assertEqual(typed.pattern(text), [], text)

    def test_ways(self):
        self.assertEqual([typed.glob(w) for w in typed.ways("mhnis")], ["μνισ", "μηνισ"])
        self.assertEqual([typed.glob(w) for w in typed.ways("μῆνις")], ["μηνισ"])
        self.assertEqual([typed.glob(w, "*") for w in typed.ways("mh=")], ["μη*"])
        self.assertEqual(typed.ways(" "), [])


class SensesTest(unittest.TestCase):
    @staticmethod
    def of(d: str, *runs) -> list[tuple]:
        return [(s["label"], s["level"], "".join(t for t, _ in s["runs"])) for s in senses(d, [list(r) for r in runs])]

    def test_each_meaning_by_itself(self):
        its = self.of("lsj", ("λόγος", "h"), (", ", ""), (" I. ", "n"), ("computation", "tr"), (" 1. ", "n"), ("account", "tr"),
                      (" II. ", "n"), ("relation", "tr"))
        self.assertEqual(its, [("", 0, "λόγος, "), ("I.", 1, "computation"), ("1.", 2, "account"), ("II.", 1, "relation")])

    def test_numbers_that_belong_together(self):
        its = self.of("lsj", ("α", "h"), (" A. ", "n"), (" ", ""), (" I. ", "n"), ("one", "tr"), (" II. ", "n"), ("two", "tr"))
        self.assertEqual(its[1:], [("A. I.", 0, "one"), ("II.", 1, "two")])

    def test_lewis_and_short_have_another_order(self):
        its = self.of("ls", ("rex", "h"), (" I. ", "n"), ("a", ""), (" A. ", "n"), ("b", ""), (" (b). ", "n"), ("c", ""))
        self.assertEqual([(label, level) for label, level, _ in its], [("", 0), ("I.", 0), ("A.", 1), ("(β)", 4)])

    def test_one_meaning_needs_no_number(self):
        self.assertEqual(self.of("lsj", ("μῆνις", "h"), (" A. ", "n"), ("wrath", "tr")), [("", 0, "μῆνις wrath")])

    def test_a_number_in_brackets_is_text(self):
        self.assertEqual(self.of("lsj", ("a (", ""), (" 5. ", "n"), ("talents)", "")), [("", 0, "a (5. talents)")])

    def test_spaces(self):
        its = self.of("lsj", ("μῆνις", "h"), (",  Dor.  ", ""), (" Pl. R. 390e ", "b"), (" , later ( ", ""),
                      (" Pall. ", "b"), ("):—", ""))
        self.assertEqual(its, [("", 0, "μῆνις, Dor. Pl. R. 390e, later (Pall.):—")])


class LookUpTest(Folder):
    def test_what_there_is(self):
        lex = self.phone(self.data).words.lex
        self.assertEqual(looking_up.look_up(lex, "lsj", "μῆνιν").forms_of[0][0], "μῆνις")
        self.assertEqual(looking_up.look_up(lex, "lsj", "Ταλθύβιος").other, "ml")
        self.assertEqual(looking_up.look_up(lex, "lsj", "λογ").near[:2], ["λογοθέτης", "λόγος"])
        self.assertEqual([r[1] for r in looking_up.in_english(lex, "lsj", "horse")], ["κόττος", "ἵππος"])


@unittest.skipIf(sys.version_info[:2] != (3, 14), "the phone app is built with Python 3.14")
@unittest.skipIf(IN_BROWSER, "it's built on a computer")
class BuildTest(Folder):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.out = os.path.join(os.path.dirname(cls.data), "app")
        cls.python = os.path.join(os.path.dirname(cls.data), "python")      # (Python's files aren't needed to try the rest)
        os.makedirs(cls.python)
        p = mock.patch.object(build_phone, "python_files", lambda folder: {
            n: os.path.join(folder, n) for n in sorted(os.listdir(folder))})
        p.start()
        cls.addClassCleanup(p.stop)
        for name in json.loads(read("python.json")):
            with open(os.path.join(cls.python, name), "wb") as f:
                f.write(name.encode())
        with contextlib.redirect_stdout(io.StringIO()):
            cls.build = build_phone.build(cls.out, cls.data, cls.python)

    def listed(self) -> list[dict]:
        with open(os.path.join(self.out, "dictionaries", "all.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_the_parts_make_the_whole(self):
        for pack in self.listed():
            its = b""
            for part in pack["parts"]:
                with open(os.path.join(self.out, "dictionaries", part["name"]), "rb") as f:
                    data = f.read()
                self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (part["packed"], part["sum"]))
                its += gzip.decompress(data)
            shipped = [os.path.join(build_phone.ROOT, "resources", name) for name, x in build_phone.SHIPPED.items()
                       if x.name == pack["name"]]
            with open(shipped[0] if shipped else os.path.join(self.data if pack["kind"] == "model" else self.packs, pack["file"]), "rb") as f:
                self.assertEqual(its, f.read(), pack["name"])
            self.assertEqual((len(its), its[:15]), (pack["size"], b"SQLite format 3"))
            self.assertNotEqual(its[18:20], b"\2\2", "a phone can't open a database with a write-ahead log")

    def test_the_texts(self):
        """Each comes in parts too, and is as the library has it (tests/test_phone_reading.py takes them in)."""
        with open(os.path.join(self.out, "texts", "all.json"), encoding="utf-8") as f:
            its = json.load(f)
        self.assertEqual([(urn, title, about, english) for urn, title, about, _, _, _, _, english, _ in its["texts"]],
                         [(phone_data.ILIAD, "Iliad", "Homer", 1), (phone_data.GALLIC, "Gallic War", "Caesar", 1)])
        for urn, _, _, same, version, size, words, _, parts in its["texts"]:
            data = b""
            for k, (packed, its_sum) in enumerate(parts, 1):
                with open(os.path.join(self.out, "texts", f"{urn.split(':')[-1]}-{version}-{k:02}.bin"), "rb") as f:
                    part = f.read()
                self.assertEqual((len(part), hashlib.sha256(part).hexdigest()), (packed, its_sum))
                data += gzip.decompress(part)
            self.assertEqual((len(data), data[:15], hashlib.sha256(data).hexdigest().startswith(version)),
                             (size, b"SQLite format 3", True), urn)
            self.assertGreater(words, 10)
            credit, license, link = its["same"][same]
            self.assertTrue(credit and license and link.startswith("https://"))

    def test_which_texts_are_made_ready(self):
        """The starters and those of the reading sets, and what else their authors have in English, the shortest first."""
        plato, euripides, homer = (f"urn:cts:greekLit:{group}.tlg0" for group in ("tlg0059", "tlg0006", "tlg0012"))
        catalog = {plato + "30": 900, plato + "05": 300, plato + "02": 100, homer + "01": 800, euripides + "03": 200,
                   "urn:cts:greekLit:tlg0527.tlg001": 50, "urn:cts:greekLit:tlg0059.tlg999": 10}
        self.assertEqual(make_texts.wanted(catalog, few=True), [plato + "02", homer + "01", euripides + "03"])
        self.assertEqual(make_texts.wanted(catalog)[3:], [plato + "05", plato + "30"])      # (one has no translation)
        self.assertEqual(make_texts._shares(["a", "b", "c", "d"], {"a": 5, "b": 1, "c": 1, "d": 1}, 2), [["a"], ["b", "c", "d"]])

    def test_the_lists_of_texts(self):
        for lang, there in (("grc", True), ("la", False)):
            with contextlib.closing(sqlite3.connect(os.path.join(self.packs, f"catalogue-{lang}.db"))) as db:
                self.assertTrue(db.execute("SELECT COUNT(*) FROM catalog JOIN texts USING (urn)").fetchone()[0])
                self.assertEqual(db.execute("SELECT COUNT(*) FROM catalog WHERE source = 'elsewhere'").fetchone()[0], 0)
                self.assertEqual(bool(db.execute("SELECT 1 FROM sqlite_master WHERE name = 'spellings'").fetchone()), there)

    def test_your_own_texts_stay_on_your_computer(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            phone_data.text(tmp, phone_data.ILIAD)
            phone_data.text(tmp, phone_data.GALLIC, source="own")
            its = build_phone.texts(os.path.join(tmp, "library.db"), os.path.join(tmp, "texts"))
        self.assertEqual([t["title"] for t in its], ["Iliad"])

    def test_only_what_may_be_passed_on(self):
        every = b""
        for pack in WITHOUT_MODELS:
            with open(os.path.join(self.packs, pack.file), "rb") as f:
                every += f.read()
        self.assertNotIn(b"nobody may pass on", every)
        with contextlib.closing(sqlite3.connect(os.path.join(self.packs, "lexicon-lsj.db"))) as db:
            self.assertEqual(db.execute("SELECT DISTINCT dict FROM entries").fetchall(), [("lsj",)])
            self.assertEqual(db.execute("SELECT DISTINCT src FROM shortdefs").fetchall(), [("Scriptorium",)])
        self.assertTrue(all(p["credit"] and p["license"] and p["link"].startswith("https://") for p in self.listed()))

    def test_the_same_twice(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build_phone.build(self.out, self.data, self.python), self.build)

    def test_what_the_phone_keeps(self):
        with open(os.path.join(self.out, "sw.js"), encoding="utf-8") as f:
            text = f.read()
        keep = json.loads(re.search(r"^const KEEP = (\{.+?^\});", text, re.M | re.S)[1])
        for name, its in keep.items():
            self.assertEqual(build_phone._sum(os.path.join(self.out, name)), its, name)
        there = {os.path.relpath(os.path.join(d, f), self.out).replace(os.sep, "/") for d, _, fs in os.walk(self.out) for f in fs}
        self.assertEqual({n for n in there - set(keep) if not n.endswith(".bin")}, {"sw.js", ".gitattributes", build_phone.MADE})
        self.assertEqual({n for n in keep if n.startswith("python/")}, {f"python/{n}" for n in json.loads(read("python.json"))})
        with open(os.path.join(self.out, "app.js"), "rb") as f:
            self.assertNotIn(b"\r", f.read(), "GitHub would change the line ends, and then it doesn't add up")

    def test_like_an_app_that_was_built_before(self):
        """Its dictionaries and texts are taken from that one, if they're whole."""
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            out = os.path.join(tmp, "app")
            build_phone.take(self.out, out)
            self.assertEqual(build_phone.build(out, "", self.python), self.build)
            for name in ("dictionaries", "texts"):
                there = os.listdir(os.path.join(out, name))
                self.assertGreater(len(there), 2)
                self.assertEqual(filecmp.cmpfiles(os.path.join(self.out, name), os.path.join(out, name), there, shallow=False)[1:],
                                 ([], []))
            with open(os.path.join(out, "texts", next(n for n in there if n.endswith(".bin"))), "ab") as f:
                f.write(b"x")
            with self.assertRaisesRegex(SystemExit, "isn't what the list says"):
                build_phone.take(out, os.path.join(tmp, "another"))

    def test_the_website_publishes_it(self):
        with open(os.path.join(build_phone.ROOT, ".github", "workflows", "website.yml"), encoding="utf-8") as f:
            text = f.read()
        self.assertRegex(text, r"repository: KleioTheGrammarian/Scriptorium-phone-test\n +ref: [0-9a-f]{40}\n +path: built-before\n")
        self.assertLess(text.index("maintenance.build_site website/_site"),         # (which empties the folder)
                        text.index("maintenance.build_phone --like built-before/app --to website/_site/app"))

    def test_a_folder_with_something_else_is_left_alone(self):
        with self.assertRaises(SystemExit):
            build_phone.build(self.data, self.data)
        self.assertTrue(os.path.exists(os.path.join(self.data, "lexicon.db")))

    def test_the_core_has_no_windows(self):
        mods = build_phone.core_modules()
        self.assertIn("scriptorium.phone.asked", mods)
        self.assertEqual([m for m in mods if m.startswith(("scriptorium.ui", "scriptorium.tools"))], [])
        for name in os.listdir(os.path.join(build_phone.ROOT, "scriptorium", "phone")):
            if name.endswith(".py"):
                self.assertIn(f"scriptorium.phone.{name[:-3]}".removesuffix(".__init__"), mods)

    def test_meanings_without_what_is_none(self):
        self.assertEqual(build_phone.meanings("ἀείδω", "Il.Parv, sing, crow, Smp, hoot"), "sing, crow, hoot")
        self.assertEqual(build_phone.meanings("Φοινίκη", "Phoenicia"), "Phoenicia")
        self.assertEqual(build_phone.meanings("νυμφαῖος", "of, sacred to the Nymphs"), "of, sacred to the Nymphs")
        self.assertEqual(build_phone.meanings("ἅ", "Smp"), "Smp")            # (better that than nothing)


@unittest.skipIf(IN_BROWSER, "it's built on a computer")
class PythonTest(unittest.TestCase):
    """Python's own files, which are downloaded when the app is built for the first time."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder, self.asked = tmp.name, []

    def files(self, right: bool = True):
        names = json.loads(read("python.json"))

        def fetch(url):
            self.asked.append(url)
            return b"Python"
        sums = {name: build_phone._sum(__file__) if not right else ["sha256-" + base64.b64encode(
            hashlib.sha256(b"Python").digest()).decode(), 6] for name in names}
        with mock.patch.object(build_phone.net, "fetch", fetch), mock.patch.object(build_phone.json, "load", lambda f: sums), \
                contextlib.redirect_stdout(io.StringIO()):
            return build_phone.python_files(self.folder)

    def test_they_are_downloaded_once(self):
        its = self.files()
        self.assertEqual(sorted(self.asked), sorted(build_phone.PYODIDE + n for n in its))
        self.assertTrue(all(os.path.exists(p) for p in its.values()))
        self.files()
        self.assertEqual(len(self.asked), len(its))

    def test_others_are_refused(self):
        with self.assertRaises(SystemExit):
            self.files(right=False)


@unittest.skipIf(IN_BROWSER, "the pages are read where they're written")
class PagesTest(unittest.TestCase):
    def test_the_manual_names_what_there_is(self):
        """What's in bold in the manual's chapter on the app is what a button or a page says."""
        with open(os.path.join(build_phone.ROOT, "docs", "manual.md"), encoding="utf-8") as f:
            its = f.read().partition("\n## The phone app\n")[2].partition("\n## ")[0]
        said = "".join(read(name) for name in os.listdir(build_phone.PHONE) if name.endswith(".js"))
        named = {" ".join(x.split()).rstrip(":") for bold in re.findall(r"\*\*(.+?)\*\*", its, re.S) for x in bold.split("→")}
        ways = {"Tap a word", "Swipe", "Hold a word and drag", "Tap the title", "+"}            # (what a finger does, and a picture)
        ways |= {"A text's words", "A page", "Reviewing", "A note", "A graph", "Greek"}            # (what a paragraph is about)
        self.assertEqual([x for x in sorted(named - ways) if f"'{x.replace(chr(39), '’')}'" not in said and x not in said], [])
        self.assertLessEqual(ways, named)

    def test_the_addresses_are_the_websites(self):
        parts = read("parts.js")
        for address in (f"{build_site.REPO}/issues", build_site.DISCORD, build_site.KOFI):
            self.assertIn(f"'{address}'", parts)

    def test_what_the_page_fetches_at_once(self):
        its = build_phone.modules()
        self.assertEqual(len(its), len(set(its)))
        self.assertLessEqual({"app.js", "parts.js", "graph.js", "reader.js", "shared.js"}, set(its))
        self.assertEqual(set(its) & {"worker.js", "mount.js", "network.js", "sw.js"}, set())           # (those are the worker's)

    def test_the_colours_are_the_programs(self):
        with open(os.path.join(build_phone.ROOT, "scriptorium", "ui", "theme.py"), encoding="utf-8") as f:
            text = f.read()
        theme = {n: (d, l) for n, d, l in re.findall(r'^(\w+) = pick\("(#\w+)", "(#\w+)"\)', text, re.M)}
        ratings = re.findall(r'\b(\d+): pick\("(#\w+)", "(#\w+)"\)', text)
        self.assertEqual(len(ratings), 10)
        dark, light = (dict(re.findall(r"--([\w-]+): (#\w{6});", block))
                       for block in read("style.css").split(":root[data-theme=light]"))
        for name in ("bg", "sidebar", "surface", "surface-hi", "hover", "line", "text", "text-dim", "muted", "warn", "good", "gold",
                     "accent", "accent-hi"):
            self.assertEqual((dark[name], light[name]), theme[name.replace("-", "_").upper()], name)
        self.assertEqual((dark["select"], light["select"]), theme["SELECT_BG"])
        for n, dark_one, light_one in ratings:
            self.assertEqual((dark[f"r{n}"], light[f"r{n}"]), (dark_one, light_one), n)
        # and a graph's
        graph = os.path.join(build_phone.ROOT, "scriptorium", "ui", "graph")
        with open(os.path.join(graph, "colors.py"), encoding="utf-8") as f, open(os.path.join(graph, "painter.py"),
                                                                                encoding="utf-8") as g:
            text = f.read() + g.read()
        six = re.findall(r'"(\d)": pick\("(#\w+)", "(#\w+)"\)', text)
        self.assertEqual(len(six), 6)
        named = [(name, *re.search(rf'^{its} = pick\("(#\w+)", "(#\w+)"\)', text, re.M).groups())
                 for name, its in (("board", "BOARD"), ("note", "CARD"), ("shade", "SHADE"))]
        for name, *its in [*((f"g{n}", *c) for n, *c in six), *named]:
            self.assertEqual([dark[name], light[name]], its, name)

    def test_nothing_from_elsewhere(self):
        self.assertEqual(set(re.findall(r"https?://[\w./-]+", read("dropbox.js"))),
                         {"https://www.dropbox.com", "https://api.dropboxapi.com", "https://content.dropboxapi.com"})
        for name in set(os.listdir(PAGES)) - {"dropbox.js"}:
            if name.endswith((".js", ".html", ".css")):
                for link in re.findall(r"https?://[\w./-]+", read(name)):
                    self.assertIn(link, ("https://github.com/KleioTheGrammarian/Language-Scriptorium", "http://www.w3.org/2000/svg",
                                         "https://github.com/pyodide/pyodide", "https://docs.python.org/3/license.html",
                                         "https://creativecommons.org/licenses/by-sa/4.0/", "https://openfontlicense.org",
                                     f"{build_site.REPO}/issues", build_site.DISCORD, build_site.KOFI), name)

    def test_the_font_is_as_its_makers_made_it(self):
        """Its licence lets nobody call a changed one Gentium. Each file is there with its weight, and the licence beside them."""
        folder, sums = os.path.join(PAGES, "fonts"), {}
        for name in os.listdir(folder):
            with open(os.path.join(folder, name), "rb") as f:
                sums[name] = hashlib.sha256(f.read()).hexdigest()[:16]
        self.assertEqual({n: s for n, s in sums.items() if n != "OFL.txt"},
                         {"Gentium-Regular.woff2": "e8d06bee81222b58", "Gentium-Bold.woff2": "ef9459c65e3165e7",
                          "Gentium-Italic.woff2": "afe837c18f4ecd73"})
        self.assertIn('with Reserved Font Names "Gentium" and "SIL"', read(os.path.join("fonts", "OFL.txt")))
        faces = re.findall(r'family: "(.+?)"; src: url\("fonts/([\w-]+)\.woff2"\).*?weight: (\d+); font-style: (\w+); '
                           r'size-adjust: (\d+)%', build_phone.fonts())
        self.assertEqual(faces, [("Gentium", "Gentium-Bold", "700", "normal", "112"),
                                 ("Gentium", "Gentium-Italic", "400", "italic", "112"),
                                 ("Gentium", "Gentium-Regular", "400", "normal", "112")])
        self.assertIn("--serif: Gentium, ", read("style.css"))

    def test_the_page_is_strict(self):
        page = read("index.html")
        self.assertIn("default-src 'none'; script-src 'self';", page)
        self.assertNotRegex(page, r"<script>|<style|\son\w+=|style=")
        for name in re.findall(r'(?:href|src)="([\w.-]+)"', page):
            self.assertTrue(name == "fonts.css" or os.path.exists(os.path.join(PAGES, name)), name)
        for icon in json.loads(read("manifest.webmanifest"))["icons"]:
            self.assertTrue(os.path.exists(os.path.join(PAGES, icon["src"])))

    def test_every_script_that_is_asked_for_is_there(self):
        for name in os.listdir(PAGES):
            if name.endswith(".js"):
                for other in re.findall(r"from '\./([\w.]+)'", read(name)):
                    self.assertTrue(os.path.exists(os.path.join(PAGES, other)), f"{name}: {other}")


if __name__ == "__main__":
    unittest.main()
