"""Run the tests in a browser, where the phone app will run the core: Python there is Pyodide, with no threads, no other programs
and no windows.

    python -m tests.in_browser                      every file of tests, in an Edge or Chrome that isn't seen
    python -m tests.in_browser search sentences     tests/test_search.py and tests/test_sentences.py
    python -m tests.in_browser --at-once 2 -v       two at a time (four, otherwise); -v says why tests are skipped
    python -m tests.in_browser --stored             with the files they make in the browser's storage, as the phone app has them
    python -m tests.in_browser files                tests/in_browser/test_files.js: the phone app's own tests, in JavaScript

It needs a browser and the internet (Pyodide comes from jsdelivr.net), and installs nothing. Each file has a Python of its own,
so one that crashes doesn't take the others with it. What needs a window is skipped: tkinter is a stand-in there (window.py)."""
from __future__ import annotations

import argparse
import http.server
import io
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import zipfile

from tests.in_browser.dropbox import Beside

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/"
LONGEST = 240                                               # seconds that one file may take
FOLDERS = ("scriptorium", "tests", "resources", "maintenance", "packaging", "docs", "website", "android", ".github")
NOT_THESE = ("__pycache__", "dist", "build", ".venv", ".gradle", "api", "_site")
# of the website's and the documents' pictures, only that they're there
ONLY_NAMES = (".mp4", ".webp", ".png", ".jpg", ".ico")
OURS = re.compile(r"(?:phone|tests/in_browser)/[\w-]+\.(?:js|html)")         # what the page and its workers may ask for
APP = re.compile(r"app/(?:[\w-]+/)?(?:[\w-]+(?:\.[\w-]+)+)?")                      # and of the phone app
KINDS = {".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm", ".html": "text/html",
         ".css": "text/css", ".json": "application/json", ".png": "image/png", ".webmanifest": "application/manifest+json"}                       # (anything else is bytes)
OF_WINDOWS = ("keys", "keys_page")                          # tests of the keyboard as Windows has it
BROWSERS = {
    "win32": [os.path.join(os.environ.get(where, ""), *path)
              for path in (("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe"))
              for where in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")],
    "darwin": ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
               "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"],
}


def browser(chosen: str = "") -> str:
    """A browser to use: the one chosen, or the first that's here."""
    for path in [chosen] if chosen else BROWSERS.get(sys.platform, []):
        if os.path.exists(path):
            return path
    names = [chosen] if chosen else ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"]
    return next((x for x in map(shutil.which, names) if x), "")


def program() -> bytes:
    """All that the tests read, in one zip file."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for top in FOLDERS:
            for folder, folders, files in os.walk(os.path.join(ROOT, top)):
                folders[:] = [f for f in folders if f not in NOT_THESE]
                for f in files:
                    path = os.path.join(folder, f)
                    name = os.path.relpath(path, ROOT).replace(os.sep, "/")
                    if f.endswith(ONLY_NAMES) and top in ("docs", "website"):
                        z.writestr(name, b"")
                    elif not f.endswith(".pyc"):
                        z.write(path, name)
        for f in os.listdir(ROOT):
            if os.path.isfile(os.path.join(ROOT, f)):
                z.write(os.path.join(ROOT, f), f)
        z.write(os.path.join(ROOT, "phone", "fonts", "OFL.txt"), "phone/fonts/OFL.txt")         # (a page of the docs leads there)
    return out.getvalue()


class Server(http.server.ThreadingHTTPServer):
    """Gives the page its files and the names of the tests, and takes what came of them."""
    daemon_threads = True

    def __init__(self, names: list[str], at_once: int, stored: bool, app: str):
        super().__init__(("127.0.0.1", 0), Handler)
        self.names, self.at_once, self.stored, self.program, self.came = names, at_once, stored, program(), queue.Queue()
        self.app, self.off = app, False                     # the folder with the phone app; whether it can't be reached any more
        self.folder, self.besides, self.lock = tempfile.TemporaryDirectory(ignore_cleanup_errors=True), {}, threading.Lock()

    def beside(self, name: str) -> Beside:
        """The Dropbox of a file of tests, and the computer that uses it too (dropbox.py)."""
        with self.lock:
            if name not in self.besides:
                self.besides[name] = Beside(os.path.join(self.folder.name, name))
            return self.besides[name]


class Handler(http.server.BaseHTTPRequestHandler):
    server: Server

    def _send(self, data: bytes, kind: str = "text/plain"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _beside(self, status: int, headers: dict[str, str], data: bytes):
        """What Dropbox says. 0: nothing, as the connection is lost."""
        if not status:
            self.close_connection = True
            return
        self.send_response(status)
        for name, value in {"Content-Length": str(len(data)), **headers}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path, _, asked = self.path.partition("?")
        path = path.lstrip("/")
        if path.startswith("dropbox/"):
            _, name, what = path.split("/", 2)
            self._beside(*self.server.beside(name).get(what, dict(urllib.parse.parse_qsl(asked))))
        elif path == "app":                             # (as GitHub Pages does with a folder's address)
            self._beside(301, {"Location": f"/app/?{asked}"}, b"")
        elif path == "program.zip":
            self._send(self.server.program, "application/zip")
        elif path == "what.json":
            self._send(json.dumps({"names": self.server.names, "atOnce": self.server.at_once, "pyodide": PYODIDE,
                                   "longest": LONGEST, "stored": self.server.stored}).encode(), "application/json")
        elif OURS.fullmatch(path) and os.path.isfile(os.path.join(ROOT, path)):
            self._file(os.path.join(ROOT, path))
        elif APP.fullmatch(path) and not self.server.off and self.server.app \
                and os.path.isfile(its := os.path.join(self.server.app, path[4:] or "index.html")):
            self._file(its)
        else:
            self.send_error(404)

    def _file(self, path: str):
        with open(path, "rb") as f:
            self._send(f.read(), KINDS.get(os.path.splitext(path)[1], "application/octet-stream"))

    def do_POST(self):
        said = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path.startswith("/dropbox/"):
            _, _, name, what = self.path.split("/", 3)
            self._beside(*self.server.beside(name).post(what, self.headers, said))
            return
        if self.path.startswith("/desk/"):
            self._send(json.dumps(self.server.beside(self.path[6:]).desk(json.loads(said))).encode(), "application/json")
            return
        if self.path == "/off":
            self.server.off = True
        else:
            self.server.came.put(json.loads(said))
        self._send(b"")

    def log_message(self, *_):
        pass


def phone_app(to: str) -> str:
    """The phone app, built with small dictionaries, in a folder."""
    from maintenance.build_phone import build
    from tests import phone_data
    data, out = os.path.join(to, "data"), os.path.join(to, "app")
    os.makedirs(data)
    phone_data.make(data)
    at = {x: f"/dropbox/app/{x}" for x in ("www", "api", "content")}
    build(out, data, dropbox={"key": "test", "name": "Scriptorium", "at": at})
    return out


def tests_named(names: list[str]) -> list[str]:
    """The files of tests with these names; all of them, the longest first, if there are none. Python's are named as modules are,
    and JavaScript's by the file alone."""
    here = os.path.join(ROOT, "tests")
    every = {f[5:-3]: os.path.getsize(os.path.join(here, f)) for f in os.listdir(here)
             if f.startswith("test_") and f.endswith(".py")}
    ours = [f[5:-3] for f in os.listdir(HERE) if f.startswith("test_") and f.endswith(".js")]
    wanted = [n.removeprefix("tests.").removeprefix("test_") for n in names]
    if missing := [n for n in wanted if n not in every and n not in ours]:
        sys.exit(f"There's no tests/test_{missing[0]}.py")
    if sys.version_info[:2] != (3, 14) and "app" in ours:
        print("The phone app is left out: it's built with Python 3.14.")
        ours.remove("app")
        wanted = [n for n in wanted if n != "app"] or wanted and sys.exit(1)
    return [f"test_{n}" if n in ours else f"tests.test_{n}" for n in wanted or [*sorted(every, key=lambda n: -every[n]), *ours]
            if n not in OF_WINDOWS]


def main() -> int:
    ask = argparse.ArgumentParser(prog="python -m tests.in_browser")
    ask.add_argument("names", nargs="*", help="files of tests: search is tests/test_search.py")
    ask.add_argument("--at-once", type=int, default=4, help="how many files at a time")
    ask.add_argument("--stored", action="store_true", help="have the tests' files in the browser's storage")
    ask.add_argument("--browser", default="", help="the browser's program, if it isn't found")
    ask.add_argument("-v", action="store_true", dest="why", help="say why tests were skipped")
    its = ask.parse_args()
    exe, names = browser(its.browser), tests_named(its.names)
    if not exe:
        sys.exit("There's no Edge or Chrome here: say where with --browser")
    began, ran, skipped, bad = time.time(), 0, {}, []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile, \
            tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as made:
        server = Server(names, its.at_once, its.stored, phone_app(made) if "test_app" in names else "")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        page = subprocess.Popen([exe, "--headless=new", f"--user-data-dir={profile}", "--no-first-run",
                                 "--no-default-browser-check", "--disable-sync", "--disable-gpu",
                                 *(["--no-sandbox"] if os.environ.get("CI") else []),
                                 f"http://127.0.0.1:{server.server_port}/tests/in_browser/page.html"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for k in range(len(names)):
                try:
                    r = server.came.get(timeout=LONGEST + 60)
                except queue.Empty:
                    bad.append(("the browser", "it stopped answering"))
                    break
                ran += r["ran"] - len(r["skipped"])
                for _, why in r["skipped"]:
                    skipped[why] = skipped.get(why, 0) + 1
                bad += [(f"{r['name']}: {test}", why) for test, why in r["bad"]]
                left_out, wrong = len(r["skipped"]), f"   {len(r['bad'])} WRONG" if r["bad"] else ""
                name = r["name"].removeprefix("tests.").removeprefix("test_")
                print(f"{k + 1:4}/{len(names)}  {name:26}{r['ran'] - left_out:5} ran{left_out:5} skipped{r['took']:7.1f} s{wrong}", flush=True)
        finally:
            page.terminate()
            page.wait(20)
    for test, why in bad:
        print(f"\n{'=' * 70}\n{test}\n{'-' * 70}\n{why.rstrip()}")
    print(f"\nRan {ran} tests in a browser in {time.time() - began:.0f} s, {sum(skipped.values())} skipped, {len(bad)} wrong")
    if its.why:
        for why, n in sorted(skipped.items(), key=lambda x: -x[1]):
            print(f"{n:6}  {why}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
