"""The speech the worker cuts from the room, what the transcription service answers for
it, and the state the service is in.

The segment is the audio of one participant's track between two pauses of the VAD: its
identifier is the worker's, so a result that arrives late is still attributed to the
track it came from and not to whoever has the floor when it lands (HU-01, AGI-120).
"""

from dataclasses import dataclass, field
from enum import StrEnum


@dataclass(frozen=True)
class Utterance:
    """One VAD segment of one participant's microphone (AGI-120).

    ``audio`` is a WAV, 16 kHz, mono, 16-bit. ``room_identity`` is the identity of the
    track the audio came from, captured with the audio: it is what the text is attributed
    to, whenever the text arrives. ``speech_started`` and ``speech_ended`` are monotonic
    seconds of the start and the end of the speech itself, not of the instant the VAD
    noticed it.
    """

    room_identity: str
    audio: bytes = field(repr=False)
    speech_started: float
    speech_ended: float


@dataclass(frozen=True)
class TranscriptUpdate:
    """The text of a segment so far.

    While Whisper decodes, each partial update carries all the text decoded until then;
    the last update of a segment is the only final one and carries its whole text, which
    can be empty if there was no speech in it.
    """

    segment_id: str
    text: str
    is_final: bool


class TranscriptionServiceState(StrEnum):
    """What the worker sees of the service (AGI-66, CA4).

    Only READY transcribes without paying the model load. The instance states that come
    before the service answers (off, starting) look like UNREACHABLE from here: the
    operator sees them with ``stt/gpu.sh status``.
    """

    UNREACHABLE = "unreachable"
    LOADING_MODEL = "loading_model"
    READY = "ready"
