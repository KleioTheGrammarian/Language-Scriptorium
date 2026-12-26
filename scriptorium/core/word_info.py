"""What's known of a word of a text, for whoever shows the text: its headword, its parse, and how well you know it. The desktop's
reader and the phone's both ask here."""
from __future__ import annotations

import time

from scriptorium.core import scheduler
from scriptorium.core.store import Store
from scriptorium.core.vocab import LEVEL_NAMES, Vocab, parse_unit
from scriptorium.lang.parses import case_of, word_class
from scriptorium.texts import names
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.parsed import Parsed, as_was


def token_info(vocab: Vocab, lex: Lexicon, parsed: Parsed, urn: str, passages, pidx: int, token) -> dict:
    """What's known of a word of the text, with your headword and parse fixes. `token` is as Library.passages() gives it: where
    the word starts and ends in its passage, and its headword's and its parse's number."""
    s0, e0, lid, mid = token
    seq, _, _, text, _ = passages[pidx]
    form = text[s0:e0]
    lemma, lk, pos, _ = parsed.as_read(form, lid, mid)
    info = {"form": form, "form_key": parsed.form_key(form), "seq": seq, "orig_lemma": lemma, "orig_key": lk,
            "orig_pos": pos, "pidx": pidx, "start": s0, "end": e0, "unit": None, "level": None, "lid": lid, "mid": mid}
    lemma, lk, pos, feats, fixed, parse_fixed = parsed.word(form, lid, mid, urn, seq, s0)
    info["parse_fixed"] = parse_fixed
    kind = vocab.kind(lemma, pos, bool(fixed))
    if kind == "name" and not fixed and lemma[:1].islower():
        lemma = lex.name_of(lemma) or lemma             # (as Vocab.resolve has it: Μῆδος, not μῆδος)
    # wclass: its part of speech (a name, whatever the parse says, when it's counted as one)
    info.update(lemma=lemma, key=lk, pos=pos, feats=feats, case=case_of(pos, feats), fixed=fixed, kind=kind,
                wclass="PROPN" if kind == "name" else word_class(pos, parsed.lang))
    if kind == "word" and lk:
        u = vocab.unit_for(lk, form)
        info["unit"], info["level"] = u, vocab.level(u)
        info["tag"] = f"L{info['level']}"
    else:
        info["tag"] = {"name": "name", "unrec": "unrec"}.get(kind, "unk")
    return info


def about_name(lex: Lexicon, passages, info: dict, urn: str) -> str:
    """Who or what a name in the text is (texts/names.py). If nothing says, what it means as an ordinary word: some words with a
    capital aren't names."""
    lemma = info["lemma"] or info["form"]
    after = passages[info["pidx"]][3][info["end"]:info["end"] + 40]
    said = names.who(lemma, lex, info["form"], urn, after)
    if said or not lemma[:1].isupper():
        return said or lex.gloss(lemma)
    word = lex.gloss(lemma)
    return f"as an ordinary word: {word}" if word else ""


def card_status(store: Store, vocab: Vocab, info: dict, ids: list[int], lvl: int) -> str:
    """How well you know a word (token_info() has it, with a unit), and where its card is and when it's due. ids: its cards."""
    k, f = parse_unit(info["unit"])
    what = f"{info['form']} (counted on its own)" if f else (info["lemma"] or info["form"])
    if not ids:
        return f"{what}: not in your cards yet."
    card = store.get(ids[0])
    if card is None:
        return LEVEL_NAMES[lvl]
    deck = card.deck.replace("::", " › ")
    if info["unit"] in vocab.asleep:
        return f"{what}: not one you're learning yet. Its card in {deck} is turned off."
    if card.sched.state == "new":
        when = "not studied yet"
    else:
        gap = card.sched.due - time.time()
        when = "due now" if gap <= 0 else f"next review in {scheduler.format_gap(gap)}"
    more = f" (+{len(ids) - 1} more)" if len(ids) > 1 else ""
    return f"{LEVEL_NAMES[lvl]} · {deck}{more} · {when}"


def choose_parse(store: Store, parsed: Parsed, urn: str, info: dict, parse: tuple[str, str] | None, here: bool = True) -> None:
    """Say what form a word is in, (part of speech, features): for this one word, or wherever its form was read the same way. With
    no parse, the choice there is is taken back, and it's as it was read."""
    keys, at = (info["form_key"], info["key"]), {"urn": urn, "seq": info["seq"], "start": info["start"]}
    was = tuple(parsed.before(info["form"], info["lid"], info["mid"], urn, info["seq"], info["start"])[2:4])
    if info["parse_fixed"] == "here":
        store.set_parse_fix(*keys, None, **at)
    elif info["parse_fixed"] and not (parse and here):          # (it stays for the other places, if this is only for one)
        store.set_parse_fix(*keys, None, as_was(*was))
    if parse is None:
        return
    if here and (parse != was or (*keys, *was) in parsed.fixes.parses):
        store.set_parse_fix(*keys, parse, **at)
    elif not here and parse != was:
        store.set_parse_fix(*keys, parse, as_was(*was))
