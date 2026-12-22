"""Adapter for the self-hosted transcription service: speaches (AD-33).

It speaks speaches' OpenAI-compatible HTTP API over the private network: the audio
never leaves the team's infrastructure.

* ``POST /v1/audio/transcriptions`` with ``stream=true``: speaches answers with
  server-sent events, one per Whisper segment as it is decoded. Each one is a partial
  update with the text so far; the end of the stream is the final update.
* The vocabulary goes in ``prompt``, which speaches hands to faster-whisper as its
  ``initial_prompt``: with it "Keycloak" stopped coming out as "Kiklook" (HU-01).
* ``GET /health`` says the server is alive and ``GET /api/ps`` which models are in
  memory: alive without the model is ``LOADING_MODEL``, with it ``READY``.
"""

import json
from collections.abc import AsyncIterator

import httpx

from agilina_agent.application.errors import TranscriptionUnavailableError
from agilina_agent.application.ports import Transcriber
from agilina_agent.domain.transcription import TranscriptionServiceState, TranscriptUpdate
from agilina_shared.enums import Language

# Whisper takes ~0.3-0.4 s on the T4 and ~3 s on a laptop CPU for a 5-15 s segment (HU-01).
TIMEOUT = httpx.Timeout(10.0, connect=3.0)
PROBE_TIMEOUT = 3.0
SSE_DATA = "data:"


class SpeachesTranscriber(Transcriber):
    def __init__(
        self,
        base_url: str,
        *,
        model: str,
        vocabulary: str = "",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._vocabulary = vocabulary
        self._client = client or httpx.AsyncClient(timeout=TIMEOUT)

    async def transcribe(
        self,
        segment_id: str,
        audio: bytes,
        language: Language,
        vocabulary: str | None = None,
    ) -> AsyncIterator[TranscriptUpdate]:
        fields = {
            "model": self._model,
            "language": language.value,
            "response_format": "json",
            "stream": "true",
        }
        prompt = (self._vocabulary if vocabulary is None else vocabulary).strip()
        if prompt:
            fields["prompt"] = prompt

        pieces: list[str] = []
        try:
            async with self._client.stream(
                "POST",
                f"{self._base_url}/v1/audio/transcriptions",
                files={"file": ("segment.wav", audio, "audio/wav")},
                data=fields,
            ) as response:
                if response.status_code != 200:
                    await response.aread()
                    raise TranscriptionUnavailableError(
                        f"speaches answered {response.status_code}: {response.text[:200]}"
                    )
                async for line in response.aiter_lines():
                    piece = _segment_text(line)
                    if piece:
                        pieces.append(piece)
                        yield TranscriptUpdate(segment_id, " ".join(pieces), is_final=False)
        except httpx.HTTPError as error:
            raise TranscriptionUnavailableError(f"speaches did not answer: {error!r}") from error

        yield TranscriptUpdate(segment_id, " ".join(pieces), is_final=True)

    async def state(self) -> TranscriptionServiceState:
        try:
            health = await self._client.get(f"{self._base_url}/health", timeout=PROBE_TIMEOUT)
            if health.status_code != 200:
                return TranscriptionServiceState.UNREACHABLE
            running = await self._client.get(f"{self._base_url}/api/ps", timeout=PROBE_TIMEOUT)
        except httpx.HTTPError:
            return TranscriptionServiceState.UNREACHABLE
        if running.status_code == 200 and self._model in _loaded_models(running):
            return TranscriptionServiceState.READY
        return TranscriptionServiceState.LOADING_MODEL

    async def is_available(self) -> bool:
        return await self.state() is TranscriptionServiceState.READY

    async def close(self) -> None:
        await self._client.aclose()


def _segment_text(line: str) -> str:
    """The text of one server-sent event; blank lines and other fields carry none."""
    if not line.startswith(SSE_DATA):
        return ""
    try:
        event = json.loads(line[len(SSE_DATA) :])
        text = event["text"]
    except (ValueError, KeyError, TypeError) as error:
        raise TranscriptionUnavailableError(f"unexpected event from speaches: {line!r}") from error
    if not isinstance(text, str):
        raise TranscriptionUnavailableError(f"unexpected event from speaches: {line!r}")
    return text.strip()


def _loaded_models(response: httpx.Response) -> list[str]:
    try:
        models = response.json()["models"]
    except (ValueError, KeyError, TypeError):
        return []
    return [model for model in models if isinstance(model, str)]
