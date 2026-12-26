"""A stand-in for Dropbox, as far as phone/dropbox.js asks it for something: the files are in a folder here, which a made-up
computer (tests/computers.py) can keep in step with, as with one that Dropbox's own program keeps the same. Every file of
tests has its own.

What it answers follows Dropbox's documentation for its HTTP API: signing in with a code and a proof (PKCE), keys that last
for a while, listing with a cursor, and many files at once. `failing` has it refuse things, as a phone meets them."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import shutil
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

BLOCK = 4 * 2 ** 20
LASTS = 14400                                           # seconds that a key does


def content_hash(data: bytes) -> str:
    """Dropbox's checksum of a file: of the checksums of its blocks."""
    return hashlib.sha256(b"".join(hashlib.sha256(data[i:i + BLOCK]).digest() for i in range(0, len(data), BLOCK))).hexdigest()


class No(Exception):
    """An answer that isn't what was asked for: its number, and what it says."""

    def __init__(self, status: int, said: dict | None = None, **headers: str):
        super().__init__(status)
        self.status, self.said, self.headers = status, said or {}, headers


class Dropbox:
    """One person's Dropbox, and what the app may see of it."""

    def __init__(self, folder: str, key: str = "test"):
        self.folder, self.key, self.lock = folder, key, threading.RLock()
        os.makedirs(folder, exist_ok=True)
        self.codes: dict[str, dict] = {}                # those somebody was given, and what was asked for with them
        self.long: set[str] = set()                     # the keys that last,
        self.short: dict[str, tuple[str, float]] = {}   # and those that don't: of which of them, and till when
        self.seen: dict[str, dict[str, str]] = {}       # what there was at each cursor: {a file: its checksum}
        self.sessions: dict[str, bytes] = {}
        # {"what": the end of an address, "after": how many to let through first, "times", "status" (0: the connection's lost),
        #  "said", "late": it's done, but nobody hears of it}
        self.failing: list[dict] = []
        self.asked: list[str] = []                      # what was asked for, in order

    # ------------------------------------------------------------ signing in
    def authorize(self, its: dict[str, str]) -> tuple[str, str]:
        """Somebody says yes on Dropbox's page: where they go then, or the code they're shown."""
        assert its["client_id"] == self.key and its["response_type"] == "code" and its["token_access_type"] == "offline"
        assert its["code_challenge_method"] == "S256"
        code = secrets.token_urlsafe(20)
        self.codes[code] = its
        back = its.get("redirect_uri", "")
        return f"{back}?{urllib.parse.urlencode({'code': code, 'state': its['state']})}" if back else "", code

    def token(self, its: dict[str, str]) -> dict:
        """A key for a code, or for the key that lasts."""
        if its.get("client_id") != self.key:
            raise No(400, {"error": "invalid_client"})
        if its["grant_type"] == "authorization_code":
            was = self.codes.pop(its["code"], None)
            proof = base64.urlsafe_b64encode(hashlib.sha256(its["code_verifier"].encode()).digest()).decode().rstrip("=")
            if was is None or proof != was["code_challenge"] or its.get("redirect_uri", "") != was.get("redirect_uri", ""):
                raise No(400, {"error": "invalid_grant"})
            long = secrets.token_urlsafe(20)
            self.long.add(long)
        elif (long := its["refresh_token"]) not in self.long:
            raise No(400, {"error": "invalid_grant"})
        short = secrets.token_urlsafe(20)
        self.short[short] = long, time.time() + LASTS
        return {"access_token": short, "expires_in": LASTS, "token_type": "bearer",
                **({"refresh_token": long} if its["grant_type"] == "authorization_code" else {})}

    # ------------------------------------------------------------ the files
    def files(self) -> dict[str, str]:
        """What there is now: {"/Scriptorium in step/…": its checksum}."""
        out = {}
        for folder, _, names in os.walk(self.folder):
            for name in names:
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    out["/" + os.path.relpath(path, self.folder).replace(os.sep, "/")] = content_hash(f.read())
        return out

    def _path(self, path: str) -> str:
        if not path.startswith("/") or ".." in path:
            raise No(409, {"error_summary": "path/malformed_path/."})
        return os.path.join(self.folder, *path[1:].split("/"))

    def _entry(self, path: str, its_hash: str) -> dict:
        return {".tag": "file", "name": path.rpartition("/")[2], "path_lower": path.lower(), "path_display": path,
                "content_hash": its_hash, "size": os.path.getsize(self._path(path))}

    def _listed(self, was: dict[str, str]) -> dict:
        now, cursor = self.files(), secrets.token_urlsafe(12)
        self.seen[cursor] = now
        gone = [{".tag": "deleted", "name": p.rpartition("/")[2], "path_lower": p.lower(), "path_display": p}
                for p in was if p not in now]
        news = [self._entry(p, h) for p, h in now.items() if was.get(p) != h]
        return {"entries": gone + news, "cursor": cursor, "has_more": False}

    def _put(self, commit: dict, data: bytes) -> dict:
        path = self._path(commit["path"])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return self._entry(commit["path"], content_hash(data))

    def _delete(self, path: str):
        its = self._path(path)
        if os.path.isdir(its):
            shutil.rmtree(its)
        elif os.path.exists(its):
            os.remove(its)

    def ask(self, what: str, key: str, arg, body: bytes = b"") -> dict | bytes | None:
        """One thing that the app asks."""
        with self.lock:
            self.asked.append(what)
            for its in self.failing:
                if what.endswith(its["what"]) and its.get("times", 1) > 0:
                    if its.get("after", 0) > 0:
                        its["after"] -= 1
                        continue
                    its["times"] = its.get("times", 1) - 1
                    if its.get("late"):
                        self._do(what, key, arg, body)
                    raise No(its["status"], {"error_summary": its.get("said", "")}, **its.get("headers", {}))
            return self._do(what, key, arg, body)

    def _do(self, what: str, key: str, arg, body: bytes) -> dict | bytes | None:
        long, till = self.short.get(key, ("", 0))
        if long not in self.long or till < time.time():
            raise No(401, {"error_summary": "expired_access_token/"})
        if what == "auth/token/revoke":
            self.long.discard(long)
            return None
        if what == "files/list_folder":
            return self._listed({})
        if what == "files/list_folder/continue":
            if arg["cursor"] not in self.seen:
                raise No(409, {"error_summary": "reset/"})
            return self._listed(self.seen[arg["cursor"]])
        if what == "files/download":
            path = self._path(arg["path"])
            if not os.path.isfile(path):
                raise No(409, {"error_summary": "path/not_found/."})
            with open(path, "rb") as f:
                return f.read()
        if what == "files/upload":
            return self._put(arg, body)
        if what == "files/upload_session/start":
            its = secrets.token_urlsafe(12)
            self.sessions[its] = body
            return {"session_id": its}
        if what == "files/upload_session/finish_batch_v2":
            out = []
            for x in arg["entries"]:
                data = self.sessions.pop(x["cursor"]["session_id"])
                assert x["cursor"]["offset"] == len(data)
                out.append({**self._put(x["commit"], data), ".tag": "success"})
            return {"entries": out}
        if what == "files/delete_batch":
            for x in arg["entries"]:
                self._delete(x["path"])
            return {".tag": "async_job_id", "async_job_id": "1"}
        raise No(400, {"error_summary": f"no such thing: {what}"})


class Beside:
    """Dropbox, and a computer that keeps in step through it, for the server of the browser's tests: what's asked of /dropbox/…,
    and of /desk, where a test says what somebody does on the computer."""

    def __init__(self, folder: str):
        os.makedirs(folder, exist_ok=True)
        self.dropbox = Dropbox(os.path.join(folder, "dropbox"))
        self.folder, self._desk = folder, None
        self._one = ThreadPoolExecutor(1)               # (a file of cards is used from one thread)

    def get(self, path: str, its: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        """The page where somebody signs in. They always say yes."""
        if path != "www/oauth2/authorize":
            return 404, {}, b""
        to, code = self.dropbox.authorize(its)
        return (302, {"Location": to}, b"") if to else (200, {"Content-Type": "text/html"}, f"<p id=code>{code}</p>".encode())

    def post(self, path: str, headers, body: bytes) -> tuple[int, dict[str, str], bytes]:
        """Anything else."""
        _, _, what = path.partition("/")
        try:
            if what == "oauth2/token":
                got = self.dropbox.token(dict(urllib.parse.parse_qsl(body.decode())))
            else:
                arg = headers.get("Dropbox-API-Arg")
                arg = json.loads(arg) if arg else json.loads(body) if body else None
                key = headers.get("Authorization", "").removeprefix("Bearer ")
                got = self.dropbox.ask(what.removeprefix("2/"), key, arg, body)
        except No as e:
            return e.status, e.headers, json.dumps(e.said).encode()
        return (200, {}, got) if isinstance(got, bytes) else (200, {"Content-Type": "application/json"}, json.dumps(got).encode())

    # ------------------------------------------------------------ the computer
    def desk(self, its: dict):
        """Something is done on the computer, or with Dropbox itself: what came of it."""
        return self._one.submit(lambda: getattr(self, f"_{its.pop('does')}")(**its)).result()

    @property
    def _its(self):
        from tests.computers import Desk
        if self._desk is None:
            self._desk = Desk(self.folder, "Desk")
        return self._desk

    def _card(self, front: str, back: str, deck: str = "Greek"):
        self._its.card(front, back, deck)

    def _change(self, front: str, back: str):
        store = self._its.store
        its = store.q("SELECT id, deck FROM cards WHERE front = ?", (front,)).fetchone()
        store.update_text(its["id"], front, back, its["deck"])

    def _delete(self, front: str):
        store = self._its.store
        store.delete([r[0] for r in store.q("SELECT id FROM cards WHERE front = ?", (front,)).fetchall()])

    def _round(self):
        done = self._its.sync() if self._its.step.on else self._its.turn_on(self.dropbox.folder)
        self._its.sync_notes()
        return {"changed": sorted(done.changed), "waiting": done.waiting, "others": [c.name for c in done.others]}

    def _write(self, path: str, text: str):
        """A note is written, or a graph's file."""
        self._its.write(path, text)

    def _notes(self) -> dict[str, str]:
        return self._its.notes_there()

    def _cards(self):
        return [list(r) for r in self._its.store.q("SELECT front, back, deck, reps FROM cards ORDER BY front, back")]

    def _file(self):
        """What this computer has, as a file for the phone."""
        from scriptorium.core import sync_file
        self._round()
        to, step = os.path.join(self.folder, "for the phone.zip"), self._its.step
        sync_file.pack(step.folder, step.me[0], to)
        with open(to, "rb") as f:
            return base64.b64encode(f.read()).decode()

    def _open(self, data: str):
        """A file from the phone is opened."""
        from scriptorium.core import sync_file
        path, step = os.path.join(self.folder, "from the phone.zip"), self._its.step
        with open(path, "wb") as f:
            f.write(base64.b64decode(data))
        return [c.name for c in sync_file.unpack(path, step.folder, step.me[0])]

    def _hide(self, part: str = "pieces"):
        """Dropbox's program hasn't sent all of the computer's part yet."""
        its = next(os.path.join(d, part) for d, _, _ in os.walk(self.dropbox.folder) if os.path.basename(d).startswith("Desk-"))
        shutil.move(its, os.path.join(self.folder, "hidden"))
        self._hidden = its

    def _show(self):
        shutil.rmtree(self._hidden, ignore_errors=True)
        shutil.move(os.path.join(self.folder, "hidden"), self._hidden)

    def _fail(self, **its):
        self.dropbox.failing.append(its)

    def _put(self, files: dict[str, str | None]):
        """What there is in Dropbox: {a path: what's in it, or None to take it away}."""
        for path, data in files.items():
            if data is None:
                self.dropbox._delete(path)
            else:
                self.dropbox._put({"path": path}, base64.b64decode(data))

    def _read(self) -> dict[str, str]:
        """Everything that's in Dropbox: {a path: what's in it}."""
        out = {}
        for path in self.dropbox.files():
            with open(self.dropbox._path(path), "rb") as f:
                out[path] = base64.b64encode(f.read()).decode()
        return out

    def _mend(self):
        """Nothing fails any more."""
        self.dropbox.failing.clear()

    def _forget(self):
        """The person takes the app's key back, in Dropbox's settings."""
        self.dropbox.long.clear()

    def _asked(self):
        out, self.dropbox.asked = self.dropbox.asked, []
        return out

    def _files(self):
        return sorted(self.dropbox.files())
