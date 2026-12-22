"""Builder of ``Utterance``."""

from dataclasses import dataclass, replace
from typing import Self

from agilina_agent.domain.transcription import Utterance

# A header-only WAV: the doubles never decode it, and nobody logs it.
SILENT_WAV = b"RIFF$\x00\x00\x00WAVEfmt "


@dataclass(frozen=True)
class UtteranceBuilder:
    """Two seconds of speech of ``speaker``, from monotonic second 1001 to 1003.

    The default speaker is a placeholder: a test says who spoke with ``said_by``.
    """

    room_identity: str = "speaker"
    audio: bytes = SILENT_WAV
    speech_started: float = 1001.0
    speech_ended: float = 1003.0

    def said_by(self, room_identity: str) -> Self:
        return replace(self, room_identity=room_identity)

    def spanning(self, started: float, ended: float) -> Self:
        return replace(self, speech_started=started, speech_ended=ended)

    def with_audio(self, audio: bytes) -> Self:
        return replace(self, audio=audio)

    def build(self) -> Utterance:
        return Utterance(
            room_identity=self.room_identity,
            audio=self.audio,
            speech_started=self.speech_started,
            speech_ended=self.speech_ended,
        )
