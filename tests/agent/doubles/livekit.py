"""The part of a LiveKit job the room job touches: connecting, the room name, the
agent's own attributes, its RPC methods and data messages, the people in the room and their
arrivals and departures, waiting for the first person and the shutdown callbacks; the voice
session the real synthesizer speaks through; and a participant's microphone, fed from a WAV,
alone or one per person in the room."""

import asyncio
import wave
from collections.abc import AsyncIterator, Callable, Coroutine
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from livekit import rtc
from livekit.agents import (
    AgentStateChangedEvent,
    AutoSubscribe,
    CloseEvent,
    CloseReason,
    ErrorEvent,
    tts,
)


@dataclass(frozen=True)
class FakeRpcInvocation:
    """What LiveKit hands an RPC method: ``caller_identity`` is the identity the server read
    from the caller's signed token."""

    caller_identity: str
    payload: str
    request_id: str = "rpc-1"
    response_timeout: float = 5.0


@dataclass(frozen=True)
class PublishedData:
    payload: str
    reliable: bool
    topic: str
    destination_identities: list[str]


@dataclass
class FakeLocalParticipant:
    attributes: dict[str, str] = field(default_factory=dict)
    rpc_methods: dict[str, Callable[..., Coroutine[Any, Any, str]]] = field(default_factory=dict)
    published: list[PublishedData] = field(default_factory=list)

    async def set_attributes(self, attributes: dict[str, str]) -> None:
        self.attributes.update(attributes)

    def register_rpc_method(
        self, method_name: str, handler: Callable[..., Coroutine[Any, Any, str]]
    ) -> None:
        self.rpc_methods[method_name] = handler

    async def publish_data(
        self,
        payload: str,
        *,
        reliable: bool = True,
        destination_identities: list[str] | None = None,
        topic: str = "",
    ) -> None:
        self.published.append(
            PublishedData(payload, reliable, topic, list(destination_identities or []))
        )

    async def perform_rpc_from(self, caller_identity: str, method: str, payload: str) -> str:
        """Someone in the room calls ``method`` of this participant, as LiveKit delivers it."""
        return await self.rpc_methods[method](FakeRpcInvocation(caller_identity, payload))


@dataclass(frozen=True)
class FakeRemoteParticipant:
    identity: str


@dataclass
class FakeRoom:
    """``remote_participants`` maps each identity in the room to its participant, as
    ``rtc.Room`` does; ``person_connects`` and ``person_leaves`` emit the room events."""

    name: str
    local_participant: FakeLocalParticipant = field(default_factory=FakeLocalParticipant)
    remote_participants: dict[str, FakeRemoteParticipant] = field(default_factory=dict)
    handlers: dict[str, list[Callable[[Any], None]]] = field(default_factory=dict)

    def on(self, event: str, handler: Callable[[Any], None]) -> Callable[[Any], None]:
        self.handlers.setdefault(event, []).append(handler)
        return handler

    def already_in(self, *identities: str) -> None:
        for identity in identities:
            self.remote_participants[identity] = FakeRemoteParticipant(identity)

    def person_connects(self, identity: str) -> None:
        participant = FakeRemoteParticipant(identity)
        self.remote_participants[identity] = participant
        for handler in list(self.handlers.get("participant_connected", [])):
            handler(participant)

    def person_leaves(self, identity: str) -> None:
        participant = self.remote_participants.pop(identity)
        for handler in list(self.handlers.get("participant_disconnected", [])):
            handler(participant)

    async def someone_joins(self, identity: str) -> None:
        """LiveKit tells the room someone joined; what the listeners schedule gets to run."""
        self.person_connects(identity)
        await asyncio.sleep(0)


class FakeJobContext:
    """By default someone is already in the room; with ``nobody_yet`` the wait blocks
    until ``person_joins``. With ``connect_failure`` joining the room raises it."""

    def __init__(
        self,
        room_name: str,
        *,
        nobody_yet: bool = False,
        connect_failure: Exception | None = None,
    ) -> None:
        self.room = FakeRoom(room_name)
        self._connect_failure = connect_failure
        self.subscribed: AutoSubscribe | None = None
        self.waited_for_participant = 0
        self._someone_joined = asyncio.Event()
        if not nobody_yet:
            self._someone_joined.set()
        self.shutdown_callbacks: list[Callable[..., Coroutine[Any, Any, None]]] = []

    async def connect(self, auto_subscribe: AutoSubscribe = AutoSubscribe.SUBSCRIBE_ALL) -> None:
        if self._connect_failure is not None:
            raise self._connect_failure
        self.subscribed = auto_subscribe

    async def wait_for_participant(self) -> None:
        self.waited_for_participant += 1
        await self._someone_joined.wait()

    def person_joins(self) -> None:
        self._someone_joined.set()

    def add_shutdown_callback(self, callback: Callable[..., Coroutine[Any, Any, None]]) -> None:
        self.shutdown_callbacks.append(callback)


class FakeSpeech:
    """A sentence in the session. Unless ``hangs``, its playout is already over; a hanging
    one ends only when it is interrupted, and only by a forced interruption."""

    def __init__(self, *, hangs: bool = False) -> None:
        self.interrupted = False
        self.forced = False
        self._done = asyncio.Event()
        if not hangs:
            self._done.set()

    async def wait_for_playout(self) -> None:
        await self._done.wait()

    def interrupt(self, *, force: bool = False) -> "FakeSpeech":
        if not force:
            raise RuntimeError("This speech does not allow interruptions")
        self.interrupted = True
        self.forced = True
        self._done.set()
        return self


class FakeAgentSession:
    """Records how the voice session is started, what it says and whether it closes.

    Each sentence is heard at once (``agent_state_changed`` to ``speaking``), unless:
    ``tts_failure`` makes it fail as LiveKit reports it, an "error" event with the speech
    neither raised nor interrupted; ``silent`` makes it end without any audio; and
    ``hangs`` makes it never start until it is interrupted."""

    def __init__(
        self,
        tts_failure: Exception | None = None,
        *,
        silent: bool = False,
        hangs: bool = False,
    ) -> None:
        self.started: list[dict[str, Any]] = []
        self.said: list[str] = []
        self.speeches: list[FakeSpeech] = []
        self.closed = False
        self.handlers: dict[str, list[Callable[[Any], None]]] = {}
        self._tts_failure = tts_failure
        self._silent = silent
        self._hangs = hangs

    @property
    def error_handlers(self) -> list[Callable[[Any], None]]:
        return self.handlers.get("error", [])

    async def start(self, **options: Any) -> None:
        self.started.append(options)

    def on(self, event: str, handler: Callable[[Any], None]) -> None:
        self.handlers.setdefault(event, []).append(handler)

    def off(self, event: str, handler: Callable[[Any], None]) -> None:
        self.handlers[event].remove(handler)

    def emit(self, event: str, payload: Any) -> None:
        for handler in list(self.handlers.get(event, [])):
            handler(payload)

    def say(self, text: str) -> FakeSpeech:
        self.said.append(text)
        speech = FakeSpeech(hangs=self._hangs)
        self.speeches.append(speech)
        if self._tts_failure is not None:
            error = tts.TTSError(
                timestamp=0, label="elevenlabs", error=self._tts_failure, recoverable=False
            )
            self.emit("error", ErrorEvent(error=error, source=None))
        elif not self._silent and not self._hangs:
            self.emit(
                "agent_state_changed",
                AgentStateChangedEvent(old_state="listening", new_state="speaking"),
            )
        return speech

    def close_on_errors(self) -> None:
        """What AgentSession does after too many unrecoverable errors in a row."""
        self.emit("close", CloseEvent(error=None, reason=CloseReason.ERROR))

    async def aclose(self) -> None:
        self.closed = True


class AudioFeed:
    """Stands in for a participant's microphone: the frames of a WAV in 10 ms chunks, then
    silence, then the end of the track, or, ``staying_open``, a track that never ends, or,
    ``then_breaks``, a track that fails with that error. ``closed`` says whether whoever
    read it let it go."""

    def __init__(
        self,
        pcm: bytes,
        sample_rate: int,
        *,
        staying_open: bool = False,
        failure: Exception | None = None,
    ) -> None:
        self._pcm = pcm
        self._sample_rate = sample_rate
        self._staying_open = staying_open
        self._failure = failure
        self.read_from: list[str] = []
        self.closed = False

    @classmethod
    def from_wav(cls, path: Path, *, staying_open: bool = False) -> "AudioFeed":
        with wave.open(str(path)) as wav:
            assert (wav.getnchannels(), wav.getsampwidth()) == (1, 2)
            return cls(
                wav.readframes(wav.getnframes()), wav.getframerate(), staying_open=staying_open
            )

    @classmethod
    def silence(cls, seconds: float, *, sample_rate: int = 16000) -> "AudioFeed":
        """A microphone that only carries silence, then ends."""
        return cls(b"", sample_rate).then_silence(seconds)

    def then_silence(self, seconds: float) -> "AudioFeed":
        silence = b"\x00\x00" * int(seconds * self._sample_rate)
        return AudioFeed(
            self._pcm + silence,
            self._sample_rate,
            staying_open=self._staying_open,
            failure=self._failure,
        )

    def then_breaks(self, error: Exception) -> "AudioFeed":
        return AudioFeed(self._pcm, self._sample_rate, failure=error)

    async def frames(self, participant: Any) -> AsyncIterator[rtc.AudioFrame]:
        self.read_from.append(participant.identity)
        chunk = self._sample_rate // 100 * 2
        try:
            for start in range(0, len(self._pcm), chunk):
                data = self._pcm[start : start + chunk]
                yield rtc.AudioFrame(data, self._sample_rate, 1, len(data) // 2)
            if self._failure is not None:
                raise self._failure
            if self._staying_open:
                await asyncio.Event().wait()
        finally:
            self.closed = True


class Microphones:
    """The microphones of several people at once: one ``AudioFeed`` per identity. ``frames``
    reads the feed of the participant it is given, and fails for someone who has none."""

    def __init__(self, feeds: dict[str, AudioFeed]) -> None:
        self.feeds = dict(feeds)

    def frames(self, participant: Any) -> AsyncIterator[rtc.AudioFrame]:
        feed = self.feeds.get(participant.identity)
        if feed is None:
            raise AssertionError(f"No microphone for {participant.identity}")
        return feed.frames(participant)
