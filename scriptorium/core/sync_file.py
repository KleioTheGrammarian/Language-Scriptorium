"""One device's part of the folder that keeps computers in step (sync.py), as a single file to be carried over: with a USB
stick, or sent from a phone. It's a zip with the folder as it is, so it can also just be unpacked into the shared one, and the
other way round: one that somebody has made of the whole folder will do.

It comes from outside, so it's taken apart with care: only files that are called as sync.py calls them are looked at, and
nothing is put in place that isn't what its name says. This device's own part is never taken from a file: that would be an
older one.

Your notes and graphs (notebook/in_step.py) go along: the list of them, and the files that it names, wherever in the folder those
are, but for large ones."""
from __future__ import annotations

import hashlib
import os
import re
import zipfile
import zlib
from collections.abc import Generator

from scriptorium.core.sync import (FOLDER, INDEX, NAME, NOTES, NOTES_LIST, PICTURES, PIECES, Computer, computers,
                                   put_whole)
from scriptorium.core.sync_state import checksum
from scriptorium.core.sync_tables import picture_name
from scriptorium.place import loads
from scriptorium.turns import finish

LARGEST = 64 * 2 ** 20                                  # bytes: one piece or one picture, unpacked
MOST = 2 ** 30                                          # and all of them
LARGE = 20 * 2 ** 20                                    # a file among your notes that's larger, as it's kept there, isn't carried
MOST_LIST = 200 * 2 ** 20                               # a list of notes, unpacked
WHOSE = re.compile(r"[\w .-]{1,40}-([0-9a-f]{8})")      # a device's own folder, with its id at the end (InStep)
DAMAGED = "It’s damaged: make it again."


class NotOne(ValueError):
    """It isn't such a file, or it's damaged. The message says which."""


def _listed(data: bytes) -> tuple[float, set[str]]:
    """(when a list of somebody's notes was written, the names of the files that are in it)."""
    its = loads(zlib.decompressobj().decompress(data, MOST_LIST).decode("utf-8", "surrogatepass"))
    names = {rec.get(k) for rec in its["notes"].values() for k in ("s", "i")}
    return float(its["time"]), {n for n in names if isinstance(n, str) and NAME.fullmatch(n)}


def _when(path: str) -> float:
    """When the list of notes that's there was written; 0 if it isn't one."""
    try:
        with open(path, "rb") as f:
            return _listed(f.read())[0]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, zlib.error):
        return 0.0


def _notes_of(folder: str, whose: str) -> dict[str, str]:
    """{the name of each file that somebody's list of notes names: where it is}, in whichever part of the folder."""
    try:
        with open(os.path.join(whose, NOTES_LIST), "rb") as f:
            _, wanted = _listed(f.read())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, zlib.error):
        return {}
    out = {}
    for one in [whose, *(os.path.join(folder, n) for n in sorted(os.listdir(folder)))]:
        try:
            with os.scandir(os.path.join(one, NOTES)) as there:
                out = {e.name: e.path for e in there if e.name in wanted and e.stat().st_size <= LARGE} | out
        except OSError:
            continue
    return out


def packing(folder: str, me: str, to: str) -> Generator[None, None, None]:
    """Make a file at `to` of what the device with the id `me` has in the folder, in small steps (turns.py)."""
    its = next((c for c in computers(folder) if c.id == me), None)
    if its is None:
        raise FileNotFoundError("nothing has been written down yet")
    name, part = os.path.basename(its.folder), to + ".part"
    with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as z:            # (the pieces are packed already)
        for sub in (PIECES, PICTURES):
            there = os.path.join(its.folder, sub)
            for f in sorted(os.listdir(there)) if os.path.isdir(there) else ():
                if NAME.fullmatch(f) and (sub == PICTURES or f in its.pieces.values()):
                    z.write(os.path.join(there, f), f"{FOLDER}/{name}/{sub}/{f}")
                    yield
        for f, path in sorted(_notes_of(folder, its.folder).items()):
            z.write(path, f"{FOLDER}/{name}/{NOTES}/{f}")
            yield
        if os.path.exists(path := os.path.join(its.folder, NOTES_LIST)):
            z.write(path, f"{FOLDER}/{name}/{NOTES_LIST}")
        z.write(os.path.join(its.folder, INDEX), f"{FOLDER}/{name}/{INDEX}")
    os.replace(part, to)


def pack(folder: str, me: str, to: str) -> None:
    """packing(), at once."""
    finish(packing(folder, me, to))


def _parts(z: zipfile.ZipFile) -> dict[str, dict[str, zipfile.ZipInfo]]:
    """What's in a file: {a device's folder: {"pieces/3f…": where that is}}, of what has the right names."""
    out: dict[str, dict[str, zipfile.ZipInfo]] = {}
    size, lists, subs = 0, (INDEX, NOTES_LIST), (PIECES, PICTURES, NOTES)
    for info in z.infolist():
        parts = info.filename.replace("\\", "/").split("/")
        k = next((k for k, x in enumerate(parts[:-1]) if WHOSE.fullmatch(x) and parts[k + 1] in lists + subs), None)
        if info.is_dir() or k is None:
            continue
        name = "/".join(parts[k + 1:])
        if name not in lists and not (len(parts) == k + 3 and parts[k + 1] in subs and NAME.fullmatch(parts[k + 2])):
            continue
        if parts[k + 1] == NOTES and info.file_size > LARGE:
            continue
        size += info.file_size
        if info.file_size > LARGEST or size > MOST:
            raise NotOne("It’s too large to be a file of Scriptorium’s.")
        out.setdefault(parts[k], {})[name] = info
    return {whose: names for whose, names in out.items() if INDEX in names}


def _is(sub: str, name: str, data: bytes) -> bool:
    """Whether what's in a file is what it's called after."""
    if sub == PICTURES:
        return picture_name(data) == name
    if sub == NOTES:
        its, sum_ = zlib.decompressobj(), hashlib.sha256()
        while part := its.decompress(data, 2 ** 20):    # (a little at a time: it says nowhere how much there is)
            sum_.update(part)
            data = its.unconsumed_tail
        return its.eof and sum_.hexdigest() == name
    return checksum(zlib.decompress(data)) == name


def _take(z: zipfile.ZipFile, whose: str, names: dict[str, zipfile.ZipInfo], folder: str) -> Generator[None, None, None]:
    """Put a device's part into the folder. What's there of it already stays if it's newer."""
    index, its_id = z.read(names[INDEX]), WHOSE.fullmatch(whose)[1]
    try:
        its = loads(index.decode())
        wanted, when = {str(s) for s in its["pieces"].values()}, float(its["time"])
        if its["computer"] != its_id:
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise NotOne(DAMAGED) from e
    there = next((c for c in computers(folder) if c.id == its_id), None)
    if there is not None and there.time > when:
        return
    to = there.folder if there is not None else os.path.join(folder, whose)
    for sub in (PIECES, PICTURES, *([NOTES] if NOTES_LIST in names else ())):
        os.makedirs(os.path.join(to, sub), exist_ok=True)
    for name, info in names.items():
        sub, _, its_name = name.partition("/")
        if not its_name or not os.path.isdir(os.path.join(to, sub)) or os.path.exists(os.path.join(to, sub, its_name)):
            continue
        yield
        data = z.read(info)
        if not _is(sub, its_name, data):
            raise NotOne(DAMAGED)
        put_whole(os.path.join(to, sub, its_name), data)
    if not all(NAME.fullmatch(piece) and os.path.exists(os.path.join(to, PIECES, piece)) for piece in wanted):
        raise NotOne("Something is missing in it: make it again.")
    if NOTES_LIST in names:
        its_list, at = z.read(names[NOTES_LIST]), os.path.join(to, NOTES_LIST)
        try:
            when_, _ = _listed(its_list)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise NotOne(DAMAGED) from e
        if not os.path.exists(at) or _when(at) <= when_:
            put_whole(at, its_list)
    put_whole(os.path.join(to, INDEX), index)           # (last: then all that it names is there)


def unpacking(path: str, folder: str, me: str = "") -> Generator[None, None, list[Computer]]:
    """Put what's in the file at `path` into the folder, in small steps: the devices it's from. me: this one's id. A NotOne if it
    can't be that."""
    try:
        with zipfile.ZipFile(path) as z:
            its = _parts(z)
            theirs = {whose: names for whose, names in its.items() if not whose.endswith(f"-{me}")} if me else its
            if not its:
                raise NotOne("That isn’t a file that Scriptorium made to carry over.")
            if not theirs:
                raise NotOne("This file is from this device itself. Open it on the other one.")
            for whose, names in theirs.items():
                yield from _take(z, whose, names, folder)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError) as e:
        raise NotOne("That isn’t a file that Scriptorium made to carry over, or it’s damaged.") from e
    ids = {WHOSE.fullmatch(whose)[1] for whose in theirs}
    return [c for c in computers(folder) if c.id in ids]


def unpack(path: str, folder: str, me: str = "") -> list[Computer]:
    """unpacking(), at once."""
    return finish(unpacking(path, folder, me))
