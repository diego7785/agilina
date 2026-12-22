"""The speech capture port, in memory: what each participant says is handed in by the test.

``utterances`` records who is followed, yields what the test says that person said (before
or after the capture started) and then stays open, as a microphone does, until the
consumer is cancelled or the person leaves; ``breaks`` makes it fail as a broken stream.
"""

import asyncio
from collections.abc import AsyncIterator

from agilina_agent.domain.transcription import Utterance


class _Left:
    """Marks that the participant left the room."""


class _Broke:
    """Marks that the microphone stream failed with ``error``."""

    def __init__(self, error: Exception) -> None:
        self.error = error


class FakeSpeechCapture:
    def __init__(self) -> None:
        self.followed: list[str] = []
        self.closed: list[str] = []
        self._said: dict[str, asyncio.Queue[Utterance | _Left | _Broke]] = {}

    def hears(self, *utterances: Utterance) -> "FakeSpeechCapture":
        for utterance in utterances:
            self._queue(utterance.room_identity).put_nowait(utterance)
        return self

    def leaves(self, room_identity: str) -> None:
        self._queue(room_identity).put_nowait(_Left())

    def breaks(self, room_identity: str, error: Exception) -> None:
        self._queue(room_identity).put_nowait(_Broke(error))

    def is_open(self, room_identity: str) -> bool:
        return self.followed.count(room_identity) > self.closed.count(room_identity)

    async def utterances(self, room_identity: str) -> AsyncIterator[Utterance]:
        self.followed.append(room_identity)
        queue = self._queue(room_identity)
        try:
            while not isinstance(said := await queue.get(), _Left):
                if isinstance(said, _Broke):
                    raise said.error
                yield said
        finally:
            self.closed.append(room_identity)

    def _queue(self, room_identity: str) -> asyncio.Queue[Utterance | _Left | _Broke]:
        return self._said.setdefault(room_identity, asyncio.Queue())
