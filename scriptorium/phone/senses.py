"""A dictionary's entry in its meanings, one under another, for a narrow screen. In LSJ and in Lewis & Short an entry is one
paragraph, with the meanings numbered in it: A. I. 1. a. in the one, I. A. 1. a. in the other."""
from __future__ import annotations

import re
from collections.abc import Iterator

from scriptorium.lang.greek import beta_to_unicode

LETTER, ROMAN, NUMBER, SMALL, GREEK = "letter", "roman", "number", "small", "greek"
ORDERS = {"ls": (ROMAN, LETTER, NUMBER, SMALL, GREEK)}              # which is within which
ORDER = (LETTER, ROMAN, NUMBER, SMALL, GREEK)                       # (LSJ's, and any other's)
KINDS = ((GREEK, re.compile(r"\(\w\)")), (ROMAN, re.compile("[IVX]+")), (LETTER, re.compile("[A-Z]")),
         (NUMBER, re.compile(r"\d+")), (SMALL, re.compile("[a-z]")))
_NOTHING = re.compile(r"[\s.,;:—*-]*")


def level(d: str, label: str) -> int | None:
    """How deep a number is in a dictionary: 0 for LSJ's A., 1 for its II. None if it isn't one."""
    kind = next((k for k, its in KINDS if its.fullmatch(label)), None)
    return ORDERS.get(d, ORDER).index(kind) if kind else None


def _shown(label: str) -> str:
    """A number as it's printed: "II.", and for Lewis & Short's (a) and (b) their Greek letters."""
    return f"({beta_to_unicode(label[1])})" if label.startswith("(") else f"{label}."


def tidy(runs: list[list[str]]) -> Iterator[tuple[str, str]]:
    """An entry's text without the spaces that its source has before commas and inside brackets: " Il. 1.1 ", " , cf." """
    held = None
    for text, style in ((re.sub(r"\s+", " ", t), s) for t, s in runs):
        if held is not None:
            before, its = held
            if re.match(r" ?[,.;:)\]·](?!\.)", text):
                before, text = before.rstrip(), text.lstrip()
            elif before.rstrip().endswith(("(", "[")):
                before, text = before.rstrip(), text.lstrip()
            elif before.endswith(" "):
                text = text.lstrip()
            yield before, its
        held = text, style
    if held is not None:
        yield held


def senses(d: str, runs: list[list[str]]) -> list[dict]:
    """[{"label": "II. 1", "level": 1, "runs": [[text, style], …]}, …]. The first has what's before the first number, and no
    label. An entry with one meaning is one of them, without its lonely number."""
    out = [{"label": "", "level": 0, "runs": []}]
    before = ""
    for text, style in tidy(runs):
        labels = [x for x in text.replace("(", " (").split() for x in [x.strip().strip(".")] if x] if style == "n" else []
        levels = [level(d, x) for x in labels]
        if style != "n" or not labels or None in levels or before.rstrip().endswith("("):
            if text:
                out[-1]["runs"].append([text, "" if style == "n" else style])
        else:
            last = out[-1]
            if last["label"] and all(_NOTHING.fullmatch(t) for t, _ in last["runs"]):       # ("A. I. 1." belong together)
                last["label"] += " " + " ".join(map(_shown, labels))
                last["runs"] = []
            else:
                out.append({"label": " ".join(map(_shown, labels)), "level": levels[0], "runs": []})
        before = text
    if len(out) == 2:                                               # (one meaning)
        first, only = (s["runs"] for s in out)
        between = [[" ", ""]] if first and only and not first[-1][0].endswith(" ") and not only[0][0].startswith(" ") else []
        return [{"label": "", "level": 0, "runs": first + between + only}]
    return [s for s in out if s["runs"] or s["label"]]
