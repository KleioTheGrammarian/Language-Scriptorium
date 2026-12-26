"""Long work in small steps, so that something else can be done in between.

A search, or going through the texts for their sentences, is written as a generator that yields now and then:

    None                it isn't finished, and somebody else may have a turn
    a number            the same, and it needn't go on for that many seconds
    anything else       something it has found

What it returns is its answer. On a computer it's gone through in a thread, beside the windows: with told() for what it finds,
with finish() for its answer, or by in_background(). In a phone's browser there are no threads. There it's begun in TURNS, and
the app lets everything that's in there do a little, over and over (Turns.go_on), and answers you in between."""
from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable, Generator, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from scriptorium.place import IN_BROWSER

SLICE = 0.03                                            # seconds that all of it takes before you're asked again


def _wait(its: object) -> float | None:
    """How many seconds a step asks to wait; None if it isn't a pause but something found."""
    return 0.0 if its is None else float(its) if isinstance(its, (int, float)) else None


def told(steps: Generator, stop: threading.Event | None = None) -> Iterator:
    """What it finds, one after another. With `stop` set, it ends at its next step."""
    try:
        for its in steps:
            if stop is not None and stop.is_set():
                return
            if _wait(its) is None:
                yield its
    finally:
        steps.close()


def finish(steps: Generator, stop: threading.Event | None = None):
    """Go through all of it here and now, and give its answer: None if `stop` was set before the end."""
    try:
        while stop is None or not stop.is_set():
            if wait := _wait(next(steps)):
                stop.wait(wait) if stop is not None else time.sleep(wait)
    except StopIteration as e:
        return e.value
    finally:
        steps.close()
    return None


class Job:
    """Something begun in Turns. When it has `ended`, there's an `answer`, or the `error` that ended it. It can be asked what a
    thread can."""

    def __init__(self, steps: Generator, name: str, found: Callable | None, done: Callable | None):
        self.steps, self.name, self.found, self.done = steps, name, found, done
        self.answer: object = None
        self.error: Exception | None = None
        self.ended, self.after = False, 0.0

    def step(self, now: Callable[[], float]) -> None:
        """Do a little of it."""
        try:
            its = next(self.steps)
        except StopIteration as e:
            self._end(e.value, None)
        except Exception as e:  # noqa: BLE001  (whoever began it is told)
            self._end(None, e)
        else:
            wait = _wait(its)
            if wait is None:
                if self.found is not None:
                    self.found(its)
            else:
                self.after = now() + wait if wait else 0.0

    def _end(self, answer: object, error: Exception | None):
        self.ended, self.answer, self.error = True, answer, error
        if self.done is not None:
            self.done(self)

    def is_alive(self) -> bool:
        """Whether it's still going on."""
        return not self.ended

    def join(self, timeout: float | None = None) -> None:
        """Go through the rest now, for as long as this at most: there's nobody else to do it while you wait."""
        until = None if timeout is None else time.monotonic() + timeout
        while not self.ended and (until is None or time.monotonic() < until):
            self.step(time.monotonic)

    def cancel(self) -> None:
        """Nobody wants it any more. It ends where it is, and nobody is told."""
        if not self.ended:
            self.ended = True
            self.steps.close()


class Turns:
    """What goes on beside the rest where there are no threads: everything in it does a step in its turn."""

    def __init__(self, now: Callable[[], float] = time.monotonic):
        self.now = now
        self._jobs: deque[Job] = deque()
        self._behind: deque[Job] = deque()              # what nobody is waiting for: only when there's nothing else

    def begin(self, steps: Generator, name: str = "", found: Callable[[object], None] | None = None,
              done: Callable[[Job], None] | None = None, behind: bool = False) -> Job:
        """Begin something. found: told what it finds. done: told when it has ended. behind: nobody is waiting for it."""
        job = Job(steps, name, found, done)
        (self._behind if behind else self._jobs).append(job)
        return job

    def _next(self) -> Job | None:
        """Whose turn it is. It goes to the end of the line."""
        now = self.now()
        for line in (self._jobs, self._behind):
            for _ in range(len(line)):
                job = line.popleft()
                if job.ended:
                    continue
                line.append(job)
                if job.after <= now:
                    return job
        return None

    def go_on(self, seconds: float = SLICE) -> float | None:
        """Do a little of what there is to do, for about this long. In how many seconds it should be asked to go on: 0 is at once,
        None is not until something has been begun."""
        until = self.now() + seconds
        while (job := self._next()) is not None:
            job.step(self.now)
            if self.now() >= until:
                break
        left = [j for j in (*self._jobs, *self._behind) if not j.ended]
        return max(0.0, min(j.after for j in left) - self.now()) if left else None


TURNS = Turns()


def in_background(steps: Generator, name: str) -> threading.Thread | Job:
    """Go through it beside the rest, for nobody in particular: in a thread, or behind everything else in TURNS. What's given back
    can be asked is_alive() and to join()."""
    if IN_BROWSER:
        return TURNS.begin(steps, name, behind=True)
    thread = threading.Thread(target=finish, args=(steps,), name=name, daemon=True)
    thread.start()
    return thread


@contextmanager
def several(at_once: int) -> Iterator[Callable[[Callable, Iterable], Iterable]]:
    """What does something with each of many things, as map() does: several at once in threads, or one after another where there
    are none."""
    if IN_BROWSER:
        yield map
        return
    with ThreadPoolExecutor(at_once) as pool:
        yield pool.map
