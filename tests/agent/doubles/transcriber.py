"""The transcription port, in memory: counts the calls instead of transcribing."""

from collections.abc import AsyncIterator

from agilina_agent.domain.transcription import TranscriptionServiceState, TranscriptUpdate
from agilina_shared.enums import Language


class FakeTranscriber:
    def __init__(self, state: TranscriptionServiceState = TranscriptionServiceState.READY) -> None:
        self.transcribed = 0
        self.availability_checks = 0
        self._state = state

    async def transcribe(
        self,
        segment_id: str,
        audio: bytes,
        language: Language,
        vocabulary: str | None = None,
    ) -> AsyncIterator[TranscriptUpdate]:
        self.transcribed += 1
        yield TranscriptUpdate(segment_id, "", is_final=True)

    async def state(self) -> TranscriptionServiceState:
        self.availability_checks += 1
        return self._state

    async def is_available(self) -> bool:
        return await self.state() is TranscriptionServiceState.READY
