"""The phone and a computer in step: the phone is one more of the computers that core/sync.py keeps the same, through a folder
that each writes its own part of. The phone has that folder in its own storage. What's in it is carried over in a file
(core/sync_file.py), or through Dropbox or a folder on the phone, which is the page's business (phone/shared.js): it keeps this
folder and the one there the same.

Your notes and graphs are files, and are put together after the cards (notebook/in_step.py), in the same round."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from collections.abc import Generator

from scriptorium.core import sync, sync_file
from scriptorium.core.carry import carry_over
from scriptorium.lang.languages import lang_of_urn
from scriptorium.notebook.in_step import Done, NotesInStep
from scriptorium.phone.cards import on_day
from scriptorium.phone.notes import Notes
from scriptorium.phone.reading import Reading
from scriptorium.texts.own import OwnTexts, is_own

FOLDER = "step"                                         # where the folder is, among the phone's files
CAME, MADE = "came.zip", "made.zip"                     # a file from another device, and one for it
NAME = "Phone"                                          # what a phone is called until somebody says something else
TRIES = 4                                               # how often a round is begun again when something was changed meanwhile
SETTING = "phone_name"


class Together:
    """The phone's part in keeping in step."""

    def __init__(self, folder: str, reading: Reading, notes: Notes):
        self.folder, self.reading, self.notes = folder, reading, notes
        self.papers = NotesInStep(notes.book)
        self._looked = False                            # whether the notes were compared with those of the last round, once
        self._step: sync.InStep | None = None
        self._last: sync.Round | None = None            # what came of the last round

    @property
    def _store(self):
        return self.reading.cards.store

    @property
    def step(self) -> sync.InStep:
        """What does it. (The cards can be others now, from a copy.)"""
        store = self._store
        if self._step is None or self._step.store is not store:
            self._step = sync.InStep(store, self.reading.library, self.reading.cards.copies_folder, self._name(), "phone")
        return self._step

    def _name(self) -> str:
        return self._store.setting(SETTING) or NAME

    @property
    def _there(self) -> str:
        path = os.path.join(self.folder, FOLDER)
        os.makedirs(path, exist_ok=True)
        return path

    # ------------------------------------------------------------ how it stands
    def step_state(self) -> dict:
        """Whether it's on, with whom, and what there is to say about it."""
        step, last = self.step, self._last
        there = sync.computers(step.folder) if step.on else []
        others, mine = [c for c in there if c.id != step.me[0]], next((c for c in there if c.id == step.me[0]), None)
        its_folder = os.path.basename(mine.folder) if mine else f"{sync.safe_name(step.me[1])}-{step.me[0]}"
        langs, here = self._store.languages(), {w["urn"] for w in self.reading.library.works()}
        texts = {u for c in others for u in c.texts if u not in here and not is_own(u) and lang_of_urn(u) in langs}
        return {"on": step.on, "name": self._name(), "mine": its_folder if step.on else "", "last": step.last,
                "changed": step.on and (step.changed_here or step.to_send or self._notes_changed), "kept": len(step.kept()),
                "others": [{"name": c.name, "when": c.time} for c in others],
                "waiting": last.waiting if last else [], "newer": last.newer if last else [], "texts": sorted(texts)}

    @property
    def _notes_changed(self) -> bool:
        """Whether a note was changed here since the last round. The files themselves are looked at once, as the app may have been
        closed since."""
        if not self._looked:
            self._looked = True
            self.notes.touched = self.notes.touched or self.papers.changed_here(self.step.me[0])
        return self.notes.touched

    def step_name(self, name: str) -> dict:
        """What the others are to call this phone. Only before it's on: they know it by that name then."""
        if name.strip() and not self.step.on:
            name, store = " ".join(sync.safe_name(name).split()), self._store
            store.set_setting(SETTING, name)
            if self.step.me[0]:                         # (it was on once: it's still the same phone)
                its_id, _, place = json.loads(store.setting("sync_me"))
                store.set_setting("sync_me", json.dumps([its_id, name, place]))
            self._step = None
        return self.step_state()

    # ------------------------------------------------------------ the first time
    def step_look(self) -> Generator:
        """How it would be if this phone were put together with what's in the folder, in small steps; nothing is changed."""
        found = yield from self.step.preparing(self.step.begin(self._there))
        found.files.close()
        here, there, whole = yield from self.papers.counting(sync.the_folder(self._there), self.step.me)
        return {"here": found.here | {"papers": here}, "together": sync.counts_of(found.state) | {"papers": whole},
                "differ": found.differ, "deleted": found.deleted, "waiting": found.waiting, "newer": found.newer,
                "others": [{"name": c.name, "counts": c.counts | {"papers": there.get(c.name, 0)}, "said": on_day(c.time)}
                           for c in found.others]}

    def step_begin(self, mine: bool = False) -> Generator:
        """Turn it on, with the first round. mine: where a card says something else here than there, it's this one that counts."""
        self.step.turn_on(self._there, mine)
        return (yield from self.step_round())

    def step_off(self) -> dict:
        """Stop. Everything stays as it is."""
        self.step.turn_off()
        return self.step_state()

    # ------------------------------------------------------------ a round
    def step_round(self, back: str = "") -> Generator:
        """Put together what the others have written with what's here, and write that down for them, in small steps: what changed
        here. back: what to do when an older copy of the cards was put back (InStep.prepare)."""
        step = self.step
        if self.reading.library.moved():
            carry_over(self._store, self.reading.library)
        for _ in range(TRIES):
            own = {t.urn for t in OwnTexts(self._store).all()}
            try:
                done = yield from step.preparing(step.begin(), back=back)
            except sync.Older:
                return {"older": True}
            try:
                if step.commit(done):
                    yield from step.sending(done)
                    break
            except sqlite3.OperationalError:            # (a text is just being put into the library)
                pass
            finally:
                done.files.close()
            yield 0.5                                   # (somebody is just doing something)
        else:
            return {"later": True}
        self._last = done
        if done.changed:
            self._came(own)
        its = yield from self._notes_round()
        return {"changed": sorted(done.changed), "waiting": done.waiting, "newer": done.newer, "deleted": done.deleted,
                "notes": sorted(its.changed), "twice": [list(x) for x in its.twice]}

    def _notes_round(self) -> Generator[None, None, Done]:
        """The same for your notes and graphs. What was changed here and elsewhere at once is there twice then."""
        self.notes.touched, self._looked = False, True  # (what's written while it goes on is for the next)
        try:
            its = yield from self.papers.rounding(self.step.folder, self.step.me)
        except BaseException:
            self.notes.touched = True
            raise
        if its.changed:
            self.notes.came()
        return its

    def _came(self, own: set[str]):
        """Something came from another device: whatever goes by the cards or the texts follows."""
        store, library = self._store, self.reading.library
        for urn in own - {t.urn for t in OwnTexts(store).all()}:
            library.delete_work(urn)
        carry_over(store, library)
        self.reading.changed()

    # ------------------------------------------------------------ in a file
    def step_file(self) -> Generator:
        """A file with what this phone has, for a computer, in small steps: what it's called, and where it is. It's turned on with
        that, if it wasn't."""
        if not self.step.on:
            self.step.turn_on(self._there)
        its = yield from self.step_round()
        if its.get("older") or its.get("later"):
            return its
        yield from sync_file.packing(self.step.folder, self.step.me[0], os.path.join(self.folder, MADE))
        return {"name": f"Scriptorium, {self._name()} {time.strftime('%Y-%m-%d %H.%M')}.zip", "path": MADE}

    def step_bring(self) -> Generator:
        """A file has come from a computer: put it in the folder, in small steps. Whose it is."""
        path = os.path.join(self.folder, CAME)
        try:
            its = yield from sync_file.unpacking(path, sync.the_folder(self._there), self.step.me[0])
        finally:
            os.remove(path)
        return [{"name": c.name, "said": on_day(c.time)} for c in its]

    # ------------------------------------------------------------ changed on both
    def step_kept(self) -> list[dict]:
        """What was changed on two devices at once: the versions that didn't count, the latest first."""
        return [{"id": k["id"], "kind": k["kind"], "name": k["name"], "field": k["field"], "text": k["text"],
                 "computer": k["computer"], "said": on_day(k["at"])} for k in self.step.kept()]

    def step_forget(self, ids: list[str]) -> list[dict]:
        """You've seen these."""
        self.step.dismiss(ids)
        return self.step_kept()
