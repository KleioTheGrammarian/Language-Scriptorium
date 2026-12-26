"""Reading a text with tables alone: which headword each spelling most often has, and what the tables of forms say of it. It's
what a computer falls back on without OdyCy or LatinCy, and what a phone reads with. A phone does it in small steps
(turns.py)."""
from __future__ import annotations

import json
from collections.abc import Generator, Iterable

from scriptorium.lang.greek import WORD_RE
from scriptorium.lang.languages import match_key
from scriptorium.lang.lemmafix import Resolver
from scriptorium.lang.tis import settle
from scriptorium.turns import finish


class Lookup:
    """Context-free fallback: most frequent headword for each spelling."""
    name = "lookup"

    def __init__(self, table: str | Iterable[tuple[str, str, str, str, int]]):
        """table: the path of OdyCy's, or its rows as rows() gives them."""
        self.exact: dict[str, tuple] = {}
        self.keyed: dict[str, tuple] = {}
        for form, *its in self.rows(table) if isinstance(table, str) else table:
            rec = self.exact[form] = tuple(its)
            k = match_key(form)
            if k not in self.keyed or self.keyed[k][3] < rec[3]:
                self.keyed[k] = rec

    @staticmethod
    def rows(path: str) -> list[tuple[str, str, str, str, int]]:
        """OdyCy's table, a file of JSON: (a spelling, its headword, part of speech and features, how often it comes)."""
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        out = []
        for form, entries in raw.items():
            best = max(entries, key=lambda e: e["frequency"])
            feats = "|".join(f"{k}={v}" for k, v in sorted(best.items())
                             if k not in ("form", "lemma", "upos", "frequency") and v)
            out.append((form, best["lemma"], best["upos"], feats, sum(e["frequency"] for e in entries)))
        return out

    def find(self, w: str):
        """(lemma, pos, feats, frequency) for a spelling, or None."""
        return self.exact.get(w) or self.exact.get(w.lower()) or self.keyed.get(match_key(w))

    def guess(self, w: str):
        """(headword, part of speech, features) for a spelling. One that isn't in the table is its own
        headword: a name if it has a capital, or else X, unknown."""
        rec = self.find(w)
        if rec:
            return rec[0], rec[1], rec[2]
        if w[:1].isupper():
            return w, "PROPN", ""
        return w, "X", ""

    def lemmatize(self, chunks: list[str]):
        """For each chunk of text, its words: [(start, end, word, headword, part of speech, features)]."""
        for text in chunks:
            row = []
            for m in WORD_RE.finditer(text):
                lemma, pos, feats = self.guess(m.group())
                row.append((m.start(), m.end(), m.group(), lemma, pos, feats))
            yield row


def chunk(passages, limit=900):
    """Group passages into chunks of about `limit` characters (so verse lines
    get some sentence context) and remember where each passage starts."""
    chunks, spans, buf, starts, size = [], [], [], [], 0
    for i, (_, kind, text) in enumerate(passages):
        if kind in ("sp", "h"):                 # speaker names and headings aren't read
            continue
        if buf and size + len(text) > limit:
            chunks.append("\n".join(buf))
            spans.append(starts)
            buf, starts, size = [], [], 0
        starts.append((i, size))
        buf.append(text)
        size += len(text) + 1
    if buf:
        chunks.append("\n".join(buf))
        spans.append(starts)
    return chunks, spans


def lemmatize_passages(engine, passages, resolver: Resolver | None = None):
    """The words of each passage, with their places counted from its start. Passages are read in chunks, so a
    line of verse has its neighbours round it, and the words are then dealt back out. With a resolver,
    headwords no dictionary has are repaired."""
    return finish(lemmatizing(engine, passages, resolver))


def lemmatizing(engine, passages, resolver: Resolver | None = None) -> Generator[None, None, list[list]]:
    """The same in small steps, for an engine that takes them: it gives None in between (by_network.py)."""
    chunks, spans = chunk(passages)
    per_passage, n = [[] for _ in passages], -1
    for toks in engine.lemmatize(chunks):
        if toks is None:
            yield
            continue
        n += 1
        starts = spans[n]
        if resolver is not None and resolver.available:
            toks = resolver.repair(toks, chunks[n])
        else:
            toks = settle(toks, chunks[n])          # (τις and τίς need no dictionary)
        bounds = [(i, off, off + len(passages[i][2])) for i, off in starts]
        for start, end, form, lemma, pos, feats in toks:
            for i, lo, hi in bounds:
                if lo <= start < hi:
                    per_passage[i].append((start - lo, min(end, hi) - lo, form, lemma, pos, feats))
                    break
    return per_passage
