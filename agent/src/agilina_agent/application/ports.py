"""Worker ports.

The facilitation logic knows no SDK: it talks to these protocols and each
adapter is the only place in the code that knows a provider. Switching
transcription or synthesis means replacing an adapter, not touching the
facilitation machine.
"""

from collections.abc import AsyncIterator
from typing import Protocol, runtime_checkable
from uuid import UUID

from agilina_agent.domain.transcription import (
    TranscriptionServiceState,
    TranscriptUpdate,
    Utterance,
)
from agilina_shared.contract import CeremonyContext, CeremonyResult
from agilina_shared.enums import Language


@runtime_checkable
class Transcriber(Protocol):
    """Turns audio segments into text. It does not identify speakers: the
    identity arrives with the audio track."""

    def transcribe(
        self,
        segment_id: str,
        audio: bytes,
        language: Language,
        vocabulary: str | None = None,
    ) -> AsyncIterator[TranscriptUpdate]:
        """Partial updates while the segment is decoded, then exactly one final update.

        ``vocabulary`` (proper names, tools of the team) goes to Whisper as its prompt;
        ``None`` uses the adapter's default. Raises ``TranscriptionUnavailableError`` if
        the service does not answer or answers with an error.
        """
        ...

    async def state(self) -> TranscriptionServiceState: ...

    async def is_available(self) -> bool:
        """Ready to transcribe. If it answers no, the ceremony goes on in degraded mode."""
        ...


@runtime_checkable
class SpeechCapture(Protocol):
    """Cuts the speech of one participant's microphone into segments, with a local VAD.

    Nothing is opened until ``utterances`` is called: on standby nobody calls it.
    """

    def utterances(self, room_identity: str) -> AsyncIterator[Utterance]:
        """The segments that participant says, as the VAD closes them.

        It ends when the participant leaves (or is not in the room), and it is stopped by
        cancelling the task that consumes it, which closes what it opened.
        """
        ...


@runtime_checkable
class SpeechSynthesizer(Protocol):
    """Says the text of a template in the room, with the voice of its language."""

    async def synthesize(self, text: str, language: Language) -> None:
        """Returns once it was heard; raises ``SpeechUnavailableError`` if it was not."""
        ...


@runtime_checkable
class AgilinaApi(Protocol):
    """The only two operations of the worker against the API, always within a tenant."""

    async def get_context(self, tenant: str, ceremony_id: UUID) -> CeremonyContext:
        """One request, no retry: raises ``ContextUnavailableError`` on any failure."""
        ...

    async def deliver_result(self, tenant: str, result: CeremonyResult) -> None:
        """Keeps the result on disk and retries until the API accepts it."""
        ...
