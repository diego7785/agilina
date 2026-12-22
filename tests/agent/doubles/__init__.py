"""Doubles of the worker: the API, Keycloak, LiveKit, the speech capture, the transcriber
and time, all in memory."""

from tests.agent.doubles.agilina_api import FakeAgilinaApi, ScriptedApi
from tests.agent.doubles.ceremony_broadcaster import RecordingBroadcaster
from tests.agent.doubles.control_handler import RecordingControlHandler
from tests.agent.doubles.keycloak import FakeTokenEndpoint, FakeWorkerTokens
from tests.agent.doubles.livekit import (
    AudioFeed,
    FakeJobContext,
    FakeLocalParticipant,
    Microphones,
    PublishedData,
)
from tests.agent.doubles.speech import ScriptedSynthesizer
from tests.agent.doubles.speech_capture import FakeSpeechCapture
from tests.agent.doubles.time import FakeClock, FakeMonotonicClock, RecordedSleep, until
from tests.agent.doubles.transcriber import FakeTranscriber

__all__ = [
    "AudioFeed",
    "FakeAgilinaApi",
    "FakeClock",
    "FakeJobContext",
    "FakeLocalParticipant",
    "FakeMonotonicClock",
    "FakeSpeechCapture",
    "FakeTokenEndpoint",
    "FakeTranscriber",
    "FakeWorkerTokens",
    "Microphones",
    "PublishedData",
    "RecordedSleep",
    "RecordingBroadcaster",
    "RecordingControlHandler",
    "ScriptedApi",
    "ScriptedSynthesizer",
    "until",
]
