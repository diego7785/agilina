"""What the transcription service answers for an audio segment, and the state it is in.

The segment is the audio of one participant's track between two pauses of the VAD: its
identifier is the worker's, so a result that arrives late is still attributed to the
track it came from and not to whoever has the floor when it lands (HU-01, AGI-120).
"""

from dataclasses import dataclass
from enum import StrEnum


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
