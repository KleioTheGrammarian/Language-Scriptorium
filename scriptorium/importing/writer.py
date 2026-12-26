"""library.db, as the importer writes it (texts/library.py is how the app reads it)."""
from __future__ import annotations

import json
import sqlite3
import time
from collections import Counter
from collections.abc import Generator

from scriptorium.importing.by_tables import Lookup
from scriptorium.importing.tei import PARSER
from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import LANGUAGES, lang_of_urn, match_key, word_re
from scriptorium.lang.tis import SOMEONE
from scriptorium.texts import mend, schema
from scriptorium.texts.moves import follow
from scriptorium.turns import finish

WORDS, ROWS = 200, 500          # how much is done in one step


class LibraryWriter:
    """Writes to library.db for the import tool. Headwords and parses are kept once each in tables of their
    own, and a text's words point to them by number."""

    def __init__(self, path: str, db: sqlite3.Connection | None = None):
        """db: a connection to it that there is already, for a phone, where two of them don't know of each other."""
        self.db = db or schema.connect(path, wait=30)
        self.lemma_ids = {k: i for i, k in self.db.execute("SELECT id, key FROM lemmas")}
        self.morph_ids = {(p, f): i for i, p, f in self.db.execute("SELECT id, pos, feats FROM morphs")}

    def lemma_id(self, lemma: str, pos: str) -> int:
        """The number of a headword, added if it's new."""
        key = match_key(lemma)
        i = self.lemma_ids.get(key)
        if i is None:
            cur = self.db.execute("INSERT INTO lemmas (lemma, key, pos) VALUES (?, ?, ?)",
                                  (nfc(lemma), key, pos))
            i = self.lemma_ids[key] = cur.lastrowid
        return i

    def morph_id(self, pos: str, feats: str) -> int:
        """The number of a parse (a part of speech and its features), added if it's new."""
        i = self.morph_ids.get((pos, feats))
        if i is None:
            cur = self.db.execute("INSERT INTO morphs (pos, feats) VALUES (?, ?)", (pos, feats))
            i = self.morph_ids[(pos, feats)] = cur.lastrowid
        return i

    def lookup_table(self) -> dict:
        """form key -> (lemma, pos, frequency), from the treebank frequency table"""
        return {k: (l, p, f) for k, l, p, f in self.db.execute("SELECT form_key, lemma, pos, freq FROM lookup")}

    def names(self) -> dict[str, str]:
        """{author's id: Greek name} for the authors whose Greek names are known."""
        return dict(self.db.execute("SELECT id, grc FROM names"))

    def store_lookup(self, table_path: str):
        """Copy the frequency table into library.db, where the app uses it, unless it's there already."""
        if self.db.execute("SELECT COUNT(*) FROM lookup").fetchone()[0]:
            return
        lk = Lookup(table_path)
        self.db.executemany("INSERT OR REPLACE INTO lookup VALUES (?, ?, ?, ?)",
                            [(k, SOMEONE if r[0] == nfc("τὶς") else r[0], r[1], r[3]) for k, r in lk.keyed.items()])
        self.db.commit()

    def save_work(self, *its, **more) -> int:
        """Save a text with its words: saving(), at once."""
        return finish(self.saving(*its, **more))

    def saving(self, urn, meta, edition, source, passages, tokens, engine, sections=None, in_parts=False) -> Generator:
        """Save a text with its words, in place of an earlier copy, and return how many words it has. Your
        place in it and your categories stay. Speaker names and headings are kept, but their words aren't
        counted. in_parts: in small steps (turns.py), which say how much of it is done, with
        `tokens` found as they're wanted. The text is on the list when all of it is there. Otherwise it's all done at once."""
        db = self.db
        forms: Counter = Counter()
        n_tokens = 0
        rows = []
        words, told, tokens = word_re(lang_of_urn(urn)), 0, iter(tokens)
        for seq, (cite, kind, text) in enumerate(passages):
            while (toks := next(tokens, ())) is None:       # (they're still being read)
                yield
            if in_parts and n_tokens - told >= WORDS:
                told = n_tokens
                db.commit()                                 # (headwords and parses that no text has yet do no harm)
                yield "read", seq / len(passages)
            packed = []
            for start, end, form, lemma, pos, feats in toks:
                if kind in ("sp", "h") or not words.fullmatch(form):
                    continue
                lid = self.lemma_id(lemma, pos)
                packed.append([start, end, lid, self.morph_id(pos, feats)])
                forms[(lid, match_key(form), pos)] += 1
                n_tokens += 1
            rows.append((urn, seq, cite, kind, text, json.dumps(packed, separators=(",", ":"))))
        follow(db, urn, [(seq, *p, []) for seq, p in enumerate(passages)])
        for table in ("works", "passages", "sections", "work_forms")[not in_parts:]:
            db.execute(f"DELETE FROM {table} WHERE urn=?", (urn,))
        db.executemany("INSERT INTO sections VALUES (?, ?, ?, ?)",
                       [(urn, seq, at, n) for seq, marks in (sections or {}).items() for at, n in marks])
        each = [(urn, lid, fk, pos, n) for (lid, fk, pos), n in forms.items()]
        for sql, its in (("INSERT INTO passages (urn, seq, cite, kind, text, toks) VALUES (?, ?, ?, ?, ?, ?)", rows),
                         ("INSERT INTO work_forms VALUES (?, ?, ?, ?, ?)", each)):
            for k in range(0, len(its), ROWS):
                db.executemany(sql, its[k:k + ROWS])
                if in_parts:
                    db.commit()
                    yield
        db.execute("INSERT OR REPLACE INTO works (urn, author, title, edition, source, n_tokens, engine, "
                   "imported, author_grc, title_grc, grade_info, parser) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (urn, meta["author"], meta["title"], edition, source, n_tokens, engine,
                    time.time(), meta.get("author_grc", ""), meta.get("title_grc", ""),
                    meta.get("grade_info"), PARSER))
        if LANGUAGES[lang_of_urn(urn)].capital_is_name:
            mend.capitals(db, urn)
        db.commit()
        return n_tokens
