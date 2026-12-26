"""Reading with OdyCy's and LatinCy's networks without spaCy (scriptorium/importing/by_network.py), on a small model with numbers made
up by chance (tests/small_model.py). The hashes are spaCy's own. That the real models say the same as spaCy with them can only be
tried where those are installed: maintenance/build_models.py says how.

Run with:  python -m unittest tests.test_by_network -v
"""
import os
import tempfile
import unittest
import unittest.mock
from types import SimpleNamespace as NS

from scriptorium.importing import by_network
from scriptorium.importing.by_network import Cutter, LatinCy, Model, OdyCy, Trees
from scriptorium.importing.by_tables import lemmatize_passages, lemmatizing
from scriptorium.turns import finish
from tests import small_model
from tests.here import IN_BROWSER


class AsSpacyDoesTest(unittest.TestCase):
    def test_a_text_s_number(self):

        self.assertEqual(by_network.hash_text("coffee"), 3197928453018144401)

    def test_the_numbers_of_a_number_and_of_bytes(self):
        """Both are MurmurHash3's 128 bits, so eight bytes have the same as the number they are, but for how they're mixed in."""
        self.assertEqual(len({*by_network.hash_number(5, 8), *by_network.hash_number(5, 9), *by_network.hash_number(6, 8)}), 12)
        # the algorithm's own example: "The quick brown fox jumps over the lazy dog", without a seed
        a, b, c, d = by_network.hash_bytes(b"The quick brown fox jumps over the lazy dog", 0)
        self.assertEqual((b << 32 | a, d << 32 | c), (0xE34BBC7BBC071B6C, 0x7A433CA9C49A9347))
        self.assertEqual(by_network.hash_bytes(b"", 0), (0, 0, 0, 0))

    def test_how_a_word_looks(self):
        self.assertEqual([by_network.shape(x) for x in ("Ἀχιλῆος", "μῆνιν", "1.234567", "δ’", "x" * 100)], ["Xxxxx", "xxxx", "d.dddd", "x’", "LONG"])

    def test_cutting(self):
        c = Cutter(r"^[(“]", r"[.,;·:)”]$", "—", {"M.": ["M."], ";)": [";)"], "ab.c": ["ab", ".c"]})
        self.assertEqual(c.cut("(M. Tullius, “ab.c”);\nita—non"), [
            (0, "("), (1, "M."), (4, "Tullius"), (11, ","), (13, "“"), (14, "ab"), (16, ".c"), (18, "”"), (19, ")"), (20, ";"), (21, "\n"), (22, "ita"),
            (25, "—"), (26, "non")])
        self.assertEqual([w for _, w in c.cut("vale;)")], ["vale", ";)"], "spaCy takes that for a face")
        self.assertEqual([w for _, w in c.cut(" a  b ")], [" ", "a", " ", "b"])

    def test_the_rules_for_headwords(self):
        t = Trees(small_model.TREES)
        self.assertEqual([t.apply(0, "νῦν"), t.apply(1, "λόγον"), t.apply(2, "λόγου"), t.apply(2, "λόγον"), t.apply(1, "")], ["νῦν", "λόγο", "λόγος", None, None])


class ModelsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.greek, cls.latin = (os.path.join(tmp.name, f"{name}.db") for name in ("odycy", "latincy"))
        small_model.make(cls.greek)
        small_model.make(cls.latin, "latincy")

    def test_the_words_of_a_text(self):
        text = "τοῦ λόγου, ἵππος\nἔχει βρεκεκέξ."
        its = [x for x in OdyCy(self.greek).lemmatize([text]) if x is not None][0]
        self.assertEqual([(text[s:e], form) for s, e, form, *_ in its], [(w, w) for w in ("τοῦ", "λόγου", ",", "ἵππος", "\n", "ἔχει", "βρεκεκέξ", ".")])
        self.assertEqual([x[3] for x in its if x[2] in small_model.HEADS and x[2] != "ἔχει"], ["ὁ", "λόγος", "ἵππος"])
        self.assertTrue({(pos, feats) for *_, pos, feats in its} <= {tuple(x) for x in small_model.LABELS})

    def test_a_headword_goes_by_the_form(self):
        o = OdyCy(self.greek)
        self.assertEqual([o._headword("ἔχει", pos, "", []) for pos in ("VERB", "NOUN", "ADV")], ["ἔχω", "ἔχις", "ἔχω"])
        self.assertEqual(o._headword("δώρου", "NOUN", "", [2, 0, 1]), "δώρος", "one that the table hasn't is made by the first rule that fits")
        self.assertEqual(o._headword("δώρων", "NOUN", "", [2, 0, 1]), "δώρων")

    def test_it_reads_the_same_in_pieces(self):
        """A long text is read some words at a time, each with those around it."""
        words = ("τοῦ λόγου ἵππος ἔχει βρεκεκέξ δ’ ἀνδρῶν " * 12).split()
        self.assertGreater(len(words), by_network.AT_ONCE)
        a, b = Model(self.greek), Model(self.greek)
        its = finish(a.reading(words, lambda w: True))
        with unittest.mock.patch.object(by_network, "AT_ONCE", 5):
            self.assertEqual(finish(b.reading(words, lambda w: True)), its)

    def test_words_that_are_known_are_forgotten_when_there_are_too_many(self):
        m = Model(self.greek)
        with unittest.mock.patch.object(by_network, "MOST", 2):
            first = finish(m.reading(["τοῦ", "λόγου", "ἵππος"], lambda w: True))
            self.assertEqual(finish(m.reading(["τοῦ", "λόγου", "ἵππος"], lambda w: True)), first)
            self.assertEqual(len(m._ids), 3)

    def test_passages_in_small_steps(self):
        passages, pauses = [("1", "l", "τοῦ λόγου"), ("", "sp", "Χορός"), ("2", "l", "ἵππος ἔχει")], 0
        steps = lemmatizing(OdyCy(self.greek), passages)
        while True:
            try:
                next(steps)
                pauses += 1
            except StopIteration as e:
                its = e.value
                break
        self.assertGreater(pauses, 1)
        self.assertEqual([[(s, e, form) for s, e, form, *_ in p] for p in its], [[(0, 3, "τοῦ"), (4, 9, "λόγου")], [], [(0, 5, "ἵππος"), (6, 10, "ἔχει")]])
        self.assertEqual(lemmatize_passages(OdyCy(self.greek), passages), its)

    def test_latin_as_latincy_reads_it(self):
        self.assertEqual(by_network.as_read("Jūlia  æque\nvīdit"), ("Iulia aeque uidit", [0, 1, 2, 3, 4, 5, 7, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17]))
        told = []

        def words(text, tokens):
            told.append((text, tokens))
            return [(t[1], t[1] + len(t[0]), t[0], t[5], t[2], t[6], []) for t in tokens]
        its = [x for x in LatinCy(self.latin, NS(known=None, words=words)).lemmatize(["Arma virumque  æquē, atque"]) if x is not None][0]
        self.assertEqual([(s, form) for s, _, form, *_ in its], [(0, "Arma"), (5, "vir" + "um"), (10, "que"), (15, "æquē"), (19, ","), (21, "atque")])
        self.assertEqual(its[2][3:5], ("que", "CCONJ"))
        self.assertEqual(told[0][0], "Arma virumque  æquē, atque")

    @unittest.skipIf(IN_BROWSER, "it's written where the tests are")
    def test_the_browser_s_test_has_what_this_makes(self):
        with open(small_model.CASE, encoding="utf-8") as f:
            self.assertEqual(f.read(), small_model.written(), "run python -m tests.small_model")


if __name__ == "__main__":
    unittest.main()
