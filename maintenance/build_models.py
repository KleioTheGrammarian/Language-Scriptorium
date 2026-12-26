"""Make the phone's model of a language (scriptorium/importing/by_network.py) from the real one. It's run with the Python that has it:

    <the Python with OdyCy>   -m maintenance.build_models grc_odycy_joint_sm <folder>        makes odycy.db
    <the Python with LatinCy> -m maintenance.build_models la_core_web_md <folder>            makes latincy.db

What it leaves out is what Scriptorium has no use for: the parser, LatinCy's names of people and places, and OdyCy's fine-grained
tags. LatinCy's vectors are multiplied out beforehand, so that there are 96 numbers for each piece of a word and not 300."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import zlib

import numpy as np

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


def main() -> None:
    """Make it."""
    import spacy
    name, folder = sys.argv[1:3]
    nlp = spacy.load(name)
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
