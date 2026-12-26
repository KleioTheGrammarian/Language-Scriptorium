"""Make the phone's model of a language (scriptorium/importing/by_network.py) from the real one. It's run with the Python that has it:

    <the Python with OdyCy>   -m maintenance.build_models grc_odycy_joint_sm <folder>        makes odycy.db
    <the Python with LatinCy> -m maintenance.build_models la_core_web_md <folder>            makes latincy.db

With --compare <a data folder> after that, it says how often the small one reads the words of the texts there as the real one does. The
folder is one of Scriptorium's own, with library.db and latin.db in it, and is only read.

What it leaves out is what Scriptorium has no use for: the parser, LatinCy's names of people and places, and OdyCy's fine-grained
tags. LatinCy's vectors are multiplied out beforehand, so that there are 96 numbers for each piece of a word and not 300."""
from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import sys
import zlib

import numpy as np

from scriptorium.importing.by_network import FIRST, LatinCy, OdyCy
from scriptorium.importing.by_tables import chunk
from scriptorium.lang.languages import LANGUAGES

NAMES = {"grc": "odycy", "la": "latincy"}
MATCHED = ("upos", "Tense", "VerbForm", "Voice", "Case", "Gender", "Number", "Degree", "Mood", "Person", "Aspect", "Definite",
           "PronType", "Polarity", "Poss", "Reflex")            # what OdyCy's table is asked by, in its order


def small(name: str, a: np.ndarray) -> tuple[int, int, int, bytes, bytes]:
    """A table with one byte for each number, or two for those of the layers, and what each row's are to be multiplied by."""
    a = np.atleast_2d(np.asarray(a, np.float32))
    size = 1 if name[0] in "evl" else 2                 # (the letters, the vectors and the rules for headwords: nearly all of it)
    by = np.maximum(np.abs(a).max(1), 1e-12) / (127 if size == 1 else 32767)
    return *a.shape, size, np.rint(a / by[:, None]).astype(f"<i{size}").tobytes(), by.astype("<f4").tobytes()



def network(nlp) -> tuple[dict, dict]:
    """(about it, its tables) from the parts that see the words and name their forms."""
    tables, sizes, seeds, layers = {}, [], [], 0
    tok2vec = nlp.get_pipe("tok2vec").model
    statics = None
    for m in tok2vec.walk():
        if m.name == "hashembed":
            tables[f"e{len(seeds)}"] = m.get_param("E")
            sizes.append(m.get_param("E").shape[0])
            seeds.append(m.attrs["seed"])
        elif m.name == "static_vectors":
            statics = nlp.vocab.vectors.data @ m.get_param("W").T
    maxout = [m for m in tok2vec.walk() if m.name == "maxout"]
    norms = [m for m in tok2vec.walk() if m.name == "layernorm"]
    for n, (w, norm) in enumerate(zip(maxout, norms, strict=True)):
        its = w.get_param("W")
        tables[f"w{n}"], tables[f"b{n}"] = its.reshape(-1, its.shape[-1]), w.get_param("b").reshape(1, -1)
        tables[f"n{n}"] = np.stack([norm.get_param("G"), norm.get_param("b")])
        layers = n
    if statics is not None:
        tables["v"] = statics
    for name, pipe in (("m", "morphologizer"), ("l", "trainable_lemmatizer")):
        softmax = next(m for m in nlp.get_pipe(pipe).model.walk() if m.name == "softmax")
        tables[name], tables[f"b{name}"] = softmax.get_param("W"), softmax.get_param("b").reshape(1, -1)
    about = {"seeds": seeds, "sizes": sizes, "layers": layers, "first": nlp.get_pipe("trainable_lemmatizer").top_k}
    v = nlp.vocab.vectors
    if statics is not None:
        about["floret"] = {"rows": v.shape[0], "minn": v.minn, "maxn": v.maxn, "hash_count": v.hash_count, "hash_seed": v.hash_seed,
                           "bow": v.bow, "eow": v.eow}
    return about, tables


def trees(nlp) -> tuple[list, list[int]]:
    """(the rules, which of them each answer of the network is)."""
    pipe = nlp.get_pipe("trainable_lemmatizer")
    none, out = 0xFFFFFFFF, []
    for t in json_trees(pipe):
        out.append([t["orig"], t["subst"]] if "orig" in t else [
            t["prefix_len"], t["suffix_len"], *(-1 if t[k] == none else t[k] for k in ("prefix_tree", "suffix_tree"))])
    return out, [int(x) for x in pipe.cfg["labels"]]


def json_trees(pipe) -> list[dict]:
    """The rules as spaCy writes them down."""
    import srsly
    strings = pipe.vocab.strings
    out = []
    for t in srsly.msgpack_loads(pipe.trees.to_bytes())["trees"]:
        out.append({"orig": strings[t["orig"]], "subst": strings[t["subst"]]} if "orig" in t else t)
    return out


def labels(nlp) -> list[list[str]]:
    """[part of speech, form] for each answer."""
    out = []
    for label in nlp.get_pipe("morphologizer").labels:
        its = [x for x in label.split("|") if x and x != "_"]
        pos = next((x[4:] for x in its if x.startswith("POS=")), "")
        out.append([pos, "|".join(sorted(x for x in its if not x.startswith("POS=")))])
    return out


def cutting(nlp) -> dict:
    """The rules that a text is cut by."""
    t = nlp.tokenizer
    return {"prefix": t.prefix_search.__self__.pattern, "suffix": t.suffix_search.__self__.pattern,
            "infix": t.infix_finditer.__self__.pattern,
            "whole": {k: [x[65] if 65 in x else x["ORTH"] for x in v] for k, v in t.rules.items()}}


def norms(nlp) -> dict[str, str]:
    """What spaCy takes for a word's plain form where that isn't just the word in small letters: δέ for δ’ and for δὲ."""
    from spacy.lang.norm_exceptions import BASE_NORMS
    from spacy.symbols import NORM, ORTH
    out = dict(BASE_NORMS)
    for rule in nlp.tokenizer.rules.values():
        out |= {x[ORTH]: x[NORM] if isinstance(x[NORM], str) else nlp.vocab.strings[x[NORM]] for x in rule if NORM in x}
    return {k: v for k, v in out.items() if v != k.lower()}


def symbols() -> dict[str, int]:
    """The texts that spaCy has numbers of its own for."""
    from spacy.symbols import IDS
    return {k: v for k, v in IDS.items() if k}


def heads(nlp) -> dict:
    """OdyCy's table: {a spelling: its headword}, or if that depends on the form, a list of [headword, how often, part of speech,
    form]. After those the ones of its second table."""
    if "frequency_lemmatizer" not in nlp.pipe_names:
        return {}
    pipe, out = nlp.get_pipe("frequency_lemmatizer"), {}
    for form, its in pipe.table.items():
        out[form] = its[0]["lemma"] if len({e["lemma"] for e in its}) == 1 else [
            [e["lemma"], e["frequency"], [e.get(k, "") or "" for k in MATCHED]] for e in its]
    return {**pipe.lookup, **out}


class Numpy:
    """The network with numpy, for comparing: as by_network.InPython, and quick."""

    def __init__(self):
        self.t, self.first = {}, []

    def load(self, name, rows, columns, size, data, scale):
        """Take one table."""
        self.t[name] = np.frombuffer(data, f"<i{size}").reshape(rows, columns) * np.frombuffer(scale, np.float32)[:, None]

    def ready(self, layers, kinds, vectors):
        """That was all."""
        self.layers, self.kinds, self.vectors = layers, kinds, vectors

    def _layer(self, x, n):
        y = (x @ self.t[f"w{n}"].T + self.t[f"b{n}"][0]).reshape(len(x), self.t[f"n{n}"].shape[1], -1).max(-1)
        return (y - y.mean(1, keepdims=True)) / np.sqrt(y.var(1, keepdims=True) + 1e-8) * self.t[f"n{n}"][0] + self.t[f"n{n}"][1]

    def forget(self):
        """Forget the words that are known."""
        self.first.clear()

    def words(self, rows, more, ends):
        """Take words that weren't known."""
        rows, more, ends = (np.frombuffer(x, np.uint32) for x in (rows, more, ends))
        x = [self.t[f"e{k}"][its].sum(1) for k, its in enumerate(rows.reshape(-1, self.kinds, 4).swapaxes(0, 1))]
        if self.vectors:
            x.append(np.stack([self.t["v"][more[a:z]].mean(0) for a, z in zip([0, *ends], ends)]))
        self.first.extend(self._layer(np.concatenate(x, 1), 0))

    def read(self, ids, start, end, wants):
        """Read the words from one to another."""
        x = np.pad(np.stack([self.first[i] for i in np.frombuffer(ids, np.uint32)]), ((self.layers,) * 2, (0, 0)))
        for n in range(1, self.layers + 1):
            y = np.pad(x, ((1, 1), (0, 0)))
            x = x + self._layer(np.concatenate([y[:-2], y[1:-1], y[2:]], 1), n)
        x, out = x[self.layers + start:self.layers + end], np.zeros((end - start, 1 + FIRST), np.uint32)
        out[:, 0] = (x @ self.t["m"].T + self.t["bm"]).argmax(1)
        if len(k := np.flatnonzero(np.frombuffer(wants, np.uint8))):
            out[k, 1:] = np.argsort(-(x[k] @ self.t["l"].T + self.t["bl"]), 1, kind="stable")[:, :FIRST]
        return out.tobytes()


def compare(nlp, path: str, data: str, some: int = 10) -> None:
    """Read `some` pieces of each text in the language with both, and print how often they say the same of a word."""
    space, pieces = LANGUAGES[nlp.lang].namespace, []
    with contextlib.closing(sqlite3.connect(f"file:{os.path.join(data, 'library.db')}?mode=ro", uri=True)) as db:
        for urn, in db.execute("SELECT urn FROM works ORDER BY urn").fetchall():
            if space in urn:
                its = chunk(db.execute("SELECT cite, kind, text FROM passages WHERE urn = ? ORDER BY seq", (urn,)).fetchall())[0]
                pieces += its[::max(1, len(its) // some)][:some]
    if nlp.lang == "grc":
        real = [[(t.idx, t.text, t.lemma_ or t.text, t.pos_, str(t.morph)) for t in doc] for doc in nlp.pipe(pieces)]
        small = OdyCy(path, Numpy())
    else:
        from scriptorium.lang.latin_morph import LatinInContext
        from scriptorium.production.reading import as_read
        from scriptorium.tools.read_sentences import tokens
        words = LatinInContext(os.path.join(data, "latin.db"))
        asked = [as_read(x, "la") for x in pieces]
        real = [[(s, w, *its) for s, _, w, *its, _ in words.words(x, tokens(doc, a))] for x, a, doc in zip(pieces, asked, nlp.pipe(asked))]
        small = LatinCy(path, words, Numpy())
    mine = [{s: its for s, _, *its in x} for x in small.lemmatize(pieces) if x is not None]
    both = [(its, m[s]) for r, m in zip(real, mine) for s, *its in r if any(c.isalpha() for c in its[0]) and s in m]
    total = sum(any(c.isalpha() for c in its[1]) for r in real for its in r)
    print(f"{total} words, {len(both) / total:.2%} cut the same; the same headword {sum(a[1] == b[1] for a, b in both) / len(both):.2%}, part of "
          f"speech {sum(a[2] == b[2] for a, b in both) / len(both):.2%}, form {sum(a[3] == b[3] for a, b in both) / len(both):.2%}")


def main() -> None:
    """Make it, or compare it."""
    import spacy
    name, folder = sys.argv[1:3]
    nlp = spacy.load(name)
    if sys.argv[3:4] == ["--compare"]:
        compare(nlp, os.path.join(folder, f"{NAMES[nlp.lang]}.db"), sys.argv[4])
        return
    about, tables = network(nlp)
    about |= {"name": NAMES[nlp.lang], "lang": nlp.lang, "of": f"{name} {nlp.meta['version']}"}
    cut = cutting(nlp)
    its, chosen = trees(nlp)
    parts = {"about": about, "cutting": cut, "norms": norms(nlp), "symbols": symbols(), "labels": labels(nlp), "trees": its, "chosen": chosen,
             "heads": heads(nlp)}
    path = os.path.join(folder, f"{about['name']}.db")
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    with db:
        db.execute("CREATE TABLE parts (name TEXT PRIMARY KEY, its BLOB)")
        db.execute("CREATE TABLE tables (name TEXT PRIMARY KEY, rows INTEGER, columns INTEGER, size INTEGER, its BLOB, scale BLOB)")
        db.executemany("INSERT INTO parts VALUES (?, ?)", [
            (k, zlib.compress(json.dumps(v, ensure_ascii=False, separators=(",", ":")).encode(), 9)) for k, v in parts.items()])
        db.executemany("INSERT INTO tables VALUES (?, ?, ?, ?, ?, ?)", [(k, *small(k, v)) for k, v in tables.items()])
    db.execute("VACUUM")
    db.close()
    print(f"{path}: {os.path.getsize(path) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
