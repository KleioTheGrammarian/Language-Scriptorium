"""Fetching files, and saying what's going on: the app shows what's printed here."""
from __future__ import annotations

import hashlib
import os
import urllib.error

from scriptorium import net
from scriptorium.upstream import as_tried


def log(*a):
    """Print a line at once, as the app is waiting to read it."""
    print(*a, flush=True)


def fetch(url: str, first: int | None = None) -> bytes:
    """Download a file, or only its first `first` bytes. A text that's no longer where it was in its collection comes from the
    version of it that this program was tried with (upstream.py)."""
    headers = {"User-Agent": "scriptorium-library/1.0"}
    if first:
        headers["Range"] = f"bytes=0-{first - 1}"
    try:
        return net.fetch(url, headers, most=first or -1)
    except urllib.error.HTTPError as e:
        before = as_tried(url) if e.code == 404 else None
        if before is None:
            raise
    return fetch(before, first)


def fetch_to(url: str, path: str, what: str = "", sha256: str = ""):
    """Download a file, unless it's there already. One that isn't what it should be, by its checksum, isn't kept."""
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return
    log(f"Downloading {what or os.path.basename(path)}…")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = net.fetch(url, {"User-Agent": "scriptorium/1.0"}, timeout=600)
    if sha256 and hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"{what or os.path.basename(path)} isn't the file it should be (its checksum is wrong)")
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)
