"""Dictionaries with a few words in them and two short texts, for the tests of the phone app: a folder as a computer has it, with
lexicon.db, latin.db, morph.db and library.db."""
from __future__ import annotations

import contextlib
import json
import os
import re
import sqlite3
import zlib

from scriptorium.importing.writer import LibraryWriter
from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.latin_morph import SCHEMA as LATIN_FORMS
from scriptorium.lang.lemmafix import MORPH_VERSION
from scriptorium.texts.dictionaries import LATIN_ID_BASE
from scriptorium.tools.build_lexicon import SCHEMA

GREEK = (
    ("ml", "μῆνις", "|ἡ", "wrath, anger", [["μῆνις", "h"], [", ἡ, ", ""], ["wrath", "tr"]]),
    ("ml", "Ταλθύβιος", "", "Talthybius", [["Ταλθύβιος", "h"]]),
    ("lsj", "μῆνις", "|ἡ", "wrath, revengeful temper",
     [["μῆνις", "h"], [", ", ""], ["ἡ", "g"], [" A. ", "n"], ["wrath", "tr"], [" ", ""], ["Il. 1.1", "b"], [" , cf. ", ""],
      ["μῆνιν ἄειδε", "g"]]),
    ("lsj", "λόγος", "|ὁ", "computation, reckoning",
     [["λόγος", "h"], [", ", ""], ["ὁ", "g"], [", verbal noun of ", ""], ["λέγω", "g"], [" I. ", "n"], ["computation, reckoning", "tr"],
      [" 1. ", "n"], ["account", "tr"], [" of money (", ""], [" 5. ", "n"], ["talents)", ""], [" II. ", "n"], ["relation", "tr"]]),
    ("lsj", "λογοθέτης", "", "auditor", [["λογοθέτης", "h"]]),
    ("lsj", "κόττος", "", "horse", [["κόττος", "h"], [" horse", ""]]),
    ("lsj", "ἵππος", "", "horse, mare", [["ἵππος", "h"], [" ", ""], ["horse", "tr"]]),
    ("lsj", "ἀνήρ", "|ὁ", "man", [["ἀνήρ", "h"], [" ", ""], ["man", "tr"]]),
    ("lsj", "ἀνδρών", "|ὁ", "men's apartment", [["ἀνδρών", "h"], [" ", ""], ["men's apartment", "tr"]]),
    ("lsj", "ὁδός", "|ἡ", "way, road", [["ὁδός", "h"], [" ", ""], ["way", "tr"]]),
    ("lsj", "ὀδός", "", "threshold", [["ὀδός", "h"], [" ", ""], ["threshold", "tr"]]),
)
FORMS = (("μῆνιν", "μῆνις", "n-s---fa-"), ("μῆνις", "μῆνις", "n-s---fn-"), ("λόγου", "λόγος", "n-s---mg-"),
         ("ἀνδρῶν", "ἀνήρ", "n-p---mg-"), ("Ταλθυβίου", "Ταλθύβιος", "n-s---mg-"), ("ἐλθών", "ἔρχομαι", "t-sapamn-"))
LATIN = (
    ("lewis", "rēx", "rēgis|m", "king",
     [["rēx", "h"], [" ", ""], ["rēgis, m ", "f"], ["king ", "tr"], [": ", ""], ["regem deligere", "la"]]),
    ("ls", "rex", "rēgis|", "a ruler, a king",
     [["rex", "h"], [" I. ", "n"], ["a ruler", "tr"], [" A. ", "n"], ["Lit.", "b"], [" (a). ", "n"], ["of a country", "tr"]]),
)

ILIAD, GALLIC = "urn:cts:greekLit:tlg0012.tlg001", "urn:cts:latinLit:phi0448.phi001"
LINES = ("μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος", "οὐλομένην, ἣ μυρί’ Ἀχαιοῖς ἄλγε’ ἔθηκε,", "πολλὰς δ’ ἰφθίμους ψυχὰς Ἄϊδι προΐαψεν",
         "ἡρώων, αὐτοὺς δὲ ἑλώρια τεῦχε κύνεσσιν", "οἰωνοῖσί τε πᾶσι, Διὸς δ’ ἐτελείετο βουλή,",
         "ἐξ οὗ δὴ τὰ πρῶτα διαστήτην ἐρίσαντε", "Ἀτρεΐδης τε ἄναξ ἀνδρῶν καὶ δῖος Ἀχιλλεύς.")
TEXTS = {
    ILIAD: ("grc", "Homer", "Iliad", [("1", "h", "Α"), *((f"1.{n + 1}", "l", LINES[n % 7]) for n in range(60)),
                                      ("2", "h", "Β"), *((f"2.{n + 1}", "l", LINES[n]) for n in range(3))]),
    GALLIC: ("la", "Caesar", "Gallic War", [
        ("1.1.1", "p", "Gallia est omnis divisa in partes tres. Regem Galli nostra lingua appellant."),
        ("1.2.1", "p", "Apud Helvetios longe nobilissimus fuit rex.")]),
}
SECTIONS = {0: [(40, "2")]}                              # (where in a paragraph a section begins that isn't its first)
WORDS = {"μῆνιν": ("μῆνις", "NOUN", "Case=Acc|Gender=Fem|Number=Sing"),
         "ἀνδρῶν": ("ἀνήρ", "NOUN", "Case=Gen|Gender=Masc|Number=Plur"),
         "ἄειδε": ("ἀείδω", "VERB", "Mood=Imp|Number=Sing|Person=2|Tense=Pres|VerbForm=Fin|Voice=Act"),
         "Regem": ("rex", "NOUN", "Case=Acc|Gender=Masc|Number=Sing"), "rex": ("rex", "NOUN", "Case=Nom|Gender=Masc|Number=Sing")}
# a translation as its collection has it, of a part of that
ENGLISH = """<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body><div type="edition"><div type="textpart" subtype="book" n="1">
<p><milestone unit="line" n="1"/>The wrath sing, goddess. <milestone unit="line" n="5"/>The plan of Zeus came to pass.
<milestone unit="line" n="46"/>The arrows rattled.</p></div></div></body></text></TEI>"""


def _entries(db: sqlite3.Connection, rows, first: int):
    db.executemany("INSERT INTO entries (id, dict, head, key, bare, forms, gloss, runs) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   [(first + n, d, head, match_key(head), bare(head), forms, gloss, zlib.compress(json.dumps(runs).encode()))
                    for n, (d, head, forms, gloss, runs) in enumerate(rows)])


def _short(db: sqlite3.Connection, rows):
    db.executemany("INSERT INTO shortdefs (head, key, bare, gloss, src, rank) VALUES (?, ?, ?, ?, ?, ?)",
                   [(head, match_key(head), bare(head), gloss, src, n) for n, (head, gloss, src) in enumerate(rows)])


def parsed(form: str, lang: str) -> tuple[str, str, str]:
    """A word's headword, part of speech and features, as a lemmatizer says them."""
    return WORDS.get(form) or (form, "PROPN" if form[0].isupper() and lang == "grc" else "NOUN", "")


def text(folder: str, urn: str, passages: list[tuple[str, str, str]] | None = None, sections: dict | None = None, source: str = ""):
    """Import a text into the folder's library.db, as a computer does."""
    lang, author, title, its = TEXTS[urn]
    if passages is None:
        passages, sections = its, sections or (SECTIONS if urn == GALLIC else None)
    writer = LibraryWriter(os.path.join(folder, "library.db"))
    with contextlib.closing(writer.db):
        words = [[(m.start(), m.end(), m[0], *parsed(m[0], lang)) for m in re.finditer(r"[^\W\d_]+’?", line)]
                 for _, _, line in passages]
        writer.save_work(urn, {"author": author, "title": title}, "ed",
                         source or ("greekLit" if lang == "grc" else "latinLit"), passages,
                         words, "lookup", sections)


def make(folder: str, texts: bool = True):
    """The three files, and library.db with two texts."""
    for urn in TEXTS if texts else ():
        text(folder, urn)
    with contextlib.closing(sqlite3.connect(os.path.join(folder, "lexicon.db"))) as db, db:
        db.executescript(SCHEMA)
        _entries(db, GREEK, 1)
        _short(db, [("μῆνις", "a meaning nobody may pass on", "Logeion"), ("λόγος", "another", "ML")])
    with contextlib.closing(sqlite3.connect(os.path.join(folder, "morph.db"))) as db, db:
        db.executescript("CREATE TABLE forms (key TEXT NOT NULL, bare TEXT NOT NULL, lemma TEXT NOT NULL, tag TEXT NOT NULL);"
                         "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);")
        db.executemany("INSERT INTO forms VALUES (?, ?, ?, ?)",
                       sorted((match_key(f), bare(f), lemma, tag) for f, lemma, tag in FORMS))
        db.execute("INSERT INTO meta VALUES ('version', ?)", (MORPH_VERSION,))
    with contextlib.closing(sqlite3.connect(os.path.join(folder, "latin.db"))) as db, db:
        db.executescript(SCHEMA + LATIN_FORMS + "CREATE TABLE core (key TEXT PRIMARY KEY, head TEXT NOT NULL, rank INTEGER, "
                         "gloss TEXT, pos TEXT, card TEXT); CREATE TABLE lookup (form_key TEXT PRIMARY KEY, lemma TEXT NOT NULL);")
        _entries(db, LATIN, LATIN_ID_BASE)
        _short(db, [("rēx", "king", "DCC")])
        db.execute("INSERT INTO core VALUES ('rex', 'rēx', 1, 'king', 'noun', 'rēx, rēgis, m.')")
        db.execute("INSERT INTO lookup VALUES ('regem', 'rex')")
        db.execute("INSERT INTO wh_entries VALUES (1, 'rex', 'N', 3, 1, 'M P', 0, 'king;')")
        db.executemany("INSERT INTO wh_stems VALUES (?, ?, 1)", [("rex", 1), ("reg", 2)])
        db.executemany("INSERT INTO wh_infl VALUES ('N', 3, 0, ?, ?, ?, 0)",
                       [("case=NOM num=S gender=C", 1, ""), ("case=ACC num=S gender=C", 2, "em")])
