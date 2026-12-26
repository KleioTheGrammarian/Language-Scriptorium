"""The Android app's shell (the folder `android`), as far as it can be looked at without Android's tools: that its parts fit
together and fit the page, and that it counts days as it should, if there's a Java here.

Run with:  python -m unittest tests.test_android -v """
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.phone import cards as phone_cards
from tests.here import IN_BROWSER

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, "android", "app", "src", "main")
CODE = os.path.join(MAIN, "java", "org", "languagescriptorium", "app")
A = "{http://schemas.android.com/apk/res/android}"

# Due.java's answers: each line is what it's asked and what it has to say
TRY = """
import java.util.Calendar;
import java.util.TimeZone;

class Try {
    static void same(Object a, Object b) { if (!a.equals(b)) throw new AssertionError(a + " isn't " + b); }

    static long at(String zone, int day, int hour, int minute) {
        Calendar c = Calendar.getInstance(TimeZone.getTimeZone(zone));
        c.clear();
        c.set(2027, Calendar.MARCH, day, hour, minute);
        return c.getTimeInMillis();
    }

    static long next(String zone, String at, long now) {
        Calendar c = Calendar.getInstance(TimeZone.getTimeZone(zone));
        c.setTimeInMillis(now);
        return Due.next(at, c);
    }

    public static void main(String[] args) {
        String told = "1000:4,2000:6,3000:0";
        same(Due.at(told, 999), -1);
        same(Due.at(told, 1000), 4);
        same(Due.at(told, 2999), 6);
        same(Due.at(told, 3000), 0);
        same(Due.at(told, 3000 + 86400), 0);
        same(Due.at(told, 3001 + 86400), -1);
        same(Due.at("", 1000), -1);
        for (String good : new String[] {"00:00", "18:00", "23:59"}) same(Due.isTime(good), true);
        for (String bad : new String[] {"24:00", "7:30", "18:60", "18:00;", "", null}) same(Due.isTime(bad), false);
        for (String[] its : new String[][] {{"09:00", "21:00", "0111110"}, {"21:00", "09:00", "1000001"}, {"12:00", "12:00", "1111111"}}) {
            StringBuilder said = new StringBuilder();
            for (int[] t : new int[][] {{8, 59}, {9, 0}, {11, 59}, {12, 0}, {18, 30}, {20, 59}, {21, 0}}) {
                Calendar c = Calendar.getInstance();
                c.set(2027, Calendar.MARCH, 10, t[0], t[1]);
                said.append(Due.within(its[0], its[1], c) ? 1 : 0);
            }
            same(said.toString(), its[2]);
        }
        String berlin = "Europe/Berlin";
        same(next(berlin, "18:00", at(berlin, 10, 12, 0)), at(berlin, 10, 18, 0));
        same(next(berlin, "18:00", at(berlin, 10, 18, 0)), at(berlin, 11, 18, 0));
        same(next(berlin, "07:05", at(berlin, 31, 23, 0)), at(berlin, 32, 7, 5));
        same(next(berlin, "18:00", at(berlin, 27, 18, 1)), at(berlin, 28, 18, 0));      // (that night the clocks go forward)
        same(at(berlin, 28, 18, 0) - at(berlin, 27, 18, 0), 23 * 3600 * 1000L);
        deck();
        System.out.println("all right");
    }

    static String card(String id, long due) { return String.join("\\u001f", id, "" + due, id + "?", id + "\\n!", "", "15 min", "1 day", "3 days", "2 mo"); }

    static String left(Deck deck, long now) {               // (as they'd come, if each were known)
        StringBuilder out = new StringBuilder();
        Deck its = Deck.of(deck.text());
        for (Deck.Card c; (c = its.next(now)) != null; its.answer(c.id, 7, now, 15)) out.append(c.id);
        return out.toString();
    }

    static String given(Deck deck) {
        StringBuilder out = new StringBuilder();
        for (Deck.Answer a : deck.answers()) out.append(a.n).append(a.before.id).append(a.rating).append('@').append(a.at).append(' ');
        return out.toString().trim();
    }

    static void deck() {
        String three = String.join("\\u001e", card("a", 100), card("b", 100), card("c", 5000));
        Deck deck = Deck.of("");
        same(deck.next(9999) == null, true);
        deck.take(three, 0, 15);
        same(left(deck, 200), "ab");
        same(left(deck, 5000), "abc");
        same(deck.next(200).back + deck.next(200).when[3], "a\\n!2 mo");
        deck.answer("a", 2, 200, 15);                       // forgotten: it's back after a quarter of an hour, behind the others
        same(left(deck, 200), "b");
        same(left(deck, 200 + 900), "ba");
        deck.answer("b", 7, 300, 15);
        same(left(deck, 9999), "ca");
        same(given(deck), "1a2@200 2b7@300");
        same(deck.done(), 1);
        deck = Deck.of(deck.text());                        // (the phone was off)
        same(given(deck) + left(deck, 9999), "1a2@200 2b7@300ca");
        same(deck.undo().id, "b");
        same(left(deck, 200) + given(deck), "b1a2@200");
        same(deck.undo().id, "a");
        same(left(deck, 200) + given(deck), "ab");
        same(deck.undo() == null, true);
        deck.answer("a", 7, 400, 15);
        deck.answer("b", 2, 500, 15);
        same(given(deck), "3a7@400 4b2@500");               // (a number is never given twice)
        deck.take(three, 3, 15);                            // the page knew of the first when it made this, and not of the second
        same(left(deck, 600), "a");
        deck.taken(3);
        same(given(deck), "4b2@500");
        deck.take(card("c", 5000), 4, 15);
        deck.taken(4);
        same(given(deck) + left(deck, 9999), "c");
        deck.answer("gone", 7, 1, 15);
        same(given(deck), "");
        same(Deck.of("something else").next(9999) == null, true);
        deck.take("", 4, 15);
        same(Deck.of(deck.text()).next(9999) == null, true);
    }
}
"""


def read(*path: str) -> str:
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


@unittest.skipIf(IN_BROWSER, "the Android app isn't among what a phone has")
class ShellTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = ET.parse(os.path.join(MAIN, "AndroidManifest.xml")).getroot()
        cls.code = {f[:-5]: read(CODE, f) for f in os.listdir(CODE)}

    def test_its_parts_are_there(self):
        for part in self.manifest.iter():
            name = part.get(A + "name", "")
            if part.tag in ("activity", "receiver", "service") and name.startswith("."):
                self.assertIn(name[1:], self.code)

    def test_whatever_is_named_is_there(self):
        """Every string, colour, picture and layout that the code or another file names."""
        there, res = set(), os.path.join(MAIN, "res")
        named = {(kind, name) for text in self.code.values() for kind, name in re.findall(r"\bR\.(\w+)\.(\w+)", text)}
        files = [os.path.join(d, f) for d, _, fs in os.walk(res) for f in fs]
        for path in [*files, os.path.join(MAIN, "AndroidManifest.xml")]:
            named |= set(re.findall(r'[">]@(\w+)/(\w+)["<]', read(path)))        # (not "@+id/…", nor "@android:…")
        for path in files:
            folder, name = os.path.basename(os.path.dirname(path)).split("-")[0], os.path.basename(path)[:-4]
            if folder == "values":
                there |= {(its.tag, its.get("name")) for its in ET.parse(path).getroot()}
            else:
                ET.parse(path)                          # (that it's sound)
                there |= {("id", name) for name in re.findall(r'"@\+id/(\w+)"', read(path))}
                there.add((folder, name))
        self.assertEqual(named - there, set())
        kinds = "string", "plurals", "color", "drawable"
        self.assertEqual({(kind, name) for kind, name in there if kind in kinds} - named, set(), "nobody uses it")

    def test_it_fits_the_page(self):
        page, app = read("phone", "reminders.js"), read("phone", "app.js")
        package = re.search(r"applicationId = '([\w.]+)'", read("android", "app", "build.gradle"))[1]
        self.assertIn(f"const PACKAGE = '{package}'", page)
        for name, text in self.code.items():
            self.assertTrue(text.startswith(f"package {package};"), name)
        hosts = {d.get(A + "host") for d in self.manifest.iter("data")} - {None}
        self.assertEqual(hosts, set(re.findall(r"(?:link|buttons)\('(\w+)'", page)))
        asked = {name for text in self.code.values() for name in re.findall(r'(?:number|time|getQueryParameter)\((?:its, )?"(\w+)"', text)}
        chosen = set(re.search(r"\(\) => \(\{ (every.+?) \}\)", page)[1].replace(":", "").split()) & asked
        self.assertEqual(asked, chosen | {"on", "at"})
        self.assertEqual(re.search(r"FOUR = \{FORGOT, (\d+), (\d+), (\d+)\}", self.code["Deck"]).groups(), tuple(map(str, phone_cards.FOUR[1:])))
        for name, sign in (("PART", phone_cards.PART), ("CARD", phone_cards.CARD)):
            self.assertIn(f'{name} = "\\u{ord(sign):04x}"', self.code["Deck"])
        go = set(re.findall(r"(\w+): \{ at", re.search(r"const GO = \{(.+)\};", app)[1]))
        asked = {e.get(A + "value") for e in ET.parse(os.path.join(MAIN, "res", "xml", "shortcuts.xml")).iter("extra")}
        asked |= set(re.findall(r"""Launcher\.at\(context, (?:n > 0 \? )?"(\w+)\"""", "".join(self.code.values())))
        self.assertEqual(asked, go)
        self.assertIn('"https://www.languagescriptorium.org/app/"', self.code["Page"])
        self.assertIn("'18:00'", page)
        self.assertIn('TIME = "18:00"', self.code["Reminders"])

    def test_it_asks_for_little(self):
        asked = {p.get(A + "name").rpartition(".")[2] for p in self.manifest.iter("uses-permission")}
        self.assertEqual(asked, {"POST_NOTIFICATIONS", "RECEIVE_BOOT_COMPLETED"})
        links = {d.get(A + "scheme") for d in self.manifest.iter("data")} - {None}
        self.assertEqual(links - {"text/plain"}, {"scriptorium"}, "with https Android would open it when Dropbox comes back to the page")

    def test_its_colours_are_the_program_s(self):
        dark = dict(re.findall(r"--([\w-]+): (#\w{6});", read("phone", "style.css").split(":root[data-theme=light]")[0]))
        its = {c.get("name"): c.text for c in ET.parse(os.path.join(MAIN, "res", "values", "colors.xml")).getroot()}
        self.assertEqual(its, {"background": dark["bg"], "bar": dark["sidebar"], "text": dark["text"], "dim": dark["text-dim"], "button": dark["hover"],
                               "accent": dark["accent"]})

    def test_the_key_stays_out(self):
        text = read("android", "app", "build.gradle")
        self.assertNotRegex(text, r"(?i)password = ['\"]")
        for ending in ("*.jks", "*.keystore"):
            self.assertIn(ending, read("android", ".gitignore"))

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "there's no Java here")
    def test_how_it_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in *((name, self.code[name].partition("\n")[2]) for name in ("Due", "Deck")), ("Try", TRY):
                with open(os.path.join(tmp, name + ".java"), "w", encoding="utf-8") as f:
                    f.write(text)
            subprocess.run([shutil.which("javac"), "-encoding", "UTF-8", "Due.java", "Deck.java", "Try.java"], cwd=tmp, check=True,
                           capture_output=True)
            its = subprocess.run([shutil.which("java"), "-cp", ".", "Try"], cwd=tmp, capture_output=True, text=True)
            self.assertEqual((its.stdout.strip(), its.stderr), ("all right", ""))


if __name__ == "__main__":
    unittest.main()
