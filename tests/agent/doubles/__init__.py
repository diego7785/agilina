"""Doubles of the worker: the API, Keycloak, LiveKit, the transcriber and time, all in
memory."""

from tests.agent.doubles.agilina_api import FakeAgilinaApi, ScriptedApi
from tests.agent.doubles.ceremony_broadcaster import RecordingBroadcaster
from tests.agent.doubles.control_handler import RecordingControlHandler
from tests.agent.doubles.keycloak import FakeTokenEndpoint, FakeWorkerTokens
from tests.agent.doubles.livekit import FakeJobContext, FakeLocalParticipant, PublishedData
from tests.agent.doubles.speech import ScriptedSynthesizer
from tests.agent.doubles.time import FakeMonotonicClock, RecordedSleep
from tests.agent.doubles.transcriber import FakeTranscriber

__all__ = [
    "FakeAgilinaApi",
    "FakeJobContext",
    "FakeLocalParticipant",
    "FakeMonotonicClock",
    "FakeTokenEndpoint",
    "FakeTranscriber",
    "FakeWorkerTokens",
    "PublishedData",
    "RecordedSleep",
    "RecordingBroadcaster",
    "RecordingControlHandler",
    "ScriptedApi",
    "ScriptedSynthesizer",
]
