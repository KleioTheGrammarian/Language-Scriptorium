"""What's done with Greek and Latin together, on the Practice page's Greek and Latin tab and on a phone: cards that ask one of them
for the other, and what's known of two words of the Bible that stand for each other."""
from __future__ import annotations

import re

from scriptorium.core.store import Store
from scriptorium.core.vocab import ToLearn, lemma_unit
from scriptorium.forms.words import Forms
from scriptorium.lang.languages import match_key
from scriptorium.texts.across import SIDES, Across, Verse, Word, evidence, meaning
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.pair_drill import WORD

DECK = "Greek and Latin"
POS = {"n": "NOUN", "v": "VERB", "a": "ADJ", "p": "PRON"}       # as the texts' parses call them


def make_card(store: Store, across: Across, word: str) -> bool:
    """Make a card with a word on the front and its translation on the back, in the deck for that. False if there is one."""
    found = across.word(word)
    said = across.said_of(found, 4) if found else []
    if not said:
        return False
    back = f"{SIDES[found.lang].name}: {', '.join(said)}" + (f"\n{found.gloss}" if found.gloss else "")
    if store.db.execute("SELECT 1 FROM cards WHERE deck=? AND front=?", (DECK, found.head)).fetchone():
        return False
    store.add(found.head, back, DECK)
    return True


def to_learn(forms: Forms, lang: str, words: list[str]) -> ToLearn:
    """Headwords that cards can be made for (the vocab's offer_text and learn)."""
    units, sample = [], {}
    for word in words:
        unit = lemma_unit(match_key(word))
        letters = forms.letters(lang, word) if forms.available(lang) else set()
        if unit not in sample:
            units.append((unit, 1))
            sample[unit] = (word, POS.get(next(iter(sorted(letters)), ""), "") if len(letters) == 1 else "", word, "")
    return ToLearn(lang, units, sample, 0, len(units))


def headwords(lexicon: Lexicon, form: str) -> set[str]:
    """The keys of the headwords a form can come from, for pair_drill.compare()."""
    morph = lexicon.of(form).morph
    return {match_key(lemma) for lemma, _ in morph.headwords(form)} if morph.available else set()


# ---------------------------------------------------------------- two words of a verse

def begins(text: str, at: int) -> int:
    """Where the word begins that a place is in: -que is matched by itself."""
    return next((m.start() for m in WORD.finditer(text) if m.start() <= at < m.end()), at)


def partner(verse: Verse, side: int, start: int) -> int | None:
    """Where the word starts that goes with this one, or None. side: 0 for a Greek word, 1 for a Latin one."""
    text = (verse.greek, verse.latin)[side]
    return next((pair[1 - side] for pair in verse.pairs if begins(text, pair[side]) == start), None)


def _words(across: Across, lexicon: Lexicon, form: str) -> list[Word]:
    """The words of the dictionaries that a form can be, the likeliest first."""
    form = form.strip("῾᾿ʼ’'᾽")
    its, morph = [across.word(form)], lexicon.of(form).morph
    if morph.available:
        its += [across.word(lemma) for lemma, _ in morph.headwords(form)]
    return [w for w in its if w is not None]


def matched(across: Across, lexicon: Lexicon, verse: Verse, side: int, start: int) -> tuple[str, Word | None]:
    """What there is to say of a word of a verse and the one that goes with it, and the word to look up, if there's one."""
    texts, other = (verse.greek, verse.latin), partner(verse, side, start)
    form = WORD.match(texts[side], start).group()
    if other is None:
        found = _words(across, lexicon, form)
        return f"{form}: nothing in the other verse was matched to it.", found[0] if found else None
    its = WORD.match(texts[1 - side], other)
    theirs = its.group() if its else ""
    keys = {w.key for w in _words(across, lexicon, theirs)}
    for mine in _words(across, lexicon, form):
        link = next((x for x in across.links(mine, unsure=True) if x.word.key in keys), None)
        if link:
            why = evidence(mine, link) or "matched in these verses"
            a, b = named(mine.head, mine.gloss), named(link.spelled, meaning(link) or link.word.gloss)
            return f"{a} and {b}: {why}.", mine
    return f"{form} and {theirs} were matched, as they keep turning up in the same verses.", None


def named(word: str, gloss: str) -> str:
    """A word with the first of its meanings: "λόγος (word)"."""
    first = re.split(r"[;,]", gloss)[0].strip()
    return f"{word} ({first})" if first else word
