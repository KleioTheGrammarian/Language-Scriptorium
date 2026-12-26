"""Downloading: whatever isn't a window asks here for what it needs from the internet. On a computer Python fetches it. In a
phone's browser the browser does, which adds two rules: the other side must let web pages ask (GitHub's files and most
libraries' do), and a page doesn't say which program it is."""
from __future__ import annotations

import io
import urllib.error
import urllib.request

from scriptorium.place import IN_BROWSER


def fetch(url: str, headers: dict[str, str] | None = None, timeout: float = 120, most: int = -1) -> bytes:
    """What's at an address; only the first `most` bytes, if it's given. urllib.error.HTTPError if the other side says no, and
    otherwise urllib.error.URLError or another OSError if it can't be had."""
    if IN_BROWSER:
        return _by_browser(url, headers or {}, timeout)[:most if most >= 0 else None]
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=timeout) as r:
        return r.read(most) if most >= 0 else r.read()


def _by_browser(url: str, headers: dict[str, str], timeout: float) -> bytes:
    """The same with XMLHttpRequest, which can be waited for in a worker: Python runs in one, and the page goes on meanwhile."""
    import js
    asked = js.XMLHttpRequest.new()
    asked.open("GET", url, False)
    asked.responseType, asked.timeout = "arraybuffer", int(timeout * 1000)
    for name, value in headers.items():
        if name.lower() != "user-agent":                # (the browser says what it is, and lets nobody say otherwise)
            asked.setRequestHeader(name, value)
    try:
        asked.send()
    except Exception as e:  # noqa: BLE001  (a JsException: it doesn't say why, only that there was no answer)
        raise urllib.error.URLError("no answer: the phone may be offline, or the other side doesn't let web pages ask") from e
    if not 200 <= asked.status < 300:
        raise urllib.error.HTTPError(url, asked.status, asked.statusText, {}, io.BytesIO())
    return asked.response.to_bytes()
