"""The phone's exercise with verse: lines of its texts to scan (texts/scansion_drill.py, as on a computer). Somebody marks
each syllable long or short, or says what the feet are, and is told why each is as long as it is."""
from __future__ import annotations

from collections.abc import Generator

from scriptorium.core.form_drill import Round
from scriptorium.lang import scan_help
from scriptorium.lang.languages import LANG_NAMES
from scriptorium.phone.practice import Rounds
from scriptorium.phone.reading import Reading
from scriptorium.texts import scansion_drill
from scriptorium.texts.library import short_names
from scriptorium.texts.scansion import feet
from scriptorium.texts.scansion_drill import KINDS, MARK, WAYS, WITH_FEET


class Scanning(Rounds):
    """A round of lines."""
    WHAT = "scansion"

    def __init__(self, reading: Reading):
        super().__init__()
        self.reading, self.cards = reading, reading.cards

    def scan_choices(self, lang: str = "") -> dict:
        """What there is to practise, and what was chosen the last time."""
        store, library = self.cards.store, self.reading.library
        langs = store.languages()
        lang = next((x for x in (lang, store.setting("scan_lang")) if x in langs), langs[0])
        way = store.setting("scan_way")
        chosen = store.setting("scan_kinds").split(",")
        return {"lang": lang, "langs": {x: LANG_NAMES[x] for x in langs}, "way": way if way in WAYS else MARK, "ways": WAYS,
                "kinds": {k: names[lang] for k, names in KINDS.items() if lang in names}, "with_feet": WITH_FEET,
                "chosen": [k for k in KINDS if k in chosen],
                "there": library.db is not None and bool(scansion_drill.verse(library.db, lang))}

    def begin_scan(self, lang: str, way: str, kinds: list[str]) -> Generator:
        """Begin a round of new lines, in small steps: the first one."""
        store, library = self.cards.store, self.reading.library
        for key, value in (("scan_lang", lang), ("scan_way", way), ("scan_kinds", ",".join(k for k in KINDS if k in kinds))):
            if store.setting(key) != value:
                store.set_setting(key, value)
        its = scansion_drill.looking(library.path, lang, set(kinds), way, library.lemmas(), library.morphs())
        return (yield from self.begin(Round(way, size=scansion_drill.SIZE), its))

    def _asked(self) -> dict:
        its, line = self.round, self.round.question
        if line is None:
            return {**self.about(), "over": True, "first": its.first}
        sc, last = line.scansion, max(line.feet, default=-1)
        edges = [0, *(s.onset + (line.text[s.onset:s.onset + 1] == " ") for s in sc.syllables[1:]), len(line.text)]
        return {**self.about(), "way": its.drill, "again": any(m is line for m in its.missed), "metre": sc.metre.name,
                "shape": scan_help.shape(sc.metre), "rules": scan_help.SOUNDS[line.lang].rules, "lang": line.lang, "text": line.text,
                "source": f"{short_names(self.reading.library.work(line.urn) or {})} {line.cite}",
                "syllables": [[a, b, s.start, s.end, k in line.either] for k, (s, a, b) in
                              enumerate(zip(sc.syllables, edges, edges[1:]))],
                "unheard": scan_help.unheard(line.marked, line.lang, sc),
                # what each foot is up to the last that can be one thing or another, or nothing for those that are asked
                "feet": [None if i in line.feet else line.foot(i) for i in range(last + 1)] if its.drill != MARK else [],
                "rest": sum(len(line.foot(i)) for i in range(last + 1, len(sc.metre.slots)))}

    def say_scan(self, given: list[str] | None) -> dict:
        """Check an answer: a mark for each syllable, or a foot for each that's asked. With nothing, it's just shown how it
        scans."""
        line, way = self.round.question, self.round.drill
        its, sc = line.check(way, given or []), line.scansion
        self.round.answer(its.right)
        resting = "" if sc.caesura is None else line.text[:sc.caesura].rstrip().split()[-1].strip(",.;:·!?“”‘")
        return {**self.about(), "right": its.right, "heading": its.heading, "about": its.about, "wrong": its.wrong, "explain": its.explain,
                "whys": [line.why(k) for k in range(len(sc.syllables))],
                "lengths": ["X" if k in line.either else s.length for k, s in enumerate(sc.syllables)],
                "bands": [[f.start, f.end, f.name] for f in feet(line.text, sc)], "caesura": sc.caesura, "resting": resting}

    def next_scan(self) -> Generator:
        """Go on to the next line, in small steps, as it may still have to be found."""
        return self.go_on()

    def stop_scan(self) -> None:
        """Somebody has left: no more lines are looked for."""
        self.stop()

    def scan_place(self) -> dict | None:
        """Where the line is in its text, to open it there."""
        line = self.round.question if self.round else None
        return line and self.reading.spot(line.urn, line.seq, line.scansion.syllables[0].onset)
