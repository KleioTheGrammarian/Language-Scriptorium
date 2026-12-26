"""Answering a card, and taking the last answers back: the same in the computer's pop-ups and on the phone."""
from __future__ import annotations

from collections import deque

from scriptorium.core.store import Answered, Card, Store

MOST_UNDO = 50                  # how many answers can be taken back, one after another


def new_answers() -> deque[Answered]:
    """An empty list of the answers given since the app started, the latest last; the oldest drop out."""
    return deque(maxlen=MOST_UNDO)


def record(store: Store, answers: deque[Answered], card: Card, rating: int, now: float) -> None:
    """Save the answer to a card and when it comes up next. Practice only goes into the practice log: the card stays due when
    it was."""
    if card.practice:
        answers.append(store.save_practice(card, rating, now))
    else:
        answers.append(store.save_review(card, store.after_answer(card, rating, now), rating))


def last_answer(store: Store, answers: deque[Answered]) -> Answered | None:
    """The last answer you gave, if it can still be undone: None if there's none since the app started, or its card has
    changed since."""
    return answers[-1] if answers and store.can_undo(answers[-1]) else None


def take_back(store: Store, answers: deque[Answered]) -> Card | None:
    """Undo the last answer, and give back its card, to be rated again. Again, and it's the answer before that. None if
    there's nothing to undo."""
    last = last_answer(store, answers)
    if last is None or not store.undo_answer(last):
        return None
    answers.pop()
    card = store.get(last.card_id)
    card.practice = last.practice
    return card
