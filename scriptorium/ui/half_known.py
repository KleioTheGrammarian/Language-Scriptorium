"""Cards for the words your other language gives you a start on (texts/greek_and_latin.py: half_known), through the window
that makes cards before you read (reader_dialogs.PreReadDialog)."""
from __future__ import annotations

from scriptorium.core.both import to_learn
from scriptorium.lang.languages import LANG_NAMES
from scriptorium.texts.across import SIDES
from scriptorium.ui.reader_dialogs import Offer, PreReadDialog


def offer_cards(app, parent, lang: str, rows, on_done=None) -> PreReadDialog:
    """Open the window for these (HalfKnown)."""
    name = LANG_NAMES[lang]
    offer = Offer(f"{name} words your {SIDES[lang].name} gives you", "this list", to_learn(app.forms, lang, [h.word for h in rows]),
                  f"{name} from {SIDES[lang].name}")
    return PreReadDialog(app, parent, lambda _: offer, on_done=on_done, page=True)
