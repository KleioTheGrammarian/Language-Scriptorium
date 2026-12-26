"""A copy of all your notes, as a zip of the files as they are, which any program can open; and one brought back. That takes
nothing away: what's here already stays, and a file that says something else than the one here is put beside it."""
from __future__ import annotations

import os
import zipfile
from collections.abc import Generator

from scriptorium.notebook.files import GRAPH, INK, NOTE, NameProblem, Notebook, ink_of, is_graph, parent
from scriptorium.notebook.graph import PICTURES

LARGEST, MOST = 64 * 2 ** 20, 2 ** 30                   # bytes of a file, and of all of them, unpacked


class NotOne(ValueError):
    """It isn't such a zip."""


def zipping(book: Notebook, to: str) -> Generator[None, None, int]:
    """Make a zip at `to` of everything in the notes folder but the trash, in small steps (turns.py): how many files it has."""
    n, part = 0, to + ".part"
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
        for where, inner, names in os.walk(book.folder):
            inner[:] = sorted(d for d in inner if not d.startswith("."))
            for name in sorted(names):
                if not name.startswith("."):
                    path = os.path.join(where, name)
                    z.write(path, os.path.relpath(path, book.folder).replace(os.sep, "/"))
                    n += 1
                    yield
    os.replace(part, to)
    return n


def _files(z: zipfile.ZipFile, book: Notebook) -> dict[str, zipfile.ZipInfo]:
    """The notes, graphs and pictures in it, by where they go: {a path: where it is in the zip}. A folder that everything is in
    is left out, if it's called "notes", as when somebody has zipped the folder itself."""
    out, size = {}, 0
    for info in z.infolist():
        path = info.filename.replace("\\", "/")
        if info.is_dir() or not path.lower().endswith((NOTE, GRAPH, INK, *PICTURES)) or any(
                p.startswith(".") or p != p.strip() for p in path.split("/")):
            continue
        try:
            book.full(path)
        except NameProblem:
            continue
        size += info.file_size
        if info.file_size > LARGEST or size > MOST:
            raise NotOne("It’s too large.")
        out[path] = info
    if out and all(p.lower().startswith("notes/") for p in out):
        out = {p[6:]: info for p, info in out.items()}
    return out


def unzipping(book: Notebook, path: str) -> Generator[None, None, dict[str, int]]:
    """Bring in what's in a zip, in small steps: how many files are "new", and how many were here already, the "same"."""
    came = {"new": 0, "same": 0}
    try:
        with zipfile.ZipFile(path) as z:
            its = _files(z, book)
            if not any(p.lower().endswith((NOTE, GRAPH)) for p in its):
                raise NotOne("There are no notes in it.")
            for to in sorted(p for p in its if not p.lower().endswith(INK)):
                yield
                data, ink = z.read(its[to]), z.read(its[ink_of(to)]) if is_graph(to) and ink_of(to) in its else b""
                if _here(book, to) == (data, ink):
                    came["same"] += 1
                    continue
                if to.lower().endswith((NOTE, GRAPH)):
                    to = book.free(parent(to), to.rpartition("/")[2])
                elif book.exists(to):
                    book.add_file(parent(to), to.rpartition("/")[2], data)
                    came["new"] += 1
                    continue
                if ink:                                 # (first, so that a graph is never here without it)
                    book.write(ink_of(to), ink)
                book.write(to, data)
                came["new"] += 1
    except (zipfile.BadZipFile, EOFError, NotImplementedError, RuntimeError, OSError) as e:
        raise NotOne("That isn’t a zip that can be opened, or it’s damaged.") from e
    return came


def _here(book: Notebook, path: str) -> tuple[bytes, bytes] | None:
    """What's in a file here, and in its handwriting's if it's a graph with some."""
    its = []
    for p in (path, ink_of(path) if is_graph(path) else ""):
        full = book.full(p) if p else ""
        if p and os.path.isfile(full):
            with open(full, "rb") as f:
                its.append(f.read())
        elif p == path:
            return None
        else:
            its.append(b"")
    return its[0], its[1]
