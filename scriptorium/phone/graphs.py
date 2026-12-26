"""A graph on the phone: the same .canvas files as on a computer (notebook/graph.py). The phone looks at one, goes about in it,
and makes simple changes: a text, a heading or a note more, a line, a box in another place. phone/graph.js draws it.

What a node shows of something of the app's (a passage, an entry, a quiz) is worked out on a computer. The file keeps a copy of
that, and the copy is what the phone shows. A node that the phone doesn't know stays in the file as it is."""
from __future__ import annotations

from collections.abc import Collection, Generator, Iterable
from dataclasses import replace

from scriptorium.notebook import graph as made
from scriptorium.notebook.arrange import Box, Point, around, between, on_curve, within
from scriptorium.notebook.files import NameProblem, Page, is_graph, title
from scriptorium.notebook.graph import (APP, FILE, FRAME, HEADING, NOTE, TEXT, Edge, Graph, Node, NotAGraph, new_id,
                                        room_for)
from scriptorium.notebook.ink import NotInk, Stroke, edge, outline
from scriptorium.notebook.layout import BIG, SIZES, UNIT
from scriptorium.phone.notes import Notes

NOTE_SIZE, HEADING_SIZE = (400, 320), (420, SIZES[BIG] * UNIT * 1.5)        # units, of what's new, as on a computer
LETTER, LINE = 7.4, 22                                  # about how wide a letter is, and how high a line: what fits in a box
HEAD = 30                                               # the height of a box's title


def shifted(box: Box, by: Point) -> Box:
    """A box that's been moved so far."""
    return box[0] + by[0], box[1] + by[1], box[2] + by[0], box[3] + by[1]


class Graphs:
    """The graph that's open, and what's done to it. Every change is saved at once."""

    def __init__(self, notes: Notes):
        self.notes, self.book = notes, notes.book
        self.path = ""
        self._graph = Graph()
        self._had: Page | None = None                   # its file as it was last read or saved, and its handwriting's
        self._ink: Page | None = None
        self._written = lambda e: ("", "")              # which sides its file says the ends of a line are on
        self._drawn: set[str] = set()                   # the lines that aren't as they were in the file
        self._words: dict[str, tuple] = {}              # where the words are that lines are from, as the page has found them

    # ------------------------------------------------------------ all of it
    def graph(self, path: str) -> Generator[None, None, dict]:
        """A graph as it's in its file, with all there is to draw, in small steps."""
        yield from self.notes.looking()
        its = {**self.notes._named(path), "nodes": [], "lines": [], "ink": []}
        try:
            self._read(path)
        except (NotAGraph, NotInk) as e:
            return its | {"trouble": str(e)}
        except (OSError, NameProblem) as e:
            raise LookupError("This graph isn’t here any more.") from e
        g = self._graph
        for n in list(g.nodes.values()):
            its["nodes"].append((yield from self._node(n)))
        its["lines"] = [self._line(e) for e in g.edges.values()]
        its["ink"] = self._strokes()
        return its | {"undo": g.can_undo}

    def _read(self, path: str) -> None:
        had = self.book.read(path)
        g, ink = made.read(had.text), self.book.read_ink(path)
        if ink is not None:
            g.read_ink(ink.text)
        self.path, self._graph, self._had, self._ink = path, g, had, ink
        self._written, self._drawn, self._words = made.written_sides(had.text), set(), {}

    def _open(self) -> Graph:
        if not self.path:
            raise LookupError("No graph is open.")
        return self._graph

    # ------------------------------------------------------------ what's drawn
    def _node(self, n: Node) -> Generator[None, None, dict]:
        """One node: {"id", "kind", its place, and what's in it}."""
        kind = "picture" if n.picture else "graph" if n.nested else n.kind
        out = {"id": n.id, "kind": kind, "x": n.x, "y": n.y, "w": n.w, "h": n.h, "scale": n.scale, "color": n.color,
               "title": n.title}
        if n.kind == NOTE:
            out |= {"title": title(n.text), "path": n.text}
            try:
                text = self.book.read(n.text).text
            except (OSError, NameProblem):
                return out | {"gone": True}
            return out | (yield from self._inside(n, text, n.text))
        if n.kind in (TEXT, APP):
            out |= (yield from self._inside(n, n.text, self.path))
            return out | ({"text": n.text} if n.kind == TEXT else {})
        if n.nested:
            return out | {"title": title(n.text), "path": n.text} | self._small(n.text)
        if n.picture:
            at = f"notes/{n.text}" if self.book.exists(n.text) else None
            return out | {"title": n.text.rpartition("/")[2], **({"path": at} if at else {"gone": True})}
        return out | {"text": n.text}                   # (a heading, a frame, an address, a pad's paper, another file)

    def _inside(self, n: Node, text: str, at: str) -> Generator[None, None, dict]:
        """The blocks that a box has room for, or a little more; `more`, if that isn't all."""
        blocks, high, across = [], 0.0, max(1.0, (n.w / n.scale - 24) / LETTER)
        all_ = yield from self.notes.blocks(text, at)
        cut = next((k for k, b in enumerate(all_) if b["k"] == "rule" and k), 0) if n.kind == TEXT and n.cover else 0
        if cut:
            return {"blocks": all_[:cut], "covered": True}
        for b in all_:
            if high > n.h / n.scale:
                return {"blocks": blocks, "more": True}
            blocks.append(b)
            letters = sum(len(t.get("t", "")) for r in b["in"] for t in r.get("in", (r,)))
            high += LINE * max(len(b.get("rows", ())), letters // across + 1)
        return {"blocks": blocks}

    def _small(self, path: str) -> dict:
        """A graph that's on this one, small: its boxes, and the lines between them."""
        try:
            g = made.read(self.book.read(path).text)
        except (OSError, NameProblem):
            return {"gone": True}
        except NotAGraph:
            return {}
        if not g.nodes:
            return {}
        return {"round": around(n.box for n in g.nodes.values()),
                "boxes": [[n.x, n.y, n.w, n.h, n.color, n.kind] for n in g.nodes.values()],
                "between": [between(g.nodes[e.a].box, g.nodes[e.b].box)[0] for e in g.edges.values()]}

    def _line(self, e: Edge, moved: Collection[str] = (), by: Point = (0, 0)) -> dict:
        """A line: its curve, where its words go, and how it looks. moved: the nodes that are being moved now, and how far."""
        g = self._graph
        a, b = g.nodes[e.a], g.nodes[e.b]
        words = self._words.get(e.id, (None, None))
        boxes, words = ([shifted(box, by) if box and i in moved else box for i, box in zip((e.a, e.b), its)]
                        for its in ((a.box, b.box), words))
        its, _ = between(*boxes, (e.a_side, e.b_side), tuple(words))
        out = {"id": e.id, "a": e.a, "b": e.b, "curve": its, "at": on_curve(its, .5), "scale": min(a.scale, b.scale),
               "color": e.color, "arrows": [e.a_arrow, e.b_arrow], "label": e.label, "dash": e.line}
        return out | ({"words": [list(e.a_word), list(e.b_word)]} if e.a_word or e.b_word else {})

    def _strokes(self) -> list[dict]:
        """The handwriting: each stroke's shape."""
        return [self._stroke(s) for s in self._graph.strokes.values()]

    @staticmethod
    def _stroke(s: Stroke) -> dict:
        def way(p: Iterable[float]) -> str:
            its = [f"{v:.5g}" for v in p]
            return "M" + " ".join(map(",".join, zip(its[0::2], its[1::2]))) + "Z"
        p = s.points
        out = {"id": s.id, "x": s.x, "y": s.y, "color": s.color, "pad": s.pad, "way": "".join(map(way, outline(p, s.nib)))}
        # (a round pen's stroke has round ends, and one of a broad nib is as thick as the nib's edge)
        return out | ({"edge": edge(p[2])[2]} if s.nib else {"ends": [[*p[:2], p[2] / 2], [*p[-3:-1], p[-1] / 2]]})

    def graph_words(self, places: dict[str, list]) -> list[dict]:
        """The page has found where the words are that some lines are from: {a line: [the box of the one, of the other]}. The
        lines as they go then."""
        self._words |= {i: tuple(tuple(box) if box else None for box in its) for i, its in places.items()}
        return [self._line(self._graph.edges[i]) for i in places if i in self._graph.edges]

    # ------------------------------------------------------------ changing it
    def _change(self, put: Iterable[Node | Edge] = (), gone: Iterable[str] = (), name: str = "", joined: bool = False
                ) -> Generator[None, None, dict]:
        return (yield from self._changed(self._open().change(put, gone, name=name, joined=joined)))

    def _changed(self, ids: Iterable[str]) -> Generator[None, None, dict]:
        """Save it, and say what's different now: the nodes, the lines with them, and what isn't there any more."""
        g, ids = self._graph, set(ids)
        lines = {e.id for e in g.edges_of(ids)} | (ids & g.edges.keys())
        self._drawn |= lines
        self._save()
        out = {"nodes": [], "lines": [self._line(g.edges[i]) for i in g.edges if i in lines], "undo": g.can_undo,
               "gone": [i for i in ids if i not in g.nodes and i not in g.edges and i not in g.strokes]}
        for i in list(g.nodes):
            if i in ids:
                out["nodes"].append((yield from self._node(g.nodes[i])))
        if ids - g.nodes.keys() - g.edges.keys():       # (handwriting, which goes with a frame)
            out["ink"] = self._strokes()
        return out

    def _sides(self, e: Edge) -> tuple[str, str]:
        """The sides that the file says a line goes from and to: as it says already, unless something was moved."""
        return self._written(e) if e.id not in self._drawn and all(self._written(e)) else between(
            self._graph.nodes[e.a].box, self._graph.nodes[e.b].box, (e.a_side, e.b_side))[1]

    def _save(self) -> None:
        g = self._graph
        saved, self._ink = self.book.save_graph(self.path, g.dump(self._sides), self._had, g.dump_ink(), self._ink)
        self._had = saved.page
        self.notes.saved(self.path, saved.page)
        if saved.other:                                 # (another device's, which is kept beside it)
            self.notes.came()

    def graph_add(self, kind: str, near: list[float], text: str = "", size: list[float] | None = None
                  ) -> Generator[None, None, dict]:
        """Put something on it: a "text", a "heading", a "frame", an address ("web"), or a "note" or "graph" by its path. It goes
        where somebody is looking (`near`: a place of the plane), or as near as there's room. `new` is its id."""
        kind = FILE if kind == "graph" else kind
        w, h = size or (HEADING_SIZE if kind == HEADING else NOTE_SIZE)
        n = Node(new_id(), kind, 0, 0, w, h, text)
        x, y = room_for(self._open(), w, h, tuple(near))
        return {**(yield from self._change([replace(n, x=x, y=y)], name="add")), "new": n.id}

    def graph_write(self, id: str, text: str, high: float = 0) -> Generator[None, None, dict]:
        """Write something else in a node, or on a line. high: how high a text is now."""
        g = self._open()
        its = g.nodes.get(id) or g.edges[id]
        put = replace(its, text=text, **({"h": high} if high else {})) if isinstance(its, Node) else replace(its, label=text)
        for e in g.edges_of([id]):
            self._words.pop(e.id, None)
        return (yield from self._change([put], name="write"))

    def _carried(self, ids: Iterable[str]) -> set[str]:
        """What moves when these do: they themselves, and what's in the frames among them, handwriting too."""
        g, out = self._graph, {i for i in ids if i in self._graph.nodes}
        for box in [g.nodes[i].box for i in out if g.nodes[i].kind == FRAME]:
            out |= {n.id for n in g.nodes.values() if within(n.box, box)}
            out |= {s.id for s in g.strokes.values() if not s.pad and within(s.box, box)}
        return out

    def graph_carried(self, id: str) -> list[str]:
        """What moves when this does."""
        return sorted(self._carried([id]))

    def graph_follow(self, id: str, by: list[float]) -> list[dict]:
        """The lines of what's just being moved, as they'd go if it were let go now."""
        g, moved = self._open(), self._carried([id])
        return [self._line(e, moved, by) for e in g.edges_of(moved)]

    def graph_move(self, id: str, by: list[float]) -> Generator[None, None, dict]:
        """Move a node, and a frame with all that's in it."""
        g, moved, by = self._open(), self._carried([id]), [float(round(v)) for v in by]
        its = [g.nodes.get(i) or g.strokes[i] for i in moved]
        for e in g.edges_of(moved):                     # (the words that lines are from go along)
            if e.id in self._words:
                self._words[e.id] = tuple(shifted(box, by) if box and i in moved else box
                                          for i, box in zip((e.a, e.b), self._words[e.id]))
        return (yield from self._change([replace(x, x=x.x + by[0], y=x.y + by[1]) for x in its], name="move"))

    def graph_connect(self, a: str, b: str) -> Generator[None, None, dict]:
        """Draw a line from one to another. `new` is its id, or that of the one there is."""
        g = self._open()
        had = next((e.id for e in g.edges.values() if (e.a, e.b, e.a_word, e.b_word) == (a, b, (), ())), "")
        if had or a == b:
            return {"nodes": [], "lines": [], "gone": [], "undo": g.can_undo, "new": had}
        e = Edge(new_id(), a, b)
        return {**(yield from self._change([e], name="connect")), "new": e.id}

    def graph_delete(self, id: str) -> Generator[None, None, dict]:
        """Take something off it. A note stays in its folder."""
        return (yield from self._change(gone=[id], name="delete"))

    def graph_undo(self) -> Generator[None, None, dict]:
        """Take back what was done last."""
        self._words.clear()                             # (the page looks for them again)
        return (yield from self._changed(self._open().undo() or ()))

    # ------------------------------------------------------------ from a note
    def note_on_graph(self, path: str, graph: str = "") -> dict:
        """Put a note on a graph, or with none on a new one: which that is."""
        graph = graph or self.notes.note_make(name="", graph=True)
        had, ink = self.book.read(graph), self.book.read_ink(graph)
        g = made.read(had.text)
        if any(n.kind == NOTE and n.text == path for n in g.nodes.values()):
            return {"path": graph, "name": title(graph), "had": True}
        w, h = NOTE_SIZE
        x, y = room_for(g, w, h)
        text = made.added(had.text, Node(new_id(), NOTE if not is_graph(path) else FILE, x, y, w, h, path))
        saved, _ = self.book.save_graph(graph, text, had, ink.text if ink is not None else "", ink)
        self.notes.saved(graph, saved.page)
        return {"path": graph, "name": title(graph), "had": False}
