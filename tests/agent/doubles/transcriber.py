"""The transcription port, in memory: counts the calls and answers each segment as scripted.

A segment without a script is decoded at once with an empty final text. A script gives
its partial texts and its final text; with ``until`` the final waits for that event, so a
test can make a segment arrive late. ``fails`` makes one segment fail with that error
while the service stays ready. ``failing`` (or ``go_down`` mid-test) makes every call fail
as the adapter does when speaches does not answer, and the service then reports itself
unreachable unless ``state`` says otherwise.
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass

from agilina_agent.application.errors import TranscriptionUnavailableError
from agilina_agent.domain.transcription import TranscriptionServiceState, TranscriptUpdate
from agilina_shared.enums import Language


@dataclass(frozen=True)
class _Script:
    final: str
    partials: tuple[str, ...]
    until: asyncio.Event | None


@dataclass(frozen=True)
class _Failure:
    error: Exception
    partials: tuple[str, ...]


class FakeTranscriber:
    def __init__(
        self,
        state: TranscriptionServiceState | None = None,
        *,
        failing: bool = False,
    ) -> None:
        self.transcribed = 0
        self.availability_checks = 0
        # The segments sent, in order, with their audio and language.
        self.sent: list[tuple[str, bytes, Language]] = []
        self.failing = failing
        self._state = state
        self._scripts: dict[str, _Script] = {}
        self._failures: dict[str, _Failure] = {}

    def answers(
        self,
        segment_id: str,
        final: str,
        *partials: str,
        until: asyncio.Event | None = None,
    ) -> "FakeTranscriber":
        self._scripts[segment_id] = _Script(final, partials, until)
        return self

    def fails(self, segment_id: str, error: Exception, *partials: str) -> "FakeTranscriber":
        """That segment yields its partials and then fails with ``error``."""
        self._failures[segment_id] = _Failure(error, partials)
        return self

    def go_down(self) -> None:
        self.failing = True

    async def transcribe(
        self,
        segment_id: str,
        audio: bytes,
        language: Language,
        vocabulary: str | None = None,
    ) -> AsyncIterator[TranscriptUpdate]:
        self.transcribed += 1
        self.sent.append((segment_id, audio, language))
        if self.failing:
            raise TranscriptionUnavailableError("speaches did not answer")
        if (failure := self._failures.get(segment_id)) is not None:
            for partial in failure.partials:
                yield TranscriptUpdate(segment_id, partial, is_final=False)
            raise failure.error
        script = self._scripts.get(segment_id, _Script("", (), None))
        for partial in script.partials:
            yield TranscriptUpdate(segment_id, partial, is_final=False)
        if script.until is not None:
            await script.until.wait()
        yield TranscriptUpdate(segment_id, script.final, is_final=True)

    async def state(self) -> TranscriptionServiceState:
        self.availability_checks += 1
        if self._state is not None:
            return self._state
        if self.failing:
            return TranscriptionServiceState.UNREACHABLE
        return TranscriptionServiceState.READY

    async def is_available(self) -> bool:
        return await self.state() is TranscriptionServiceState.READY
