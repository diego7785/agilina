"""The speech capture cuts a participant's microphone with the local VAD, offline (AD-36):
one utterance per stretch of speech, a 16 kHz mono WAV attributed to the track it came
from, timed at the end of the speech and not at the instant the VAD noticed it. With
several people at once, each stream keeps the identity of its own track (AGI-67)."""

import asyncio
import io
import wave

import pytest
from livekit.agents import inference

from agilina_agent.infrastructure.settings import REPO_ROOT
from agilina_agent.infrastructure.vad_speech_capture import VadSpeechCapture
from tests.agent.doubles import AudioFeed, FakeMonotonicClock, Microphones
from tests.agent.doubles.livekit import FakeRoom
from tests.shared.builders import ParticipantContextBuilder

# A short synthetic sentence already in the repository (the speaches warmup).
WARMUP_WAV = REPO_ROOT / "stt" / "warmup.wav"
DIEGO = "00000000-0000-0000-0000-000000000001"


class SpyVad:
    """The real local VAD, keeping the streams it opened."""

    def __init__(self) -> None:
        self._vad = inference.VAD()
        self.streams: list = []

    def stream(self):  # noqa: ANN201 - mirrors vad.VAD.stream
        stream = self._vad.stream()
        self.streams.append(stream)
        return stream


async def test_one_sentence_is_one_utterance_of_its_speaker_as_a_16_khz_mono_wav() -> None:
    room = FakeRoom("acme-room")
    room.already_in(DIEGO)
    feed = AudioFeed.from_wav(WARMUP_WAV).then_silence(1.0)
    clock = FakeMonotonicClock(2000.0)
    capture = VadSpeechCapture(room, monotonic=clock, frames_of=feed.frames)  # type: ignore[arg-type]

    [utterance] = [u async for u in capture.utterances(DIEGO)]

    assert utterance.room_identity == DIEGO
    with wave.open(io.BytesIO(utterance.audio)) as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (16000, 1, 2)
        assert wav.getnframes() > 0
    # The speech ended before the VAD could tell (it waits for some silence).
    assert utterance.speech_started < utterance.speech_ended < clock()
    assert feed.read_from == [DIEGO]
    assert feed.closed


async def test_each_microphone_yields_utterances_only_from_what_its_own_track_carries() -> None:
    diego, angelica, quiet = (str(ParticipantContextBuilder().build().user_id) for _ in range(3))
    room = FakeRoom("acme-room")
    room.already_in(diego, angelica, quiet)
    # Two people say the same words at once and the third one stays silent: only the track
    # that carries speech can yield an utterance, whatever was said.
    microphones = Microphones(
        {
            diego: AudioFeed.from_wav(WARMUP_WAV).then_silence(1.0),
            angelica: AudioFeed.from_wav(WARMUP_WAV).then_silence(1.0),
            quiet: AudioFeed.silence(3.0),
        }
    )
    capture = VadSpeechCapture(
        room,  # type: ignore[arg-type]
        monotonic=FakeMonotonicClock(2000.0),
        frames_of=microphones.frames,
    )

    async def heard_from(identity: str) -> list[str]:
        return [u.room_identity async for u in capture.utterances(identity)]

    heard_diego, heard_angelica, heard_quiet = await asyncio.wait_for(
        asyncio.gather(heard_from(diego), heard_from(angelica), heard_from(quiet)),
        timeout=30.0,
    )

    assert heard_diego
    assert heard_angelica
    assert heard_quiet == []
    for identity in (diego, angelica, quiet):
        feed = microphones.feeds[identity]
        assert feed.read_from == [identity]
        assert feed.closed


async def test_someone_who_is_not_in_the_room_yields_nothing() -> None:
    feed = AudioFeed.from_wav(WARMUP_WAV)
    capture = VadSpeechCapture(FakeRoom("acme-room"), frames_of=feed.frames)  # type: ignore[arg-type]

    assert [u async for u in capture.utterances(DIEGO)] == []
    assert feed.read_from == []


async def test_cancelling_the_consumer_closes_the_microphone_and_the_vad() -> None:
    room = FakeRoom("acme-room")
    room.already_in(DIEGO)
    feed = AudioFeed.from_wav(WARMUP_WAV, staying_open=True)
    spy = SpyVad()
    capture = VadSpeechCapture(room, vad_model=spy, frames_of=feed.frames)  # type: ignore[arg-type]

    async def consume() -> None:
        async for _ in capture.utterances(DIEGO):
            pass

    consuming = asyncio.create_task(consume())
    for _ in range(50):
        await asyncio.sleep(0)
    assert feed.read_from == [DIEGO]

    consuming.cancel()
    await asyncio.gather(consuming, return_exceptions=True)

    assert feed.closed
    [stream] = spy.streams
    # A closed VAD stream takes no more audio.
    with pytest.raises(RuntimeError):
        stream.push_frame(None)


async def test_a_microphone_that_breaks_ends_the_capture_with_its_error() -> None:
    room = FakeRoom("acme-room")
    room.already_in(DIEGO)
    failure = RuntimeError("track gone")
    feed = AudioFeed.from_wav(WARMUP_WAV).then_breaks(failure)
    spy = SpyVad()
    capture = VadSpeechCapture(room, vad_model=spy, frames_of=feed.frames)  # type: ignore[arg-type]

    async def consume() -> None:
        async for _ in capture.utterances(DIEGO):
            pass

    # Without the error surfacing, the VAD stream would never end and this would hang.
    with pytest.raises(RuntimeError) as raised:
        await asyncio.wait_for(consume(), timeout=10.0)

    assert raised.value is failure
    assert feed.closed
    [stream] = spy.streams
    with pytest.raises(RuntimeError):
        stream.push_frame(None)
