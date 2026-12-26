"""Your notes and graphs on the phone (scriptorium/phone/notes.py and graphs.py): as the pages ask for them, over the same files
as a computer's. The pages themselves are tested in a browser (tests/in_browser/test_app.js).

Run with:  python -m unittest tests.test_phone_notes -v """
import json
import os
import shutil
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook import graph
from scriptorium.notebook.arrange import touches
from scriptorium.notebook.graph import APP, FRAME, NOTE, TEXT, Edge, Graph, Node
from scriptorium.notebook.ink import Stroke
from tests.test_phone_together import TogetherTest as Together

ILIAD = "urn:cts:greekLit:tlg0012.tlg001"


def drawn(*nodes: Node, edges=(), strokes=()) -> tuple[str, str]:
    """A graph's file, and its handwriting's."""
    g = Graph()
    g.nodes, g.edges = {n.id: n for n in nodes}, {e.id: e for e in edges}
    g.strokes = {s.id: s for s in strokes}
    return g.dump(), g.dump_ink()


class Case(unittest.TestCase):
    """A phone with notes, and nothing beside it."""
    setUp, new_phone, ask = Together.setUp, Together.new_phone, Together.ask

    def write(self, path: str, text: str) -> str:
        """A note that's there already, as if it had come from a computer."""
        self.phone.notes.book.write(path, text.encode())
        self.phone.notes.came()
        return path

    def text(self, path: str) -> str:
        return self.phone.notes.book.read(path).text

    def words(self, its: list) -> str:
        """The words of a block, without anything else."""
        return "".join(self.words(x["in"]) if "to" in x else x["t"] for x in its)


class ListTest(Case):
    def test_what_there_is(self):
        its = self.ask("notes_in")
        self.assertEqual((its["inside"], its["notes"], its["graphs"], its["lately"], its["trash"]), ([], 0, 0, [], 0))
        self.write("Homer/Iliad 1.md", "# Iliad 1\n\nThe *wrath* of **Achilles**.\n- [ ] read on")
        self.write("Homer/Books/One.md", "x")
        self.write("Latin.md", "arma virumque")
        self.write("Map.canvas", drawn(Node("a", TEXT, 0, 0, 100, 50, "hello"))[0])
        its = self.ask("notes_in")
        self.assertEqual([(x["name"], x.get("folder", False), x.get("graph", False)) for x in its["inside"]],
                         [("Homer", True, False), ("Latin", False, False), ("Map", False, True)])
        self.assertEqual((its["inside"][0]["n"], its["notes"], its["graphs"]), (2, 3, 1))
        its = self.ask("notes_in", folder="Homer")
        self.assertEqual([x["name"] for x in its["inside"]], ["Books", "Iliad 1"])
        self.assertEqual(its["inside"][1]["begins"], "The wrath of Achilles. read on")      # (not its name again)
        self.assertEqual(its["inside"][1]["where"], "Homer")
        self.assertEqual(self.ask("notes_in", folder="gone")["folder"], "")

    def test_the_last_changed_first(self):
        for n in range(8):
            self.write(f"{n}.md", str(n))
            os.utime(self.phone.notes.book.full(f"{n}.md"), (1_790_000_000 + n, 1_790_000_000 + n))
        self.assertEqual([x["name"] for x in self.ask("notes_in")["lately"]], ["7", "6", "5", "4", "3", "2"])

    def test_finding(self):
        self.write("a.md", "First line\nμῆνιν ἄειδε, θεά #homer/iliad")
        self.write("b.md", "nothing here")
        (its,) = self.ask("find_notes", text="μηνιν")
        self.assertEqual((its["path"], its["number"], its["line"][slice(*its["marks"][0])]), ("a.md", 1, "μῆνιν"))
        self.assertEqual([x["path"] for x in self.ask("find_notes", text="#homer")], ["a.md"])
        self.assertEqual(self.ask("note_tags"), [["homer", 1], ["homer/iliad", 1]])


class NoteTest(Case):
    def note(self, text: str, path: str = "x.md") -> dict:
        self.write(path, text)
        return self.ask("note", path=path)

    def test_its_blocks(self):
        its = self.note("# Title\nOne line\n  and another\n\n> quoted **bold *both***\n- [x] done\n    1. deeper\n\n---\n"
                        "| a | b |\n|:-:|--:|\n| 1 | 2 |\n\n```\ncode\n```")["blocks"]
        self.assertEqual([b["k"] for b in its], ["head", "para", "para", "para", "para", "rule", "table", "code"])
        self.assertEqual((its[0]["level"], self.words(its[1]["in"])), (1, "One line\n  and another"))
        self.assertEqual((its[2]["quote"], its[2]["gap"], [(r["t"], r.get("s", "")) for r in its[2]["in"]]),
                         (1, True, [("quoted ", ""), ("bold ", "b"), ("both", "bi")]))
        self.assertEqual([(b["mark"], b["deep"], b["n"]) for b in its[3:5]], [("☑", 1, 5), ("1.", 2, 6)])
        self.assertEqual((its[6]["sides"], self.words(its[6]["rows"][1][1])), (["center", "right"], "2"))
        self.assertEqual(self.words(its[7]["in"]), "code")

    def test_greek_and_latin(self):
        self.phone.notes._latin = {w: True for w in ("arma", "virumque", "cano", "ira")}
        (b,), = [self.note("Here μῆνιν ἄειδε and *ira*.")["blocks"]]
        self.assertEqual([(r["t"], r.get("lang")) for r in b["in"]],
                         [("Here ", None), ("μῆνιν ἄειδε", "grc"), (" and ", None), ("ira", "la"), (".", None)])
        (b,) = self.note("arma virumque cano")["blocks"]
        self.assertEqual(b["in"], [{"t": "arma virumque cano", "lang": "la"}])

    def test_where_links_lead(self):
        self.write("Homer/Iliad 1.md", "")
        self.write("Map.canvas", drawn()[0])
        self.write("Pictures/p.png", "")
        its = self.note("[[Iliad 1|the first]] [[Nobody]] [[Map.canvas]] ![[p.png]] ![[q.png]] <https://x.org> #tag Smyth 1024")
        links = [r["to"] for r in its["blocks"][0]["in"] if "to" in r]
        self.assertEqual([(x["k"], x.get("path"), x.get("no", False), x.get("graph", False)) for x in links], [
            ("note", "Homer/Iliad 1.md", False, False), ("note", None, True, False), ("note", "Map.canvas", False, True),
            ("image", "notes/Pictures/p.png", False, False), ("image", None, True, False), ("web", None, False, False),
            ("tag", None, False, False), ("section", None, True, False)])
        self.assertEqual(self.words(its["blocks"][0]["in"]).split(" ")[:2], ["the", "first"])

    def test_a_place_in_a_text(self):
        def link():
            (b,) = self.note("See Il. 1.1-5.")["blocks"]
            return next(r["to"] for r in b["in"] if "to" in r)
        self.assertEqual(link(), {"k": "text", "t": ILIAD, "part": "1.1-1.5", "no": True})
        self.phone.catalogue._rows["grc"] = [{"urn": ILIAD, "author": "Homer", "title": "Iliad"}]
        self.assertNotIn("no", link())                  # (it can be got)
        self.assertNotIn("here", link())

    def test_what_links_to_it(self):
        self.write("a.md", "one\nsee [[x]] there")
        self.write("g.canvas", drawn(Node("n", NOTE, 0, 0, 100, 50, "x.md"))[0])
        its = self.note("x")["back"]
        self.assertEqual([(b["path"], b["line"], b["number"]) for b in its], [("a.md", "see x there", 1), ("g.canvas", "", -1)])

    def test_ticking(self):
        its = self.write("x.md", "do\n- [ ] this\n- [x] that")
        its = self.ask("note_tick", path=its, line=1)
        self.assertEqual([b.get("mark") for b in its["blocks"]], [None, "☑", "☑"])
        self.assertEqual(self.text("x.md"), "do\n- [x] this\n- [x] that")

    def test_one_that_s_gone(self):
        with self.assertRaisesRegex(RuntimeError, "isn’t here any more"):
            self.ask("note", path="nobody.md")


class WritingTest(Case):
    def test_a_new_one(self):
        path = self.ask("note_make", folder="Homer", name="Iliad")
        self.assertEqual(path, "Homer/Iliad.md")
        self.assertEqual(self.ask("note_make", folder="Homer", name="Iliad"), "Homer/Iliad 2.md")
        self.assertEqual(self.ask("note_text", path=path), {"name": "Iliad", "text": "", "sound": True})
        self.assertEqual(self.ask("note_save", path=path, text="μῆνιν ἄειδε"), {"other": ""})
        self.assertEqual(self.text(path), "μῆνιν ἄειδε")
        self.assertEqual([x["path"] for x in self.ask("find_notes", text="αειδε")], [path])
        with self.assertRaisesRegex(Exception, "can't have"):
            self.ask("note_make", name="a/b")

    def test_somebody_else_wrote_in_it_meanwhile(self):
        path = self.write("x.md", "one")
        self.ask("note_text", path=path)
        self.write("x.md", "two, from the computer")
        its = self.ask("note_save", path=path, text="mine")
        self.assertRegex(its["other"], r"^x \(changed elsewhere ")
        self.assertEqual((self.text("x.md"), self.text(its["other"] + ".md")), ("mine", "two, from the computer"))
        self.assertEqual(self.ask("note_save", path=path, text="mine, longer"), {"other": ""})

    def test_nothing_is_saved_if_nothing_was_changed(self):
        path = self.write("x.md", "one")
        self.ask("note_text", path=path)
        self.ask("note_save", path=path, text="one")
        self.assertFalse(self.phone.notes.touched)

    def test_another_name_and_another_folder(self):
        self.write("a.md", "[[old]] and [[old|said so]]")
        self.write("g.canvas", drawn(Node("n", NOTE, 0, 0, 100, 50, "old.md"))[0])
        self.write("old.md", "")
        its = self.ask("note_rename", path="old.md", name="new")
        self.assertEqual(its, {"path": "new.md", "changed": 2, "failed": 0})
        self.assertEqual(self.text("a.md"), "[[new]] and [[new|said so]]")
        self.assertEqual(self.ask("folder_make", folder="", name="Homer"), "Homer")
        self.assertEqual(self.ask("note_folders"), ["Homer"])
        self.assertEqual(self.ask("note_move", path="new.md", folder="Homer")["path"], "Homer/new.md")
        self.assertEqual([b["path"] for b in self.ask("note", path="Homer/new.md")["back"]], ["a.md", "g.canvas"])
        with self.assertRaisesRegex(RuntimeError, "already something called"):
            self.write("Homer/x.md", "")
            self.ask("note_rename", path="Homer/x.md", name="new")

    def test_the_trash(self):
        self.write("a.md", "one")
        its = self.ask("note_delete", path="a.md")
        self.assertEqual((self.ask("notes_in")["inside"], self.ask("notes_in")["trash"]), ([], 1))
        self.assertEqual([(x["id"], x["name"]) for x in self.ask("note_trash")], [(its, "a")])
        self.assertEqual(self.ask("note_restore", id=its), "a.md")
        self.assertEqual([x["name"] for x in self.ask("notes_in")["inside"]], ["a"])
        self.ask("note_delete", path="a.md")
        self.ask("empty_notes_trash")
        self.assertEqual(self.ask("note_trash"), [])

    def test_a_link_to_a_note_that_isn_t_there(self):
        self.write("Homer/a.md", "[[Nobody]] [[Greek/Verbs]]")
        self.assertEqual(self.ask("note_missing", target="Nobody", at="Homer/a.md"), "Homer/Nobody.md")
        self.assertEqual(self.ask("note_missing", target="Greek/Verbs", at="Homer/a.md"), "Greek/Verbs.md")

    def test_while_writing(self):
        self.assertEqual([self.ask("note_line", line=x) for x in ("- one", "3. three", "- [x] done", "text", "- ", "> said")],
                         ["- ", "4. ", "- [ ] ", "", None, "> "])
        for name in ("Homer/Iliad.md", "Iliad.md", "The Iliad.md", "Odyssey.md"):
            self.write(name, "")
        self.ask("notes_in")
        its = self.ask("note_links", typed="ili", at="x.md")
        self.assertEqual([(x["name"], x["write"]) for x in its],
                         [("Iliad", "Homer/Iliad"), ("Iliad", "Iliad"), ("The Iliad", "The Iliad")])

    def test_marks_put_on_and_taken_off(self):
        def its(how, text, a, b):
            got = self.ask("note_format", text=text, a=a, b=b, how=how)
            return got["text"], got["text"][got["a"]:got["b"]]
        self.assertEqual(its("bold", "one two", 4, 7), ("one **two**", "two"))
        self.assertEqual(its("bold", "one **two**", 6, 9), ("one two", "two"))
        self.assertEqual(its("tasks", "one\ntwo", 0, 7), ("- [ ] one\n- [ ] two", "- [ ] one\n- [ ] two"))
        self.assertEqual(its("list", "- one", 5, 5), ("one", ""))
        self.assertEqual(self.ask("note_format", text="Title", a=2, b=2, how="heading"), {"text": "# Title", "a": 4, "b": 4})

    def test_a_word_of_it(self):
        self.assertEqual(self.ask("word_in_note", form="μῆνιν"),
                         {"form": "μῆνιν", "lang": "grc", "heads": [{"head": "μῆνιν", "gloss": ""}]})


class CopyTest(Case):
    """All of them in a zip, and back."""

    def zipped(self) -> str:
        its = self.ask("notes_copy")
        self.assertRegex(its["name"], r"^Scriptorium notes \d{4}-\d\d-\d\d\.zip$")
        return os.path.join(self.phone.folder, its["path"])

    def opened(self, path: str) -> dict:
        shutil.copy(path, os.path.join(self.phone.folder, "came-notes.zip"))
        return self.ask("notes_bring")

    def test_there_and_back(self):
        self.write("Homer/Iliad.md", "μῆνιν")
        text, ink = drawn(Node("a", TEXT, 0, 0, 10, 10, "x"), strokes=[Stroke("s", 1, 1, (0, 0, 2, 10, 0, 2))])
        self.write("Map.canvas", text)
        self.write("Map.ink", ink)
        self.write("Pictures/p.png", "png")
        self.ask("note_make", name="gone")
        self.ask("note_delete", path="gone.md")
        path = self.zipped()
        self.assertEqual(self.opened(path), {"new": 0, "same": 3})
        self.write("Homer/Iliad.md", "something else")
        self.write("Map.ink", "")
        self.assertEqual(self.opened(path), {"new": 2, "same": 1})
        its = ("Homer/Iliad.md", "Homer/Iliad 2.md", "Map.canvas", "Map 2.canvas", "Map 2.ink")
        self.assertEqual([self.text(p) for p in its], ["something else", "μῆνιν", text, text, ink])
        self.assertIn("Homer/Iliad 2.md", [x["path"] for x in self.ask("find_notes", text="μηνιν")])

    def test_what_isn_t_one(self):
        path = os.path.join(self.dir, "its.zip")
        with open(path, "wb") as f:
            f.write(b"hello")
        with self.assertRaisesRegex(RuntimeError, "isn’t a zip"):
            self.opened(path)
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("run.exe", "x")
        with self.assertRaisesRegex(RuntimeError, "no notes"):
            self.opened(path)

    def test_nothing_goes_anywhere_else(self):
        path = os.path.join(self.dir, "its.zip")
        with zipfile.ZipFile(path, "w") as z:
            for name in ("../up.md", "/abs.md", "C:/c.md", "a/../../b.md", ".obsidian/x.md", "notes\\\\..\\\\y.md", "good.md",
                         "run.bat", " z.md"):
                z.writestr(name, "x")
        before = {os.path.join(d, f) for d, _, fs in os.walk(self.dir) for f in fs}
        self.assertEqual(self.opened(path), {"new": 1, "same": 0})
        news = {os.path.join(d, f) for d, _, fs in os.walk(self.dir) for f in fs} - before
        self.assertEqual({os.path.relpath(p, self.phone.folder) for p in news} - {"notes.db"}, {os.path.join("notes", "good.md")})

    def test_the_folder_itself_zipped(self):
        path = os.path.join(self.dir, "its.zip")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("notes/a.md", "x")
            z.writestr("notes/Homer/b.md", "y")
        self.assertEqual(self.opened(path), {"new": 2, "same": 0})
        self.assertEqual([x["name"] for x in self.ask("notes_in")["inside"]], ["Homer", "a"])


class GraphTest(Case):
    def graph(self, *nodes: Node, path: str = "g.canvas", **more) -> dict:
        its, ink = drawn(*nodes, **more)
        self.write(path, its)
        if ink:
            self.phone.notes.book.write(path[:-7] + ".ink", ink.encode())
        return self.ask("graph", path=path)

    def there(self, path: str = "g.canvas") -> Graph:
        """It as its file has it now."""
        its = graph.read(self.text(path))
        ink = self.phone.notes.book.read_ink(path)
        if ink is not None:
            its.read_ink(ink.text)
        return its

    def test_what_s_on_it(self):
        self.write("Homer.md", "# Homer\n" + "A long line of a note. " * 30 + "\n\nand another" * 40)
        self.write("p.png", "")
        self.write("small.canvas", drawn(Node("p", TEXT, 0, 0, 10, 10), Node("q", TEXT, 50, 0, 10, 20),
                                         edges=[Edge("e", "p", "q")])[0])
        its = self.graph(
            Node("n", NOTE, 0, 0, 400, 320, "Homer.md"), Node("gone", NOTE, 500, 0, 400, 320, "Nobody.md", color="2"),
            Node("t", TEXT, 0, 400, 260, 60, "Question\n\n---\n\nanswer", cover=True),
            Node("h", "heading", 0, -90, 420, 60, "Epic"),
            Node("f", FRAME, -20, -120, 1000, 800, "Frame"), Node("a", APP, 0, 900, 300, 200, "**λόγος** word", title="An entry",
                                                                  of={"kind": "entry", "id": 5}),
            Node("p", "file", 500, 900, 300, 200, "p.png"), Node("s", "file", 900, 900, 300, 200, "small.canvas"),
            Node("w", "web", 0, 1200, 280, 76, "https://x.org/a"), Node("k", "pad", 400, 1200, 280, 76, "ruled"),
            edges=[Edge("e1", "n", "t", label="asks", line="dashed", color="4"), Edge("e2", "t", "a", a_word=("Question", 0))],
            strokes=[Stroke("s1", 5, 6, (0, 0, 2, 10, 0, 2, 20, 5, 1.5)),
                     Stroke("s2", 1, 1, (0, 0, 2, 10, 0, 2), pad="k", nib="broad")])
        by = {n["id"]: n for n in its["nodes"]}
        self.assertEqual({i: n["kind"] for i, n in by.items()}, {
            "n": "note", "gone": "note", "t": "text", "h": "heading", "f": "frame", "a": "app", "p": "picture", "s": "graph",
            "w": "web", "k": "pad"})
        self.assertEqual((by["n"]["title"], by["n"]["path"], by["n"]["more"]), ("Homer", "Homer.md", True))
        self.assertLess(len(by["n"]["blocks"]), 20)     # (no more of a long note than there's room for)
        self.assertEqual((by["gone"]["gone"], by["gone"]["color"], by["gone"]["title"]), (True, "2", "Nobody"))
        self.assertEqual((by["t"]["covered"], [self.words(b["in"]) for b in by["t"]["blocks"]]), (True, ["Question"]))
        self.assertEqual((by["a"]["title"], self.words(by["a"]["blocks"][0]["in"])), ("An entry", "λόγος word"))
        self.assertEqual((by["p"]["path"], by["s"]["round"], len(by["s"]["boxes"]), len(by["s"]["between"])),
                         ("notes/p.png", [0, 0, 60, 20], 2, 1))
        e1, e2 = its["lines"]
        self.assertEqual((e1["label"], e1["dash"], e1["color"], e1["arrows"], len(e1["curve"])),
                         ("asks", "dashed", "4", [False, True], 8))
        self.assertEqual((e1["curve"][:2], e1["curve"][6:]), ([200, 320], [130, 400]))
        self.assertEqual(e2["words"], [["Question", 0], []])
        self.assertEqual([(s["id"], s["pad"], s["way"][0], "ends" in s, "edge" in s) for s in its["ink"]],
                         [("s1", "", "M", True, False), ("s2", "k", "M", False, True)])

    def test_what_can_t_be_read(self):
        self.write("g.canvas", "{not a graph")
        self.assertIn("isn't a graph", self.ask("graph", path="g.canvas")["trouble"])
        with self.assertRaisesRegex(RuntimeError, "isn’t here"):
            self.ask("graph", path="other.canvas")

    def test_a_line_from_a_word(self):
        self.graph(Node("a", TEXT, 0, 0, 200, 60, "one two"), Node("b", TEXT, 0, 300, 200, 60, "three"),
                   edges=[Edge("e", "a", "b", a_word=("two", 0))])
        (line,) = self.ask("graph_words", places={"e": [[50, 20, 80, 40], None]})
        self.assertEqual((line["curve"][:2], line["curve"][6:]), ([65, 40], [100, 300]))
        (line,) = self.ask("graph_follow", id="a", by=[10, 5])
        self.assertEqual(line["curve"][:2], [75, 45])
        its = self.ask("graph_move", id="a", by=[10.2, 5])
        self.assertEqual(its["lines"][0]["curve"][:2], [75, 45])

    def test_putting_things_on_it(self):
        self.graph(Node("a", TEXT, 0, 0, 260, 60, "one"))
        its = self.ask("graph_add", kind="text", near=[130, 30], text="**two**", size=[260, 40])
        new = its["new"]
        self.assertEqual([n["id"] for n in its["nodes"]], [new])
        now = self.there().nodes
        self.assertFalse(touches(now["a"].box, now[new].box))
        self.assertEqual((now[new].text, now[new].kind, now[new].h, its["undo"]), ("**two**", "text", 40, True))
        self.write("Homer.md", "x")
        note = self.ask("graph_add", kind="note", near=[0, 0], text="Homer.md")["new"]
        line = self.ask("graph_connect", a=new, b=note)
        self.assertEqual([(e.a, e.b, e.b_arrow) for e in self.there().edges.values()], [(new, note, True)])
        self.assertEqual(self.ask("graph_connect", a=new, b=note)["new"], line["new"])          # (there's no second one)
        self.assertEqual(self.ask("graph_write", id=line["new"], text="about")["lines"][0]["label"], "about")
        its = self.ask("graph_write", id=new, text="three", high=90)
        self.assertEqual((its["nodes"][0]["h"], self.words(its["nodes"][0]["blocks"][0]["in"]), [x["id"] for x in its["lines"]]),
                         (90, "three", [line["new"]]))
        its = self.ask("graph_delete", id=note)
        self.assertEqual((set(its["gone"]), self.text("Homer.md")), ({note, line["new"]}, "x"))
        its = self.ask("graph_undo")
        self.assertEqual(([n["id"] for n in its["nodes"]], [x["id"] for x in its["lines"]]), ([note], [line["new"]]))
        self.assertEqual(set(self.there().nodes), {"a", new, note})

    def test_a_frame_goes_with_what_s_in_it(self):
        self.graph(Node("f", FRAME, 0, 0, 400, 300, "F"), Node("a", TEXT, 10, 10, 100, 40, "in it"),
                   Node("b", TEXT, 500, 10, 100, 40, "out"),
                   strokes=[Stroke("s", 50, 100, (0, 0, 2, 10, 0, 2)), Stroke("t", 550, 100, (0, 0, 2, 10, 0, 2))])
        self.assertEqual(self.ask("graph_carried", id="f"), ["a", "f", "s"])
        its = self.ask("graph_move", id="f", by=[100, 0])
        now = self.there()
        self.assertEqual([now.nodes[i].x for i in "fab"] + [now.strokes[i].x for i in "st"], [100, 110, 500, 150, 550])
        self.assertEqual([s["x"] for s in its["ink"]], [150, 550])
        self.assertEqual([s["x"] for s in self.ask("graph_undo")["ink"]], [50, 550])

    def test_the_file_is_otherwise_as_it_was(self):
        """What the phone doesn't know, and what other programs wrote, stays."""
        its = json.dumps({"nodes": [
            {"id": "a", "type": "text", "x": 0, "y": 0, "width": 100, "height": 50, "text": "a", "theirs": 1},
            {"id": "b", "type": "text", "x": 300, "y": 0, "width": 100, "height": 50, "text": "b"},
            {"id": "z", "type": "hologram", "x": 5}],
            "edges": [{"id": "e", "fromNode": "a", "toNode": "b", "fromSide": "top", "toSide": "top"}], "views": [1]})
        self.write("g.canvas", its)
        self.ask("graph", path="g.canvas")
        self.ask("graph_add", kind="text", near=[0, 500], text="c", size=[100, 40])
        now = json.loads(self.text("g.canvas"))
        self.assertEqual((now["views"], now["nodes"][0]["theirs"], now["nodes"][-1]["type"]), ([1], 1, "hologram"))
        self.assertEqual((now["edges"][0]["fromSide"], now["edges"][0]["toSide"]), ("top", "top"))

    def test_changed_elsewhere_meanwhile(self):
        self.graph(Node("a", TEXT, 0, 0, 100, 50, "a"))
        self.write("g.canvas", drawn(Node("b", TEXT, 0, 0, 100, 50, "from the computer"))[0])
        self.ask("graph_add", kind="text", near=[0, 500], text="mine", size=[100, 40])
        other = next(e.path for e in self.phone.notes.book.walk() if "elsewhere" in e.path)
        self.assertEqual([n.text for n in self.there(other).nodes.values()], ["from the computer"])
        self.assertEqual([n.text for n in self.there().nodes.values()], ["a", "mine"])

    def test_a_note_on_a_graph(self):
        self.write("Homer.md", "x")
        its = self.ask("note_on_graph", path="Homer.md")
        self.assertEqual(its, {"path": "Untitled graph.canvas", "name": "Untitled graph", "had": False})
        self.assertTrue(self.ask("note_on_graph", path="Homer.md", graph=its["path"])["had"])
        self.write("Vergil.md", "y")
        self.ask("note_on_graph", path="Vergil.md", graph=its["path"])
        a, b = self.there(its["path"]).nodes.values()
        self.assertEqual((a.text, b.text, touches(a.box, b.box)), ("Homer.md", "Vergil.md", False))


class InStepTest(Case):
    """The phone and a computer."""
    bring, take = Together.bring, Together.take

    def both(self):
        """A file there and one back."""
        self.desk.sync_notes()
        self.bring()
        its = self.ask("step_round" if self.ask("step_state")["on"] else "step_begin")
        self.take()
        self.desk.sync_notes()
        return its

    def test_a_note_written_on_the_phone_is_on_the_computer_s_graph(self):
        """What the stage is for."""
        self.desk.write("Epic.canvas", drawn(Node("a", TEXT, 0, 0, 260, 60, "Epic poets"))[0])
        self.desk.write("Homer/Iliad.md", "from the desk")
        self.desk.sync_notes()
        self.bring()
        its = self.ask("step_look")
        self.assertEqual((its["here"]["papers"], its["others"][0]["counts"]["papers"], its["together"]["papers"]), (0, 2, 2))
        self.assertEqual(self.ask("step_begin")["notes"], ["Epic.canvas", "Homer", "Homer/Iliad.md"])
        self.ask("step_round")
        self.assertFalse(self.ask("step_state")["changed"])
        path = self.ask("note_make", name="Vergil")
        self.ask("note_text", path=path)
        self.ask("note_save", path=path, text="arma virumque")
        self.ask("note_on_graph", path=path, graph="Epic.canvas")
        self.assertTrue(self.ask("step_state")["changed"])
        self.take()
        self.desk.sync_notes()
        there = self.desk.notes_there()
        self.assertEqual(there["Vergil.md"], "arma virumque")
        self.assertEqual([n.text for n in graph.read(there["Epic.canvas"]).nodes.values()], ["Epic poets", "Vergil.md"])
        self.desk.write("Vergil.md", "arma virumque cano")
        self.assertEqual(self.both()["notes"], ["Vergil.md"])
        self.assertEqual(self.text("Vergil.md"), "arma virumque cano")

    def test_changed_on_both(self):
        self.desk.write("x.md", "one")
        self.both()
        self.desk.write("x.md", "at the desk")
        self.ask("note_text", path="x.md")
        self.ask("note_save", path="x.md", text="on the phone")
        (its,) = self.both()["twice"]
        self.assertEqual({self.text(p) for p in its[:2]}, {"at the desk", "on the phone"})
        self.assertEqual(self.desk.notes_there(), {p: self.text(p) for p in its[:2]})

    def test_changed_before_the_app_was_closed(self):
        self.ask("note_make", name="a")
        self.ask("step_begin")
        self.assertFalse(self.ask("step_state")["changed"])
        self.ask("note_make", name="b")
        self.phone.together._looked = self.phone.notes.touched = False              # (as after a new start)
        self.assertTrue(self.ask("step_state")["changed"])
        self.ask("step_round")
        self.assertFalse(self.ask("step_state")["changed"])

    def test_written_while_the_round_goes_on(self):
        self.ask("note_make", name="a")
        self.ask("step_begin")
        path, wrote = self.ask("note_make", name="b"), []

        def between():
            if not wrote and self.phone.notes.touched is False:
                wrote.append(json.loads(self.phone.ask("note_save", json.dumps({"path": path, "text": "meanwhile"}))))
        self.ask("step_round", between=between)
        self.assertTrue(wrote and self.ask("step_state")["changed"])


del Together
if __name__ == "__main__":
    unittest.main()
