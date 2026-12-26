"""The phone's cards: today's reviews, the decks, and each card. It's cards.db, just as on a computer (core/store.py), so a
copy of the one can be opened on the other."""
from __future__ import annotations

import base64
import os
import re
import sqlite3
import time
from collections.abc import Generator
from datetime import datetime, timedelta

from scriptorium.core import answers, backups, scheduler, shipped_decks, typed
from scriptorium.core.first_weeks import FirstWeeks
from scriptorium.core.scheduler import DAY, day_start_after, format_gap
from scriptorium.core.store import ACTIVE, Card, Store, pretty_deck, short_deck, struggling
from scriptorium.core.vocab import Vocab, lemma_unit, parse_unit
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES, match_key
from scriptorium.place import IN_BROWSER
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.gaps import Gap, clue, gap_for
from scriptorium.texts.library import Library
from scriptorium.texts.sentences import Sentences

SECONDS = 10                                            # what a card takes, about
PAGE = 60                                               # rows of a list at a time
POPS, POP_DAYS = 80, 7                                  # how many cards the Android app is given for its pop-ups, and how far ahead
LONGEST = 300                                           # letters of a side: a notification has no room for more
PART, CARD = "\x1f", "\x1e"                             # what's between the parts of a card for it, and between the cards
FOUR = (2, 5, 7, 10)                                    # what its buttons give: Forgot, Hard, Good, Easy (phone/review.js)
DAYS, HOURS = 30, 3                                     # how far ahead cards due are counted, and how often on the first days
LINE = 160                                              # letters of a card's side in a list
MINE = re.compile(r"cards-(\d{8}-\d{6})\.db")           # copies you made yourself,
MINE_KEPT = 3                                           # and how many of them stay on the phone
CAME = "came.db"                                        # one from elsewhere, while it's looked at
SETTINGS = {"new_per_day": (0, 500), "retention": (70, 97), "popup_minutes": (1, 240), "type_answers": (0, 1),
            "type_accents": (0, 1), "new_by_language": (0, 1), "first_weeks": (0, 1)}
# (those that the phone shows, with the least and the most)
# what belongs to the one computer that a copy is from
ITS_OWN = {"sync_on": "0", "sync_folder": "", "sync_mine": "0", "sync_me": "", "sync_seen": "{}", "sync_library": "",
           "sync_texts": "{}"}
PICTURES = ((b"\x89PNG", "png"), (b"\xff\xd8", "jpeg"), (b"GIF8", "gif"), (b"RIFF", "webp"))


def one_line(text: str) -> str:
    """The beginning of a card's side, on one line."""
    text = " · ".join(x.strip() for x in text.split("\n") if x.strip())
    return text if len(text) <= LINE else text[:LINE - 1].rstrip() + "…"


def picture(data: bytes) -> str:
    """A picture as a page can show it, or nothing if it's of no kind that it could."""
    kind = next((kind for start, kind in PICTURES if data.startswith(start)), "")
    return f"data:image/{kind};base64,{base64.b64encode(data).decode()}" if kind else ""


def on_day(when: float) -> str:
    """"Thu 24 Dec 2026"."""
    day = datetime.fromtimestamp(when)
    return f"{day:%a} {day.day} {day:%b %Y}"


class Cards:
    """Everything the phone does with cards. The file is opened when it's first asked for."""

    def __init__(self, folder: str, lex: Lexicon, library: Library | None = None, its: Sentences | None = None):
        self.folder, self.path, self.lex = folder, os.path.join(folder, "cards.db"), lex
        self.library = library or Library(os.path.join(folder, "library.db"))
        self.sentences = its or Sentences(folder, self.library.path)
        self._gap: tuple = (None, None, "")             # the last card shown as a sentence, (its id, how often it had been answered)
        self.copies_folder = os.path.join(folder, "backups")
        self._store: Store | None = None
        self.answers = answers.new_answers()
        self._found: tuple = (None, [])                 # what was looked for last, and the cards

    @property
    def store(self) -> Store:
        """cards.db, opened."""
        if self._store is None:
            backups.put_in_place(self.path)
            self._store = store = Store(self.path)
            if IN_BROWSER:                              # (one file less to make and delete at every answer)
                store.db.execute("PRAGMA journal_mode = TRUNCATE")
            self.vocab = Vocab(store, self.library, self.lex)
        return self._store

    def dictionaries_changed(self):
        """What the cards' words were worked out with isn't what it was."""
        if self._store is not None:
            self.vocab = Vocab(self._store, self.library, self.lex)

    def close(self):
        """Let go of the file."""
        if self._store is not None:
            self._store.db.close()
            self._store = None
        self.answers.clear()
        self._found = (None, [])
        self._gap = (None, None, "")

    # ------------------------------------------------------------ today
    def today(self) -> dict:
        """What there is to do now."""
        store, now = self.store, time.time()
        due, plan, nxt = store.due_count(now), store.catching_up(), store.next_due()
        return {"due": due, "minutes": max(1, round(due * SECONDS / 60)), "langs": [] if plan else self._by_language(now),
                "next": format_gap(nxt - now) if nxt and nxt > now else "", "total": store.counts(now)[0],
                "seen": store.has_seen(), "held": store.held_back(now), "more": store.more_today(now), "catching": bool(plan),
                "offer": store.waiting(now) if store.offers_catching_up(now) else 0, "answered": store.days(now, 1)[0].answers,
                "retry": store.setting_int("popup_minutes")}

    def ahead(self, at: str = "18:00") -> Generator:
        """How many cards there'll be to do if none are done till then, for the Android app, which reminds you and has a
        widget: [[unix time, how many]], now, every few hours at first, and on each of the coming days at the time `at`. In
        small steps."""
        store, now, (hour, minute) = self.store, time.time(), (int(x) for x in at.split(":"))
        today = datetime.fromtimestamp(now)
        times = {now + i * HOURS * 3600 for i in range(1, 48 // HOURS)}
        for i in range(DAYS + 1):
            day = today.date() + timedelta(days=i)
            times.add(datetime(day.year, day.month, day.day, hour, minute).timestamp())
        out = [[int(now), store.due_count(now)]]
        for when in sorted(t for t in times if t > now):
            yield
            out.append([int(when), store.due_count(when)])
        return out

    # ------------------------------------------------------------ pop-ups, in the Android app
    def pop_ups(self) -> str:
        """The cards for the Android app to bring up by itself: those due now, in the order they'd come, those that will be in the
        coming days, and tomorrow's new ones. Each is its id, when it's due, its two sides, what it asks, and when it'd come back
        after each of the four ratings, with the signs PART between them, and the cards with CARD. Those with pictures stay in the
        app."""
        store, now = self.store, time.time()
        tomorrow = day_start_after(now, 1)
        its = [(now, card) for card in store.due_cards(now, POPS)]
        if not store.catching_up():
            its += [(row["due"], store.get(row["id"])) for row in store.q(
                f"SELECT id, due FROM cards WHERE state != 'new' AND due > ? AND due <= ? AND {ACTIVE} ORDER BY due LIMIT ?",
                (now, now + POP_DAYS * DAY, POPS)).fetchall()]
            there = {card.id for _, card in its}
            its += [(tomorrow, card) for card in store.due_cards(tomorrow, POPS)
                    if card.sched.state == "new" and card.id not in there]
        out = []
        for due, card in sorted(its, key=lambda x: x[0]):
            if store.card_images(card.id) or store.card_pictures(card.id) or not (card.front.strip() and card.back.strip()):
                continue
            when = store.previews(card, max(now, due))
            gap, means = self._sentence(card, keep=False)
            sides = (f"{gap.text}\n\n{means}", f"{gap.word}\n{card.front.strip()}\n{card.back.strip()}") if gap else (
                card.front.strip(), card.back.strip())
            front, back = (x if len(x) <= LONGEST else x[:LONGEST - 1].rstrip() + "…" for x in sides)
            fields = [card.uid, str(int(due)), front, back, self._asks(card), *(when[n] for n in FOUR)]
            out.append(PART.join(f.replace(PART, " ").replace(CARD, " ") for f in fields))
        return CARD.join(out[:POPS])

    def popped(self, answers: list[list]) -> dict:
        """The answers given in the Android app's pop-ups, [[the card's id, the rating, when], …], the oldest first: they
        count from when they were given. What there's to do now."""
        store, now = self.store, time.time()
        for uid, rating, at in answers:
            if 1 <= rating <= 10 and (done := store.save_late(uid, rating, min(at, now))) is not None:
                self.answers.append(done)
        if store.caught_up(now):
            store.stop_catching_up(now, done=True)
        return self.today()

    def _by_language(self, now: float) -> list[dict]:
        """How many of the cards due are in which language, when there's more than one."""
        store = self.store
        its = dict(store.q("SELECT lang, COUNT(*) FROM cards WHERE state != 'new' AND due <= ? AND off = 0 AND deck NOT IN "
                           "(SELECT name FROM paused_decks) GROUP BY lang", (now,)).fetchall())
        for card in store.due_cards(now, store.due_count(now)) if store.due_count(now) <= 300 else []:
            if card.sched.state == "new":
                lang = store.q("SELECT lang FROM cards WHERE id=?", (card.id,)).fetchone()[0]
                its[lang] = its.get(lang, 0) + 1
        its = {k: n for k, n in its.items() if k in LANGUAGES}
        return [{"name": LANG_NAMES[k], "due": its[k]} for k in LANGUAGES if k in its] if len(its) > 1 else []

    # ------------------------------------------------------------ reviewing
    @staticmethod
    def _asks(card: Card) -> str:
        """What a card asks for, if it isn't just what's on the other side."""
        return ("What’s the form?" if "\n" in card.front.strip() else "What form is this?") if card.kind == "form" else ""

    def _sentence(self, card: Card, keep: bool = True) -> tuple[Gap | None, str]:
        """For a card that's asked for in a sentence: one with its word missing, and what the word means; or nothing while there's
        none, and then it's shown as it's written. It's the same one for as long as the card is up. keep: this one is."""
        if not card.gap or not self.library.available:
            return None, ""
        now = (card.id, card.sched.reps)
        if self._gap[0] == now:
            return self._gap[1:]
        self.sentences.bring_up_to_date(self.library.stamp)
        unit = self.vocab.unit_of(card.id)
        try:
            gap = gap_for(self.sentences.path, self.vocab, self.library, unit) if unit else None
        except sqlite3.Error:                           # (a damaged list, which is made again)
            gap = None
        its = (gap, clue(card, unit, self.lex)) if gap else (None, "")
        if keep and gap:
            self._gap = (now, *its)
        return its

    def _in_sentence(self, card: Card) -> dict | None:
        """The same, for the pages."""
        gap, means = self._sentence(card)
        return gap and {"asked": gap.text, "whole": gap.quote.text, "spans": gap.spans, "word": gap.word, "place": gap.place,
                        "means": means}

    def _shown(self, card: Card, now: float, again: bool = False) -> dict:
        """A card as the review screen has it, with when it'd come back after each rating."""
        store = self.store
        images = {side: its for side, data in store.card_images(card.id).items() if (its := picture(data))}
        return {"id": card.id, "deck": pretty_deck(card.deck), "front": card.front, "back": card.back, "hint": card.hint,
                "sentence": self._in_sentence(card),
                "asks": self._asks(card), "images": images, "cutouts": sorted(store.card_pictures(card.id)), "practice": card.practice,
                "again": again, "reps": card.sched.reps, "struggling": struggling(card),
                "when": {} if card.practice else store.previews(card, now),
                "typing": store.setting("type_answers") == "1" and bool(card.back.strip()),
                "due": format_gap(card.sched.due - now) if card.practice else ""}

    def next(self, deck: str = "", seen: bool = False, keep: int = 0) -> dict:
        """The card to show now: one that's due, or with `seen`, any that you've studied, as practice. `keep`: the one that was
        showing, if it can still come up."""
        store, now = self.store, time.time()
        card = store.get(keep) if keep else None
        if card is not None:
            waits = not seen and card.sched.state != "new" and card.sched.due > now
            card = None if waits or card.off or card.deck in store.paused() else card
        if card is None:
            card = next(iter(store.seen_cards(now, 1, deck or None) if seen else store.due_cards(now, 1, deck or None)), None)
        elif seen:
            card.practice = card.sched.due > now
        return self._going_on(card, deck, now)

    def _going_on(self, card: Card | None, deck: str, now: float, again: bool = False) -> dict:
        store, nxt = self.store, self.store.next_due()
        return {"card": self._shown(card, now, again) if card else None, "left": store.due_count(now, deck or None),
                "undo": answers.last_answer(store, self.answers) is not None, "held": store.held_back(now, deck or None),
                "next": format_gap(nxt - now) if nxt and nxt > now else ""}

    def answer(self, card: int, rating: int, reps: int, practice: bool = False, deck: str = "", seen: bool = False) -> dict:
        """Save an answer, and the card to go on with. `reps`: how often the card had been answered when it was shown. If that has
        changed, this answer is saved already."""
        store, now, its = self.store, time.time(), self.store.get(card)
        if its is not None and its.sched.reps == reps and 1 <= rating <= 10:
            its.practice = practice
            answers.record(store, self.answers, its, rating, now)
            if store.caught_up(now):
                store.stop_catching_up(now, done=True)
        return self.next(deck, seen)

    def undo(self, deck: str = "") -> dict:
        """Take back the last answer: its card, to be rated again."""
        card, now = answers.take_back(self.store, self.answers), time.time()
        return self._going_on(card, deck, now, again=True)

    def check(self, card: int, text: str) -> dict:
        """What's been typed for a card, against what it says."""
        self.vocab.refresh()
        its = self.store.get(card)
        its = typed.check(its, text, self.vocab, self.store.setting("type_accents") == "1", self._sentence(its)[0])
        return {"rating": its.rating, "said": its.said}

    # ------------------------------------------------------------ decks
    def decks(self) -> list[dict]:
        """Every deck, those within another after it, each with what's in it and below it."""
        store, now = self.store, time.time()
        counts, paused, out = store.deck_counts(now), store.paused(), {}
        for name in store.decks():
            parts = name.split("::")
            for n in range(1, len(parts) + 1):
                its = out.setdefault("::".join(parts[:n]), {"due": 0, "new": 0, "total": 0, "off": True})
                due, new, total, _ = counts[name]
                its["due"] += due or 0
                its["new"] += new or 0
                its["total"] += total
                its["off"] &= name in paused
        return [{"deck": name, "name": short_deck(name), "whole": pretty_deck(name), "depth": name.count("::"), **its}
                for name, its in out.items()]

    def starters(self) -> list[dict]:
        """The decks that Scriptorium comes with, for somebody who has none."""
        return [{"deck": name} for name in shipped_decks.available()]

    def begin(self, deck: str) -> list[dict]:
        """Start with one of those. The others are there too then, turned off."""
        shipped_decks.add_new(self.store)
        self.store.set_paused(deck, False)
        return self.decks()

    def due(self, deck: str) -> int:
        """How many cards of a deck there are to do now, new ones among them."""
        return self.store.due_count(time.time(), deck)

    def pause(self, deck: str, on: bool) -> list[dict]:
        """Turn a deck off, so that its cards don't come up, or on again."""
        self.store.set_paused(deck, on)
        return self.decks()

    def rename(self, deck: str, name: str) -> list[dict]:
        """Give a deck another name."""
        self.store.rename_deck(deck, name)
        return self.decks()

    def delete_deck(self, deck: str) -> list[dict]:
        """Delete a deck with its cards."""
        self.store.delete_deck(deck)
        return self.decks()

    # ------------------------------------------------------------ cards
    def _when(self, card: Card, now: float, paused: set[str]) -> str:
        """When a card comes up, in a word or two."""
        if card.off or card.deck in paused:
            return "off"
        if card.sched.state == "new":
            return "new"
        return "due" if card.sched.due <= now else f"in {format_gap(card.sched.due - now)}"

    def find(self, text: str = "", deck: str = "", which: str = "all", start: int = 0) -> dict:
        """The cards with this in them: so many from `start` on, and how many there are."""
        store, now, asked = self.store, time.time(), (self.store.version, text, deck, which)
        if self._found[0] != asked:
            self._found = asked, store.search(text, deck or None, which)
        its, paused = self._found[1], store.paused()
        return {"total": len(its), "cards": [
            {"id": c.id, "front": one_line(c.front) or "(a picture)", "back": one_line(c.back) or "(a picture)",
             "when": self._when(c, now, paused)} for c in its[start:start + PAGE]]}

    def card(self, card: int) -> dict | None:
        """All there is to say of a card, for the page where it's changed."""
        store, now, its = self.store, time.time(), self.store.get(card)
        if its is None:
            return None
        chance = store.recall_chance(its, now) if its.sched.state == "review" else None
        return {**self._shown(its, now), "deck": its.deck, "off": its.off, "when": self._when(its, now, store.paused()),
                "state": its.sched.state, "gap": its.gap, "can_gap": its.gap or self.library.available and bool(self.vocab.unit_of(card)),
                "looking": self.sentences.busy, "chance": None if chance is None else round(100 * chance),
                "lapses": its.sched.lapses, "history": [
                    {"when": on_day(r["ts"]), "rating": r["rating"], "band": scheduler.band_name(r["rating"]),
                     "marked": bool(r["marked"]), "gap": format_gap(r["interval"] * DAY) if r["interval"] else ""}
                    for r in store.history(card)[:40]]}

    def save(self, front: str, back: str, deck: str, card: int = 0, hint: str = "", unit: str = "", sure: bool = False) -> dict:
        """Save a card, new or changed. A new one like one you have is only told of, unless you're `sure`. `unit`: the word
        it's for, if it was made from a dictionary."""
        store = self.store
        pictures = store.card_images(card).keys() | store.card_pictures(card).keys() if card else ()
        for side, text in (("front", front), ("back", back)):
            if not text.strip() and side not in pictures:
                return {"trouble": "Each side needs some text."}
        if card:
            store.update_text(card, front, back, deck)
            store.set_hint(card, hint)
            return {"id": card}
        if not sure and (had := self.vocab.already(front, back)) is not None and not (unit and self.vocab.sleeping(unit)):
            return {"already": {"id": had.id, "front": one_line(had.front), "back": one_line(had.back),
                                "deck": pretty_deck(had.deck)}}
        made = self.vocab.learn(unit, deck, front, back) if unit else store.add(front, back, deck)
        if hint.strip():
            store.set_hint(made, hint)
        store.set_setting("reading_deck", deck)
        return {"id": made}

    def offer(self, word: str) -> dict:
        """A card for a word of the dictionaries: what it'd say, or the one you have."""
        store, vocab = self.store, self.vocab
        vocab.refresh()
        unit = lemma_unit(match_key(word))
        if vocab.level(unit):
            return {"have": next(i for i in vocab.cards[unit])}
        pos = next((pos for lemma, pos, _ in self.lex.candidates(word) if match_key(lemma) == parse_unit(unit)[0]), "")
        front, back = vocab.offer_text(unit, word, pos or "NOUN")
        return {"front": front, "back": back, "unit": unit, "deck": store.setting("reading_deck") or "My words"}

    def in_a_sentence(self, card: int, on: bool) -> dict | None:
        """Ask for a card in a sentence with its word missing, or as it's written again."""
        self.store.set_gap([card], on)
        self._gap = (None, None, "")
        return self.card(card)

    def forget(self, card: int) -> dict | None:
        """Mark a card as forgotten: it comes back soon, to be learned again."""
        self.store.forget([card])
        return self.card(card)

    def turn(self, card: int, off: bool) -> dict | None:
        """Turn a card off, or on again."""
        self.store.set_off([card], off)
        return self.card(card)

    def reset(self, card: int) -> dict | None:
        """Make a card new again."""
        self.store.reset([card])
        return self.card(card)

    def delete(self, card: int) -> None:
        """Delete a card."""
        self.store.delete([card])

    # ------------------------------------------------------------ settings, and catching up
    def settings(self) -> dict:
        """Those that are about cards, as numbers."""
        store = self.store
        weeks = "first_weeks"                           # (without a choice it goes by how much somebody knows)
        return {k: store.setting_int(k) for k in SETTINGS if k != weeks} | {weeks: int(FirstWeeks(store).shown(self.vocab)), "limits": [
            {"lang": lang, "name": LANG_NAMES[lang], "new": n} for lang, n in store.new_limits().items()]}

    def set(self, name: str, value: int, lang: str = "") -> dict:
        """Change one of them. `lang`: how many new cards a day in this language."""
        least, most = SETTINGS[name]
        value = min(most, max(least, int(value)))
        if lang:
            self.store.set_new_limits(self.store.new_limits() | {lang: value})
        else:
            self.store.set_setting(name, value)
            if name == "retention":
                self.store.regap_all()
        return self.settings()

    def ways(self, new_too: bool = False) -> Generator:
        """The paces there are for catching up, in small steps: how many cards a day, and about how many days that takes."""
        store, now = self.store, time.time()
        plan = store.catching_up()
        its = yield from store.catching_up_steps(now, new_too, plan.per_day if plan else 0)
        return {"ways": [{"pace": pace, "days": days} for pace, days in its], "now": plan.per_day if plan else 0,
                "waiting": store.waiting(now), "new_too": plan.new_too if plan else False}

    def catch_up(self, pace: int = 0, new_too: bool = False, more: bool = False) -> dict:
        """Bring up so many a day from now on; or, with nothing said, all of them again. `more`: some more today."""
        store, now = self.store, time.time()
        if more:
            store.add_more_today(now)
        elif pace:
            store.start_catching_up(pace, new_too, now)
        else:
            store.stop_catching_up(now)
        return self.today()

    def statistics(self) -> dict:
        """What the page of statistics shows."""
        store, now = self.store, time.time()
        its = store.stats(now)
        days = store.days(now, 30)
        return {k: its[k] for k in ("new", "learning", "review", "reviewed_today", "streak", "recall_n", "forecast")} | {
            "recall": None if its["recall"] is None else round(100 * its["recall"]), "aim": round(100 * its["retention"]),
            "days": [{"day": f"{d.day:%a} {d.day.day} {d.day:%b}", "answers": d.answers} for d in days]}

    # ------------------------------------------------------------ copies
    def copies(self) -> list[dict]:
        """The copies that are on the phone, the newest first."""
        return [{"name": os.path.basename(c.path), "when": f"{on_day(c.when)}, {datetime.fromtimestamp(c.when):%H:%M}",
                 "why": c.why, "cards": c.cards, "answers": c.answers} for c in backups.all_copies(self.copies_folder)]

    def copy(self) -> dict:
        """Make a copy to be kept elsewhere: where it is."""
        path = self.store.backup(self.copies_folder)
        mine = sorted(n for n in os.listdir(self.copies_folder) if MINE.fullmatch(n))
        for old in mine[:-MINE_KEPT]:
            os.remove(os.path.join(self.copies_folder, old))
        return {"name": os.path.basename(path), "path": os.path.relpath(path, self.folder).replace(os.sep, "/")}

    def look_into(self, name: str) -> dict:
        """What's in a copy, and what there is now."""
        self.store                                      # (so that there's something to compare it with)
        try:
            cards, given = backups.look_into(self._copy(name))
        except sqlite3.Error:
            return {"trouble": "That isn’t a copy of Scriptorium’s cards, or it’s damaged."}
        return {"cards": cards, "answers": given, "now": dict(zip(("cards", "answers"), backups.look_into(self.path)))}

    def _copy(self, name: str) -> str:
        return os.path.join(self.folder, CAME) if name == CAME else os.path.join(self.copies_folder, os.path.basename(name))

    def go_back(self, name: str) -> dict:
        """Have a copy take the place of the cards here. What there is now is copied first."""
        copy, store = self._copy(name), self.store
        mine = {key: store.setting(key) for key in ("sync_on", "sync_folder", "sync_me", "phone_name")}     # which device this is
        serial = int(store.setting("sync_serial") or 0)
        backups.go_back(copy, self.path)                # (it's put beside the other, before anything else is written)
        if self.store.counts(time.time())[0]:
            self.store.backup(self.copies_folder, "cards-before-going-back")
        self.close()
        store = self.store                              # (it takes its place as it's opened)
        for key, value in (ITS_OWN | {k: v for k, v in mine.items() if v}).items():     # (not the computer that it's from)
            store.set_setting(key, value)
        if name == CAME:
            # (a copy of the phone's own is older than what the others know of this phone, so it's asked what counts. This one is a
            # computer's, so it's just the state from which this phone goes on.)
            store.set_setting("sync_serial", str(max(serial, int(store.setting("sync_serial") or 0))))
            os.remove(copy)
        return self.today()

    def daily_copy(self):
        """Copy the cards beside everything else, if they've changed since the last time."""
        if self.store.setting("auto_backup") == "1" and self.store.counts(time.time())[0]:
            backups.make_in_background(self.path, self.copies_folder, lambda ok, made, wrong: None)
