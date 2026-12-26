"""What runs in the browser: one file of tests, and what came of it as JSON."""
import contextlib
import io
import json
import unittest

from tests.in_browser import window


class Result(unittest.TestResult):
    """Keeps every test's name and what went wrong."""

    def __init__(self):
        super().__init__()
        self.bad: list[tuple[str, str]] = []
        self.why: list[tuple[str, str]] = []

    def addError(self, test, err):
        super().addError(test, err)
        self.bad.append((test.id(), self.errors[-1][1]))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.bad.append((test.id(), self.failures[-1][1]))

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.bad.append((subtest.id(), (self.failures + self.errors)[-1][1]))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.why.append((test.id(), reason))


def run(name: str) -> str:
    """Run a file of tests, given its module's name."""
    window.stand_in()
    result, said = Result(), io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        unittest.defaultTestLoader.loadTestsFromName(name).run(result)
    whole = sum(test.startswith(("setUpClass", "setUpModule")) for test, _ in result.why)      # (a class skipped counts as one)
    return json.dumps({"ran": result.testsRun + whole, "skipped": result.why, "bad": result.bad})
