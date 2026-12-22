"""The worker adapter against speaches (AD-33): the segment goes with the team language and
vocabulary, the streamed Whisper segments become partial updates and the end of the stream
the final one, and any failure of the service is a ``TranscriptionUnavailableError`` so the
ceremony can go on in degraded mode (AGI-66, AGI-120)."""

import json
from collections.abc import Callable

import httpx
import pytest

from agilina_agent.application.errors import TranscriptionUnavailableError
from agilina_agent.domain.transcription import TranscriptionServiceState, TranscriptUpdate
from agilina_agent.infrastructure.speaches_transcriber import SpeachesTranscriber
from agilina_shared.enums import Language

BASE_URL = "http://stt.internal:8000"
MODEL = "deepdml/faster-whisper-large-v3-turbo-ct2"
AUDIO = b"RIFF-fake-wav"


def _events(*texts: str) -> bytes:
    return "".join(f"data: {json.dumps({'text': text})}\n\n" for text in texts).encode()


def _transcriber(
    handler: Callable[[httpx.Request], httpx.Response], vocabulary: str = ""
) -> SpeachesTranscriber:
    return SpeachesTranscriber(
        f"{BASE_URL}/",
        model=MODEL,
        vocabulary=vocabulary,
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


class RecordingSpeaches:
    """Answers the transcription with the given events and keeps what it was sent."""

    def __init__(self, body: bytes = b"", status: int = 200) -> None:
        self.body = body
        self.status = status
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        request.read()
        self.requests.append(request)
        return httpx.Response(
            self.status, content=self.body, headers={"content-type": "text/event-stream"}
        )

    def field(self, name: str) -> str | None:
        """The value of a form field of the last request, or None if it was not sent."""
        content = self.requests[-1].content.decode(errors="replace")
        marker = f'name="{name}"\r\n\r\n'
        if marker not in content:
            return None
        return content.split(marker, 1)[1].split("\r\n", 1)[0]


async def _collect(
    transcriber: SpeachesTranscriber,
    language: Language = Language.ES,
    vocabulary: str | None = None,
) -> list[TranscriptUpdate]:
    return [
        update async for update in transcriber.transcribe("segment-1", AUDIO, language, vocabulary)
    ]


async def test_a_segment_goes_to_speaches_with_its_model_language_and_streaming() -> None:
    speaches = RecordingSpeaches(_events("Hola."))

    await _collect(_transcriber(speaches), Language.EN)

    request = speaches.requests[-1]
    assert request.method == "POST"
    assert str(request.url) == f"{BASE_URL}/v1/audio/transcriptions"
    assert speaches.field("model") == MODEL
    assert speaches.field("language") == "en"
    assert speaches.field("stream") == "true"
    assert speaches.field("response_format") == "json"
    assert b'name="file"; filename="segment.wav"' in request.content
    assert AUDIO in request.content


async def test_the_default_vocabulary_goes_to_whisper_as_its_prompt() -> None:
    speaches = RecordingSpeaches(_events("Keycloak"))

    await _collect(_transcriber(speaches, vocabulary=" Keycloak, Jira, realm "))

    assert speaches.field("prompt") == "Keycloak, Jira, realm"


async def test_the_vocabulary_of_the_call_replaces_the_default_one() -> None:
    speaches = RecordingSpeaches(_events("Playwright"))

    await _collect(_transcriber(speaches, vocabulary="Keycloak"), vocabulary="Playwright")

    assert speaches.field("prompt") == "Playwright"


@pytest.mark.parametrize(("default", "call"), [("", None), ("Keycloak", ""), ("", "   ")])
async def test_without_vocabulary_no_prompt_is_sent(default: str, call: str | None) -> None:
    speaches = RecordingSpeaches(_events("Hola."))

    await _collect(_transcriber(speaches, vocabulary=default), vocabulary=call)

    assert speaches.field("prompt") is None


async def test_each_decoded_segment_is_a_partial_and_the_end_of_the_stream_the_final() -> None:
    speaches = RecordingSpeaches(_events(" Ayer terminé la integración.", " Hoy sigo con Jira."))

    updates = await _collect(_transcriber(speaches))

    assert updates == [
        TranscriptUpdate("segment-1", "Ayer terminé la integración.", is_final=False),
        TranscriptUpdate(
            "segment-1", "Ayer terminé la integración. Hoy sigo con Jira.", is_final=False
        ),
        TranscriptUpdate(
            "segment-1", "Ayer terminé la integración. Hoy sigo con Jira.", is_final=True
        ),
    ]


async def test_a_segment_without_speech_has_only_an_empty_final_update() -> None:
    speaches = RecordingSpeaches(b": keep-alive\n\n" + _events("  "))

    updates = await _collect(_transcriber(speaches))

    assert updates == [TranscriptUpdate("segment-1", "", is_final=True)]


async def test_an_error_of_speaches_makes_the_transcription_unavailable() -> None:
    speaches = RecordingSpeaches(b'{"detail": "Model is not installed locally"}', status=404)

    with pytest.raises(TranscriptionUnavailableError, match="404"):
        await _collect(_transcriber(speaches))


async def test_a_service_that_does_not_answer_makes_the_transcription_unavailable() -> None:
    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(TranscriptionUnavailableError, match="did not answer"):
        await _collect(_transcriber(unreachable))


@pytest.mark.parametrize(
    "event", [b"data: not json\n\n", b'data: {"segment": 1}\n\n', b'data: {"text": 7}\n\n']
)
async def test_an_event_that_is_not_the_protocol_makes_the_transcription_unavailable(
    event: bytes,
) -> None:
    with pytest.raises(TranscriptionUnavailableError, match="unexpected event"):
        await _collect(_transcriber(RecordingSpeaches(event)))


def _status_server(
    health: int = 200, loaded: object = None, ps_status: int = 200
) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(health, text="OK")
        assert request.url.path == "/api/ps"
        return httpx.Response(ps_status, json=loaded if loaded is not None else {"models": []})

    return handler


async def test_with_the_model_in_memory_the_service_is_ready() -> None:
    transcriber = _transcriber(_status_server(loaded={"models": ["other/model", MODEL]}))

    assert await transcriber.state() is TranscriptionServiceState.READY
    assert await transcriber.is_available() is True


@pytest.mark.parametrize(
    ("loaded", "ps_status"),
    [({"models": []}, 200), ({"models": ["other/model"]}, 200), ({"oops": 1}, 200), (None, 500)],
)
async def test_alive_without_the_model_in_memory_the_service_is_loading_it(
    loaded: object, ps_status: int
) -> None:
    transcriber = _transcriber(_status_server(loaded=loaded, ps_status=ps_status))

    assert await transcriber.state() is TranscriptionServiceState.LOADING_MODEL
    assert await transcriber.is_available() is False


async def test_a_list_of_models_that_is_not_json_means_the_model_is_not_loaded() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, text="OK")
        return httpx.Response(200, text="<html>")

    assert await _transcriber(handler).state() is TranscriptionServiceState.LOADING_MODEL


async def test_a_failing_health_probe_means_the_service_is_unreachable() -> None:
    transcriber = _transcriber(_status_server(health=503))

    assert await transcriber.state() is TranscriptionServiceState.UNREACHABLE


async def test_no_answer_means_the_service_is_unreachable() -> None:
    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    transcriber = _transcriber(unreachable)

    assert await transcriber.state() is TranscriptionServiceState.UNREACHABLE
    assert await transcriber.is_available() is False


async def test_closing_the_transcriber_closes_its_client() -> None:
    client = httpx.AsyncClient(transport=httpx.MockTransport(_status_server()))
    transcriber = SpeachesTranscriber(BASE_URL, model=MODEL, client=client)

    await transcriber.close()

    assert client.is_closed
