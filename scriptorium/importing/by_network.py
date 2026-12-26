"""Reading words in their sentence as OdyCy and LatinCy do, without what those two need on a computer (spaCy, numpy). A phone
reads with it. The same steps, one after another: a text is cut into words and signs by the model's own rules; each is looked
at as spaCy looks at it (its letters, its beginning, its end, its shape); a small network says from that and from the words
around it what part of speech and which form it is; and its headword comes from the model's table, or from the rules the
network chooses among.

A model is one file, which maintenance/build_models.py makes from the real one. Nearly all its numbers are kept in a byte
each, which makes it a tenth as large and changes the reading of about one word in five hundred. The network itself is a few
hundred thousand multiplications for each word. A phone's browser does those (phone/network.js); InPython here does the same,
slowly, for the tests."""
from __future__ import annotations

import json
import math
import re
import sqlite3
import struct
import unicodedata
import zlib
from array import array
from collections.abc import Generator, Iterable
from contextlib import closing
from functools import lru_cache

M64, M32 = (1 << 64) - 1, (1 << 32) - 1
FIRST = 3                       # rules the network may choose for a headword, the likeliest first
AT_ONCE = 64                    # words read in one step
MOST = 40_000                   # words that are known at a time: each takes some room
LONGEST = 4                     # signs that a rule can put together


# ---------------------------------------------------------------- how spaCy turns text into numbers

def hash_text(text: str) -> int:
    """The number that stands for a text: MurmurHash64A, with 1 to begin with."""
    data, m = text.encode(), 0xC6A4A7935BD1E995
    n = len(data)
    h = (1 ^ (n * m)) & M64
    whole = n // 8
    for k in struct.unpack_from(f"<{whole}Q", data):
        k = (k * m) & M64
        k = ((k ^ (k >> 47)) * m) & M64
        h = ((h ^ k) * m) & M64
    if rest := data[whole * 8:]:
        h = ((h ^ int.from_bytes(rest, "little")) * m) & M64
    h = ((h ^ (h >> 47)) * m) & M64
    return h ^ (h >> 47)


def _mixed(x: int) -> int:
    x = ((x ^ (x >> 33)) * 0xFF51AFD7ED558CCD) & M64
    x = ((x ^ (x >> 33)) * 0xC4CEB9FE1A85EC53) & M64
    return x ^ (x >> 33)


C1, C2 = 0x87C37B91114253D5, 0x4CF5AD432745937F


def _turned(x: int, by: int) -> int:
    return ((x << by) | (x >> (64 - by))) & M64


def hash_number(key: int, seed: int) -> tuple[int, int, int, int]:
    """Four numbers for a number: MurmurHash3's 128 bits, as thinc has them for eight bytes."""
    a = (seed ^ (_turned((key * C1) & M64, 31) * C2) & M64) ^ 8
    b = seed ^ 8
    a = (a + b) & M64
    b = (b + a) & M64
    a, b = _mixed(a), _mixed(b)
    a = (a + b) & M64
    b = (b + a) & M64
    return a & M32, a >> 32, b & M32, b >> 32


def hash_bytes(data: bytes, seed: int) -> tuple[int, int, int, int]:
    """Four numbers for some bytes: MurmurHash3's 128 bits."""
    n, a, b = len(data), seed, seed
    whole = n // 16
    its = struct.unpack_from(f"<{whole * 2}Q", data)
    for i in range(0, whole * 2, 2):
        a ^= (_turned((its[i] * C1) & M64, 31) * C2) & M64
        a = ((_turned(a, 27) + b) * 5 + 0x52DCE729) & M64
        b ^= (_turned((its[i + 1] * C2) & M64, 33) * C1) & M64
        b = ((_turned(b, 31) + a) * 5 + 0x38495AB5) & M64
    rest = data[whole * 16:]
    if len(rest) > 8:
        b ^= (_turned((int.from_bytes(rest[8:], "little") * C2) & M64, 33) * C1) & M64
    if rest:
        a ^= (_turned((int.from_bytes(rest[:8], "little") * C1) & M64, 31) * C2) & M64
    a, b = a ^ n, b ^ n
    a = (a + b) & M64
    b = (b + a) & M64
    a, b = _mixed(a), _mixed(b)
    a = (a + b) & M64
    b = (b + a) & M64
    return a & M32, a >> 32, b & M32, b >> 32


def shape(text: str) -> str:
    """How a word looks: Xxxxx, dd. Of the same sign no more than four in a row."""
    if len(text) >= 100:
        return "LONG"
    out, last, seq = [], "", 0
    for ch in text:
        its = ("X" if ch.isupper() else "x") if ch.isalpha() else "d" if ch.isdigit() else ch
        seq = seq + 1 if its == last else 0
        last = its
        if seq < 4:
            out.append(its)
    return "".join(out)


# ---------------------------------------------------------------- a text's words and signs

class Cutter:
    """Cuts a text as spaCy's tokenizer does, by the rules of a model: signs that a word can begin and end with, or have in it,
    and what's to be left whole or cut in a way of its own."""

    def __init__(self, prefix: str, suffix: str, infix: str, whole: dict[str, list[str]]):
        self.prefix, self.suffix, self.infix = re.compile(prefix), re.compile(suffix), re.compile(infix)
        self.whole = whole
        self._known: dict[str, list[str]] = {}

    def cut(self, text: str) -> list[tuple[int, str]]:
        """[(where it starts, a word or a sign)]. A space belongs to what's before it; any other, such as a new line, counts."""
        out, at = [], 0
        for m in re.finditer(r"\S+|\s+", text):
            its = m.group()
            if its.isspace():
                its, at = (its[1:], m.start() + 1) if its[0] == " " and m.start() else (its, m.start())
                if its:
                    out.append((at, its))
                continue
            at = m.start()
            for part in self._known.get(its) or self.whole.get(its) or self._one(its):
                out.append((at, part))
                at += len(part)
        return out

    def _one(self, its: str) -> list[str]:
        before, after, span, size = [], [], its, -1
        while span and len(span) != size and span not in self.whole:
            size = len(span)
            a = self.prefix.search(span)
            a = a.end() - a.start() if a else 0
            if a and span[a:] in self.whole:
                before.append(span[:a])
                span = span[a:]
                break
            z = self.suffix.search(span[a:])
            z = z.end() - z.start() if z else 0
            if z and span[:-z] in self.whole:
                after.append(span[-z:])
                span = span[:-z]
                break
            if a and z and a + z > size:
                z = 0
            if a:
                before.append(span[:a])
            if z:
                after.append(span[-z:])
            span = span[a:size - z]
        parts = self.whole.get(span) or self._inside(span) if span else []
        self._known[its] = out = self._together([*before, *parts, *reversed(after)])
        return out

    def _together(self, parts: list[str]) -> list[str]:
        """Signs that were cut apart, and that a rule wants whole: spaCy takes ;) for a face, in Greek too."""
        out, k = [], 0
        while k < len(parts):
            end = next((z for z in range(min(len(parts), k + LONGEST), k + 1, -1) if "".join(parts[k:z]) in self.whole), k)
            out += self.whole["".join(parts[k:end])] if end > k else [parts[k]]
            k = max(end, k + 1)
        return out

    def _inside(self, span: str) -> list[str]:
        out, at = [], 0
        for m in self.infix.finditer(span):
            if m.start() == at:
                continue
            out += [span[at:m.start()], span[m.start():m.end()]]
            at = m.end()
        return [*out, span[at:]] if span[at:] else out


# ---------------------------------------------------------------- the rules for headwords

class Trees:
    """The rules that turn a form into its headword (spaCy's edit trees). Each keeps the middle of a form and does something with
    its two ends, [letters before, letters after, the rule for those, and for these], or puts one text in another's place."""

    def __init__(self, its: list):
        self.its = its

    def apply(self, n: int, form: str) -> str | None:
        """The headword, or None if the rule doesn't fit the form."""
        tree = self.its[n]
        if len(tree) == 2:
            return tree[1] if form == tree[0] else None
        a, z, first, last = tree
        end = len(form) - z
        if a > end:
            return None
        before = self.apply(first, form[:a]) if first >= 0 else ""
        after = self.apply(last, form[end:]) if last >= 0 else ""
        return None if before is None or after is None else before + form[a:end] + after


# ---------------------------------------------------------------- the network

class InPython:
    """The network, in plain Python: right, and hundreds of times slower than a phone's browser does it. (`load` is given a
    model's numbers: for each table its name, rows, columns, how many bytes a number has, the numbers, and what a row's are to
    be multiplied by.)"""

    def __init__(self):
        self.tables: dict[str, list[list[float]]] = {}
        self.first: list[list[float]] = []              # what the first layer makes of each word that's known

    def load(self, name: str, rows: int, columns: int, size: int, data: bytes, scale: bytes) -> None:
        """Take one table."""
        its, by = array("b" if size == 1 else "h", data), array("f", scale)
        self.tables[name] = [[x * by[r] for x in its[r * columns:(r + 1) * columns]] for r in range(rows)]

    def ready(self, layers: int, tables: int, vectors: bool) -> None:
        """That was all: how many layers there are after the first one, how many tables of letters, and whether there are
        vectors."""
        self.layers, self.kinds, self.vectors = layers, tables, vectors

    def _layer(self, x: list[float], n: int) -> list[float]:
        w, b, norm = self.tables[f"w{n}"], self.tables[f"b{n}"][0], self.tables[f"n{n}"]
        wide = len(norm[0])
        pieces = len(w) // wide
        out = [max(sum(map(float.__mul__, w[k * pieces + p], x)) + b[k * pieces + p] for p in range(pieces)) for k in range(wide)]
        mean = sum(out) / wide
        by = 1 / math.sqrt(sum((v - mean) ** 2 for v in out) / wide + 1e-8)
        return [(v - mean) * by * g + s for v, g, s in zip(out, *norm)]

    def forget(self) -> None:
        """Forget the words that are known."""
        self.first.clear()

    def words(self, rows: bytes, more: bytes, ends: bytes) -> None:
        """Take words that weren't known: for each, four rows of each table of letters; and its rows of the vectors, those of
        all of them one after another, with where each word's end."""
        rows, more, ends = array("I", rows), array("I", more), array("I", ends)
        each, start = 4 * self.kinds, 0
        for k in range(len(rows) // each):
            x = []
            for t in range(self.kinds):
                its = [self.tables[f"e{t}"][r] for r in rows[k * each + 4 * t:k * each + 4 * t + 4]]
                x += map(sum, zip(*its))
            if self.vectors:
                its = [self.tables["v"][r] for r in more[start:ends[k]]]
                x += [sum(column) / len(its) for column in zip(*its)] if its else [0.0] * len(self.tables["v"][0])
                start = ends[k]
            self.first.append(self._layer(x, 0))

    def read(self, ids: bytes, start: int, end: int, wants: bytes) -> bytes:
        """Read the words from one to another of some, each by its number. For each, which form it is, and if it's wanted, the
        rules for its headword, FIRST of them."""
        wide = len(self.tables["n0"][0])
        x = [self.first[i] for i in array("I", ids)]
        no = [0.0] * wide
        for n in range(1, self.layers + 1):             # (spaCy has as many nothings around a text as there are layers)
            y = [no] * (self.layers if n == 1 else 0) + x + [no] * (self.layers if n == 1 else 0)
            x = [[a + b for a, b in zip(y[k], self._layer([*(y[k - 1] if k else no), *y[k], *(y[k + 1] if k + 1 < len(y) else no)], n))]
                 for k in range(len(y))]
        out = array("I")
        for k in range(start, end):
            its = x[k + self.layers]
            out.append(self._best("m", its, 1)[0])
            out.extend(self._best("l", its, FIRST) if wants[k - start] else [0] * FIRST)
        return out.tobytes()

    def _best(self, name: str, x: list[float], n: int) -> list[int]:
        scores = [sum(map(float.__mul__, w, x)) + b for w, b in zip(self.tables[name], self.tables[f"b{name}"][0])]
        return sorted(range(len(scores)), key=lambda k: -scores[k])[:n]


# ---------------------------------------------------------------- a model

class Model:
    """One model: its file, and the network that's run with its numbers."""

    def __init__(self, path: str, network=None):
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
            its = {k: json.loads(zlib.decompress(v)) for k, v in db.execute("SELECT name, its FROM parts")}
            about = its["about"]
            self.name, self.lang, self.norms, self.floret = about["name"], about["lang"], its["norms"], about.get("floret")
            self.seeds, self.sizes, self.first = about["seeds"], about["sizes"], about["first"]
            self.cutter = Cutter(*(its["cutting"][k] for k in ("prefix", "suffix", "infix")), its["cutting"]["whole"])
            self.labels = [tuple(x) for x in its["labels"]]                 # (part of speech, form)
            self.trees, self.chosen = Trees(its["trees"]), its["chosen"]    # (which rule each of the network's answers is)
            self.heads: dict = its["heads"]
            self.net = network or InPython()
            for row in db.execute("SELECT name, rows, columns, size, its, scale FROM tables"):
                self.net.load(*row)
        self.layers = about["layers"]
        self.net.ready(self.layers, len(self.seeds), self.floret is not None)
        self._ids: dict[str, int] = {}
        self._symbols: dict[str, int] = its["symbols"]                      # (those have a number of their own)
        self._rows = lru_cache(maxsize=20000)(self._rows_of)

    def _rows_of(self, text: str, table: int) -> tuple[int, ...]:
        key = self._symbols.get(text)
        return tuple(x % self.sizes[table] for x in hash_number(hash_text(text) if key is None else key, self.seeds[table]))

    def _vector(self, text: str) -> list[int]:
        """The rows of the vectors for a word: those of its pieces of three to six letters."""
        f = self.floret
        key = f["bow"] + text + f["eow"]
        pieces = [key, *(key[a:a + n] for n in range(f["minn"], f["maxn"] + 1) for a in range(len(key) - n + 1))]
        return [h % f["rows"] for x in pieces for h in hash_bytes(x.encode(), f["hash_seed"])[:f["hash_count"]]]

    def numbers(self, words: Iterable[str]) -> array:
        """The numbers that the network knows these words by. What's new is made known to it."""
        ids, rows, more, ends, out = self._ids, array("I"), array("I"), array("I"), array("I")
        if len(ids) > MOST:
            ids.clear()
            self.net.forget()
        for w in words:
            n = ids.get(w)
            if n is None:
                n = ids[w] = len(ids)
                for t, its in enumerate((self.norms.get(w, w.lower()), w[0], w[-3:], shape(w))):
                    rows.extend(self._rows(its, t))
                if self.floret:
                    more.extend(self._vector(w))
                    ends.append(len(more))
            out.append(n)
        if rows:
            self.net.words(rows.tobytes(), more.tobytes(), ends.tobytes())
        return out

    def reading(self, words: list[str], wants) -> Generator[None, None, list[tuple[str, str, list[int]]]]:
        """Read some words together, in small steps: for each its part of speech, its form, and if wants(word), the rules for its
        headword."""
        ids, out = self.numbers(words), []
        yield
        near = self.layers
        for a in range(0, len(words), AT_ONCE):
            z = min(len(words), a + AT_ONCE)
            # (the words around them, so far as they count: the first of the text have as many nothings before them)
            lo, hi = max(0, a - near), min(len(words), z + near)
            got = array("I", self.net.read(ids[lo:hi].tobytes(), a - lo, z - lo, bytes(bool(wants(w)) for w in words[a:z])))
            for k in range(z - a):
                label, *rules = got[k * (1 + FIRST):(k + 1) * (1 + FIRST)]
                out.append((*self.labels[label], rules))
            yield
        return out

    def by_rule(self, form: str, rules: list[int]) -> str | None:
        """A headword by the first of these rules that fits."""
        for n in rules[:self.first]:
            if (its := self.trees.apply(self.chosen[n], form)) is not None:
                return its
        return None


# ---------------------------------------------------------------- the two of them, as importing asks a reader

class OdyCy:
    """Greek, as OdyCy reads it on a computer: the parts of speech and forms are the network's, and a headword is that of OdyCy's
    table for the form that a word has there, or of its second table, or by the rules."""
    name = "odycy"

    def __init__(self, path: str, network=None):
        self.model = Model(path, network)

    def lemmatize(self, chunks: list[str]) -> Generator:
        """For each chunk of text, its words: [(start, end, word, headword, part of speech, features)]. It's None now and then
        before that, for something else to have a turn."""
        model = self.model
        for text in chunks:
            cut = model.cutter.cut(text)
            read = yield from model.reading([w for _, w in cut], lambda w: w.lower() not in model.heads)
            yield [(at, at + len(w), w, self._headword(w, pos, feats, rules), pos, feats)
                   for (at, w), (pos, feats, rules) in zip(cut, read)]

    def _headword(self, word: str, pos: str, feats: str, rules: list[int]) -> str:
        its = self.model.heads.get(word.lower())
        if its is None:
            return self.model.by_rule(word, rules) or word
        if isinstance(its, str):
            return its
        form = dict(x.split("=") for x in feats.split("|") if x)
        for n, wanted in enumerate((pos, *(form.get(k, "") for k in MATCHED))):
            if not (fits := [x for x in its if x[2][n] == wanted]):
                break
            its = fits
        return max(its, key=lambda x: x[1])[0]


class LatinCy:
    """Latin, as it's read on a computer with LatinCy: that says what a word is in its sentence, and Whitaker's tables what it
    can be (latin_morph.LatinInContext). words: those tables."""
    name = "latincy"

    def __init__(self, path: str, words, network=None):
        self.model, self.tables, self.known = Model(path, network), words, words.known

    def lemmatize(self, chunks: list[str]) -> Generator:
        """The same for Latin."""
        for text in chunks:
            plain, places = as_read(text)
            cut = []
            for at, w in self.model.cutter.cut(plain):
                if w[-3:].lower() in ENCLITIC and len(w) > 3 and w.lower() not in NOT_ENCLITIC:
                    cut += [(at, w[:-3], False), (at + len(w) - 3, w[-3:], True)]
                else:
                    cut.append((at, w, False))
            read = yield from self.model.reading([w for _, w, _ in cut], str.isalpha)
            tokens = []
            for (at, w, tacked), (pos, feats, rules) in zip(cut, read):
                lemma = w.lower() if tacked else self.model.by_rule(w, rules) or w.lower()
                if tacked or lemma == "sum":
                    pos = "CCONJ" if tacked else "AUX"
                start = places[at]
                tokens.append([text[start:places[at + len(w)]], start, pos, "", 0,
                               lemma if pos == "PROPN" else lemma[:1].lower() + lemma[1:], feats])
            yield [t[:6] for t in self.tables.words(text, tokens)]


# what's asked of OdyCy's table after the part of speech, in this order (maintenance/build_models.py)
MATCHED = ("Tense", "VerbForm", "Voice", "Case", "Gender", "Number", "Degree", "Mood", "Person", "Aspect", "Definite", "PronType",
           "Polarity", "Poss", "Reflex")
ENCLITIC = ("que", "qve")
# words with -que that LatinCy leaves whole
NOT_ENCLITIC = frozenset("""
absque abusque adaeque adusque aeque antique atque circumundique conseque cuicumque cuique cuiuscumque cuiusque cumque cunque denique
deque donique hucusque inique inseque itaque longinque namque neque oblique peraeque pleraeque pleramque pleraque plerarumque plerasque
plerique plerisque pleroque plerorumque plerosque plerumque plerusque praecoque propinque quacumque quaecumque quaeque qualiscumque
quamcumque quamque quandocumque quandoque quantuluscumque quantumcumque quantuscumque quaque quarumcumque quarumque quascumque quasque
quemcumque quemque quibuscumque quibusque quicque quicumque quidcumque quidque quinque quique quisque quocumque quodcumque quodque
quomodocumque quomque quoque quorumcumque quorumque quoscumque quosque quotacumque quotcumque quotienscumque quotiensque quotusquisque
quousque relinque simulatque torque ubicumque ubique unamquamque unaquaeque unaquaque undecumque undique unicuique uniuscuiusque
unoquoque unumquemque unumquidque unumquodque unusquisque usque usquequaque utcumque utercumque uterque utique utraeque utramque
utraque utrarumque utrasque utrimque utrique utrisque utriusque utrobique utroque utrorumque utrosque utrubique utrumque""".split())


def as_read(text: str) -> tuple[str, list[int]]:
    """Latin as LatinCy reads it: without marks, with u for v and i for j, æ in two letters, and one space where there are
    more or a new line. And where in the text each letter of that is, with the end of the text."""
    out, places = [], []
    for k, ch in enumerate(text):
        if ch.isspace():
            if out and out[-1] != " ":
                out.append(" ")
                places.append(k)
            continue
        for c in unicodedata.normalize("NFD", LETTERS.get(ch, ch)):
            if unicodedata.category(c) != "Mn":
                out.append(LETTERS.get(c, c))
                places.append(k)
    return "".join(out), [*places, len(text)]


LETTERS = {"æ": "ae", "œ": "oe", "Æ": "Ae", "Œ": "Oe", "v": "u", "V": "U", "j": "i", "J": "I"}
