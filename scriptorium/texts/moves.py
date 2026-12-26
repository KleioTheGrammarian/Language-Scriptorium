"""Where things are in a text that was read again, when the new copy has passages the old one lacked: your place in it, and
the headwords you chose for single words.

Importing a text works it out (importing/writer.py), and so does taking in one that comes ready-made (taking_in.py), as that's
when both copies are there. Passages here are as Library.passages() gives them."""
from __future__ import annotations

import json
import sqlite3
from difflib import SequenceMatcher

from scriptorium.texts.passages import paginate

Run = tuple[int, int, int, int]     # passages that stayed together: (the first, how many, where the first is now,
#                                     how many letters now come before them, for one that's inside a longer one)
LOOKED_THROUGH = 1_000_000          # passages to compare one by one, in a part that changed: a whole new edition isn't


def moves(before: list, after: list) -> list[Run]:
    """Where a text's passages went. One whose words changed is where the one with its number is."""
    old, new = [p[3] for p in before], [p[3] for p in after]
    runs: list[Run] = []
    i = j = 0
    for block in SequenceMatcher(None, old, new).get_matching_blocks():
        if (block.a - i) * (block.b - j) <= LOOKED_THROUGH:
            for k in range(i, block.a):
                inside = next((n for n in range(j, block.b) if old[k] in new[n]), None)
                same = inside if inside is not None else next(
                    (n for n in range(j, block.b) if before[k][1] and before[k][1:3] == after[n][1:3]), None)
                if same is not None:
                    runs.append((k, 1, same, new[same].find(old[k]) if inside is not None else 0))
        if block.size:
            runs.append((block.a, block.size, block.b, 0))
        i, j = block.a + block.size, block.b + block.size
    return runs


def now_at(runs: list[Run], passage: int, letter: int = 0) -> tuple[int, int] | None:
    """(passage, letter) in the new copy for a place in the old one; None if its passage is gone."""
    return next(((now + passage - first, letter + shift) for first, size, now, shift in runs
                 if first <= passage < first + size), None)


def page_now(before: list, after: list, runs: list[Run], page: int) -> int:
    """The page of the new copy with what was at the top of this page of the old one."""
    pages = paginate(before)
    first = pages[min(page, len(pages) - 1)][0]
    found = next((at for k in range(first, len(before)) if before[k][2] in ("p", "l") and (at := now_at(runs, k))), None)
    if found is None:
        return 0
    return next((n for n, (a, b) in enumerate(paginate(after)) if a <= found[0] < b), 0)


def follow(db: sqlite3.Connection, urn: str, after: list) -> None:
    """Before a text's passages are replaced by these in the library: keep your place in it, and note where they went, for what
    the app keeps about them (core/carry.py)."""
    before = [(*row, []) for row in db.execute(
        "SELECT seq, COALESCE(cite, ''), kind, text FROM passages WHERE urn=? ORDER BY seq", (urn,))]
    if not before:
        return
    runs = moves(before, after)
    place = db.execute("SELECT page FROM positions WHERE urn=?", (urn,)).fetchone()
    if place:
        db.execute("UPDATE positions SET page=? WHERE urn=?", (page_now(before, after, runs, place[0]), urn))
    if runs == [(0, len(before), 0, 0)]:                # nothing moved, whatever came after it
        return
    key = f"moved:{urn}"
    noted = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()     # the app hasn't seen it yet
    steps = [*(json.loads(noted[0]) if noted else []), runs]
    db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, json.dumps(steps)))
