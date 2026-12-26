"""Looking a word up: what the dictionaries are, what's typed into a search box, the entries to show for a word, and those
that have an English word in their meaning. The Dictionaries page and the phone's screens both ask here."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from scriptorium.lang import typed
from scriptorium.lang.greek import beta_to_unicode, nfc
from scriptorium.lang.languages import LANGUAGES, bare, match_key
from scriptorium.lang.latin import LATIN_WORD
from scriptorium.lang.lemmafix import has_accent
from scriptorium.texts.dictionaries import Lexicon

DICT_INFO = {
    "ml": {
        "lang": "grc",
        "title": "Middle Liddell · An Intermediate Greek–English Lexicon",
        "by": "Liddell and Scott (1889)",
        "about": "The shorter Liddell and Scott made for students: clearer than LSJ, covering the authors "
                 "usually read.",
        "credit": "Perseus Digital Library, CC BY-SA 4.0; Unicode edition by Helma Dik (Logeion)",
    },
    "lsj": {
        "lang": "grc",
        "title": "LSJ · A Greek–English Lexicon",
        "by": "Liddell, Scott and Jones, 9th edition (1940)",
        "about": "The great unabridged dictionary of Ancient Greek, from Homer to the early Byzantine "
                 "period, with the passages each meaning is found in.",
        "credit": "Perseus Digital Library, Tufts University, CC BY-SA 4.0",
    },
    "lewis": {
        "lang": "la",
        "title": "Lewis · An Elementary Latin Dictionary",
        "by": "Charlton T. Lewis (1890)",
        "about": "The shorter Lewis and Short, made for students: the words of the authors usually read "
                 "in school and college, with every long vowel marked.",
        "credit": "Perseus Digital Library, Tufts University, CC BY-SA 4.0",
    },
    "ls": {
        "lang": "la",
        "title": "Lewis & Short · A Latin Dictionary",
        "by": "Charlton T. Lewis and Charles Short (1879)",
        "about": "The great Latin–English dictionary, from the earliest Latin to the Church Fathers, "
                 "with the passages each meaning is found in.",
        "credit": "Perseus Digital Library, Tufts University, CC BY-SA 4.0",
    },
}
# those from one language to the other, which aren't in English
ACROSS = {
    "gl": {
        "lang": "grc",
        "title": "Greek → Latin",
        "by": "Made for Scriptorium",
        "about": "The Latin for a Greek word, and how each pair is known: the usual word, one a dictionary gives, a word Latin took "
                 "from Greek, or the one translators used in the Bible. Guesses are marked as guesses.",
        "credit": "From Middle Liddell, LSJ, Lewis, Lewis & Short, the Greek Bible and the Vulgate; CC BY-SA 4.0",
    },
    "lg": {
        "lang": "la",
        "title": "Latin → Greek",
        "by": "Made for Scriptorium",
        "about": "The same the other way round: the Greek for a Latin word.",
        "credit": "From Middle Liddell, LSJ, Lewis, Lewis & Short, the Greek Bible and the Vulgate; CC BY-SA 4.0",
    },
}
DICT_INFO |= ACROSS                                     # (after the others, on the shelf as in the bar)


def short_title(d: str) -> str:
    """A dictionary's name by itself: "LSJ"."""
    return DICT_INFO[d]["title"].split(" · ")[0]


# ---------------------------------------------------------------- words, as they're typed and clicked

_L = "ΆΈ-ϻἀ-ῼ"
GREEK_WORD = re.compile(rf"[{_L}][{_L}̀-ͯ᾽-῾’'ʼ]*")
# runs of Latin text (quotations in Lewis & Short, Latin in Allen & Greenough): their
# words are links too; elsewhere only Greek words are (English is in Latin letters)
LATIN_STYLES = {"la", "lab", "lh"}


def word_links(text: str, style: str):
    """The words of a run that are links: Greek words anywhere, Latin words in Latin runs."""
    if style in LATIN_STYLES:
        return list(LATIN_WORD.finditer(text))
    return list(GREEK_WORD.finditer(text))


def to_greek(text: str) -> str:
    """What someone typed into a Greek search box: Greek as it is, Beta Code
    (lu/w, qeo/s, *a)xilleu/s) converted."""
    text = nfc(text.strip())
    if re.search(r"[A-Za-z]", text) and not re.search(rf"[{_L}]", text):
        return beta_to_unicode(text)
    return text


def clean_word(word: str) -> str:
    """A Greek word as clicked, ready to look up."""
    return nfc(word.strip("’'ʼ-—.,;:·()[]"))


# ---------------------------------------------------------------- a word's entries

@dataclass
class Found:
    """What a dictionary has for a word."""
    ids: list[int]                                      # the entries to show
    forms_of: list[tuple[str, list[int]]] = field(default_factory=list)     # if it has none of its own: what it's a form of
    other: str = ""                                     # nothing at all, but this other dictionary of the language has it
    near: list[str] = field(default_factory=list)       # nothing at all: headwords close to it


def look_up(lex: Lexicon, d: str, word: str) -> Found:
    """The entries for a word in a dictionary: its own, or those of the word it's a form of, or of one that differs only in its
    accents (ἀνδρῶν is a form of ἀνήρ before it's ἀνδρών, the men's room). Failing that, what's close to it."""
    ents = lex.entries(word, d)
    exact = [e for e in ents if match_key(e["head"]) == match_key(word)]
    if exact or (ents and not has_accent(word)):
        return Found([e["id"] for e in (exact or ents)[:8]])
    forms: list[tuple[str, list[int]]] = []
    seen = set()
    for lemma, _pos, _gloss in lex.candidates(word):
        k = match_key(lemma)
        if k not in seen:
            seen.add(k)
            if es := lex.entries(lemma, d):
                forms.append((es[0]["head"], [e["id"] for e in es[:8]]))
    if forms:
        return Found(forms[0][1], forms)
    if ents:
        return Found([e["id"] for e in ents[:8]])
    if d in ACROSS:
        return Found([])
    part = lex.for_dict(d)
    other = part.SMALL if d == part.BIG else part.BIG
    near = lex.search(word[:max(2, len(word) - 2)], 16, DICT_INFO[d]["lang"])
    return Found([], other=other if lex.entries(word, other) else "", near=near)


# ---------------------------------------------------------------- entries by their meaning

def in_english(lex: Lexicon, d: str, text: str, most: int = 400) -> list[tuple[int, str, int | None, str]]:
    """[(entry's number, headword, homonym, meaning)] of a dictionary's entries whose meaning has this in it. Those that mean just
    that are first, then those where it's a word of its own, near the beginning, in a short meaning."""
    q = text.strip().lower()
    if not q:
        return []
    rows = lex.for_dict(d).db.execute(
        "SELECT id, head, hom, gloss FROM entries WHERE dict=? AND gloss != '' "
        "AND instr(lower(gloss), ?) > 0 LIMIT 5000", (d, q)).fetchall()
    word = re.compile(rf"(?<![a-z]){re.escape(q)}(?![a-z])")

    def rank(r):
        g = r[3].lower()
        m = word.search(g)
        first = re.split(r"[,;:(]", g, maxsplit=1)[0].strip()
        return (m is None, first not in (q, "to " + q, "a " + q, "the " + q),
                (m.start() if m else g.find(q)) > 0, len(g))

    return sorted(rows, key=rank)[:most]


# ---------------------------------------------------------------- headwords, as they're typed

def beginning(lex: Lexicon, d: str, text: str, most: int = 60) -> list[tuple[int, str, int | None, str]]:
    """[(entry's number, headword, homonym, meaning)] of the headwords that begin with what's typed so far, those that are just
    that first. In a Greek dictionary Latin letters are read as Greek, by their sound or as Beta Code."""
    db, found, rough = lex.for_dict(d).db, {}, text.strip().lower().startswith("h") and typed.is_latin(text)
    for way in _ways(d, text):
        for first in way[0]:
            for r in db.execute("SELECT id, head, hom, gloss, bare FROM entries WHERE dict=? AND bare >= ? AND bare < ? "
                                "AND bare GLOB ? ORDER BY bare NOT GLOB ?, bare, hom, id LIMIT ?",
                                (d, first, first + "\uffff", typed.glob(way, "*"), typed.glob(way), most)):
                found.setdefault(r[0], (len(r[4]) != len(way), rough and not has_rough(r[1]), r[4], r[2] or 0, r[0], r[:4]))
    return [r[5] for r in sorted(found.values(), key=lambda r: r[:5])[:most]]


def forms_typed(lex: Lexicon, d: str, text: str, most: int = 8) -> list[tuple[str, str]]:
    """[(form, headword)] of the forms that what's typed can be, spelled right, with the words they're of."""
    word = clean_word(text)
    if not _greek(d) or has_accent(word) and not typed.is_latin(text):
        return [(word, lemma) for lemma, _pos, _gloss in lex.candidates(word)[:most]] if word else []
    morph, out = lex.for_dict(d).morph, []
    if not morph.available:
        return []
    for way in _ways(d, text):
        for first in way[0]:
            begins = first if len(way) < 2 or len(way[1]) > 1 else first + way[1]
            out += morph.db.execute("SELECT DISTINCT key, lemma FROM forms WHERE bare >= ? AND bare < ? AND bare GLOB ? LIMIT ?",
                                    (begins, begins + "\uffff", typed.glob(way), most)).fetchall()
    return list(dict.fromkeys(out))[:most]


def spelled(d: str, text: str, head: str) -> bool:
    """Whether a headword is just what's typed, but for its accents."""
    letters = bare(head)
    return any(len(way) == len(letters) and all(c in its for c, its in zip(letters, way)) for way in _ways(d, text))


def has_rough(word: str) -> bool:
    """Whether a Greek word begins with a rough breathing: ὁδός, not ὀδός."""
    return "\u0314" in unicodedata.normalize("NFD", word[:2])


def _greek(d: str) -> bool:
    """Whether a dictionary's headwords can be typed with Latin letters."""
    return LANGUAGES[DICT_INFO[d]["lang"]].beta_code


def _ways(d: str, text: str) -> list[list[str]]:
    """How what's typed can be read in a dictionary: typed.ways() for Greek."""
    if _greek(d):
        return typed.ways(text)
    return [its] if (its := list(bare(text.strip()))) else []
