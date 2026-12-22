"""Speech capture with the local Silero VAD of livekit-agents (AD-34).

Each followed participant gets its own stream: their microphone track, resampled by
LiveKit to 16 kHz mono, goes through a local VAD stream (``livekit.agents.inference.VAD``,
run in this process by livekit-local-inference), and every end of speech becomes one
``Utterance`` with the WAV of that speech and the identity of the track it came from.

Nothing leaves the worker here: the VAD runs locally, and only the transcriber sends the
segment to our own transcription service (AD-32, AD-33). This VAD never goes into the
voice ``AgentSession`` (it keeps ``vad=None``), and no STT, turn detector or interruption
detector of ``livekit.agents.inference`` is created. Nothing here logs audio or text.
"""

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Callable

from livekit import rtc
from livekit.agents import inference, vad

from agilina_agent.application.ports import SpeechCapture
from agilina_agent.domain.transcription import Utterance

SAMPLE_RATE = 16000
CHANNELS = 1

FramesOf = Callable[[rtc.RemoteParticipant], AsyncIterator[rtc.AudioFrame]]


class VadSpeechCapture(SpeechCapture):
    """``frames_of`` replaces the participant's microphone in the tests."""

    def __init__(
        self,
        room: rtc.Room,
        vad_model: vad.VAD | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        frames_of: FramesOf | None = None,
    ) -> None:
        self._room = room
        # The library defaults (AD-34): 0.25 s of silence closes a segment.
        self._vad = vad_model or inference.VAD()
        self._monotonic = monotonic
        self._frames_of = frames_of or _microphone_of

    async def utterances(self, room_identity: str) -> AsyncIterator[Utterance]:
        participant = self._room.remote_participants.get(room_identity)
        if participant is None:
            return
        stream = self._vad.stream()
        pump = asyncio.create_task(_pump(self._frames_of(participant), stream))
        try:
            async for event in stream:
                if event.type is not vad.VADEventType.END_OF_SPEECH:
                    continue
                # The event fires once the silence lasted long enough: the speech ended
                # that silence ago, and started its duration before that.
                ended = self._monotonic() - event.silence_duration
                yield Utterance(
                    room_identity=room_identity,
                    audio=rtc.combine_audio_frames(event.frames).to_wav_bytes(),
                    speech_started=ended - event.speech_duration,
                    speech_ended=ended,
                )
            # The stream ended because the microphone did: if it broke, its error surfaces
            # here, so the consumer learns the capture stopped instead of waiting forever.
            await pump
        finally:
            pump.cancel()
            await asyncio.gather(pump, return_exceptions=True)
            await stream.aclose()


async def _pump(frames: AsyncIterator[rtc.AudioFrame], stream: vad.VADStream) -> None:
    """Feeds the VAD until the microphone ends, fails or the capture is cancelled. The
    input is always ended, so the VAD stream ends too and nobody waits on it forever."""
    try:
        async for frame in frames:
            stream.push_frame(frame)
    finally:
        # Already ended or closed: there is nothing left to end.
        with contextlib.suppress(RuntimeError):
            stream.end_input()


async def _microphone_of(participant: rtc.RemoteParticipant) -> AsyncIterator[rtc.AudioFrame]:
    """The participant's microphone at 16 kHz mono. ``from_participant`` follows the
    track even if it is published again (a muted and unmuted microphone, a new device)."""
    audio = rtc.AudioStream.from_participant(
        participant=participant,
        track_source=rtc.TrackSource.SOURCE_MICROPHONE,
        sample_rate=SAMPLE_RATE,
        num_channels=CHANNELS,
    )
    try:
        async for event in audio:
            yield event.frame
    finally:
        await audio.aclose()
