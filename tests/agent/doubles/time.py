"""Time doubles: waits are recorded instead of slept, and the clocks move when told.

``until`` lets the event loop run until a condition holds, and fails by name if it never
does: a test waits for what it expects, never a fixed number of turns.
"""

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta

from tests.shared.builders import STARTED_AT

MAX_TURNS = 1000


async def until(condition: Callable[[], bool], *, turns: int = MAX_TURNS) -> None:
    """Yields to the event loop until ``condition`` holds; fails after ``turns`` turns."""
    for _ in range(turns):
        if condition():
            return
        await asyncio.sleep(0)
    if not condition():
        raise AssertionError(f"The condition never held after {turns} turns of the loop")


class RecordedSleep:
    """Stands in for ``asyncio.sleep``: the test reads the waits instead of living them."""

    def __init__(self, during_wait: Callable[[], None] | None = None) -> None:
        self.waits: list[float] = []
        self._during_wait = during_wait

    async def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)
        if self._during_wait is not None:
            self._during_wait()


class FakeMonotonicClock:
    """Stands in for ``time.monotonic``."""

    def __init__(self, now: float = 1000.0) -> None:
        self.current = now

    def __call__(self) -> float:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += seconds


class FakeClock:
    """Stands in for the wall clock, in UTC: ``datetime.now(UTC)``."""

    def __init__(self, now: datetime = STARTED_AT) -> None:
        self.current = now

    def __call__(self) -> datetime:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)
