"""Greek typed with Latin letters, as people write it who have no Greek keyboard, which few phones have: menis, logos, psyche,
angelos.

Such a word can be several in Greek (e is ε or η, o is ο or ω), so what's made of it is a pattern to look for (SQLite's GLOB)
among words without their accents. It's something else than Beta Code, in which every letter is one Greek one: mh=nis."""
from __future__ import annotations

import re
import unicodedata

from scriptorium.lang.greek import bare, beta_to_unicode

# what several letters are, before what each is by itself. An h that's none of these is a breathing: hodos, rhetor
SEVERAL = {"rrh": "ρρ", "nch": "γχ", "nkh": "γχ", "ng": "γγ", "nk": "γκ", "nx": "γξ", "th": "θ", "ph": "φ", "ch": "χ", "kh": "χ",
           "ps": "ψ"}
ONE = {"a": "α", "b": "β", "c": "κ", "d": "δ", "e": "εη", "f": "φ", "g": "γ", "h": "", "i": "ι", "j": "ι", "k": "κ", "l": "λ",
       "m": "μ", "n": "ν", "o": "οω", "p": "π", "q": "κ", "r": "ρ", "s": "σ", "t": "τ", "u": "υ", "v": "υ", "w": "ω", "x": "ξ",
       "y": "υ", "z": "ζ"}
LONG = {"e": "η", "o": "ω"}                             # with a line or a roof above: logō
_PIECE = re.compile(f"{'|'.join(SEVERAL)}|[a-z][\u0300-\u036f]*")
_LONG_MARK = re.compile("[\u0302\u0304]")
_LATIN, _GREEK = re.compile("[A-Za-z]"), re.compile("[Ͱ-Ͽἀ-῿]")


def is_latin(text: str) -> bool:
    """Whether it's typed with Latin letters only."""
    return bool(_LATIN.search(text)) and not _GREEK.search(text)


def pattern(text: str) -> list[str]:
    """What each letter of a Greek word can be, typed as it sounds: menis is ["μ", "εη", "ν", "ι", "σ"]. Nothing if there's
    something in it that isn't a letter."""
    text, out, at = unicodedata.normalize("NFD", text.strip().lower()), [], 0
    for m in _PIECE.finditer(text):
        if m.start() != at:
            return []
        at, piece = m.end(), m[0]
        if piece in SEVERAL:
            out += SEVERAL[piece]
        elif letters := LONG.get(piece[0], "") if _LONG_MARK.search(piece) else ONE[piece[0]]:
            out.append(letters)
    return out if at == len(text) else []


def ways(text: str) -> list[list[str]]:
    """The patterns that something typed can be read as: Greek letters as they are, and Latin ones by their sound and as Beta
    Code."""
    if not is_latin(text):
        return [its] if (its := list(bare(text.strip()))) else []
    sound, beta = pattern(text), list(bare(beta_to_unicode(text.strip())))
    return [way for way in ([sound] if sound == beta else [sound, beta]) if way]


def glob(way: list[str], more: str = "") -> str:
    """A pattern as GLOB wants it: μ[εη]νισ. more: "*" for words that go on."""
    return "".join(c if len(c) == 1 else f"[{c}]" for c in way) + more
