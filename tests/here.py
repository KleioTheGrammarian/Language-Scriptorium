"""What only some places can test: most tests run in a phone's browser too (python -m tests.in_browser)."""
import contextlib
import unittest
from unittest import mock

from scriptorium import net
from scriptorium.place import IN_BROWSER

needs_threads = unittest.skipIf(IN_BROWSER, "a browser has no threads")
needs_programs = unittest.skipIf(IN_BROWSER, "a browser starts no other programs")


@contextlib.contextmanager
def made_up_web(urlopen):
    """Have this answer whatever is asked of the internet, in a browser too."""
    with mock.patch.object(net, "IN_BROWSER", False), mock.patch("urllib.request.urlopen", urlopen):
        yield
