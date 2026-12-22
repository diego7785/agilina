"""Worker entry point and composition root.

    make agent     → registers the worker in LiveKit and waits for jobs

The worker opens an outbound connection to LiveKit and registers without a
name, so LiveKit dispatches every new room to it. When a ceremony room is
created, LiveKit offers the job over that connection, issues the agent's token
with the permissions the worker declared, and this module launches a dedicated
subprocess that joins that room as one more participant.

What is here is the skeleton that shows the life cycle: join the room, ask the
API for the ceremony context, publish its state, answer the room controls (AGI-65),
greet the first person and wait on standby without transcribing. Before registering, the
worker resends once the results kept on disk that the API never accepted. Full
facilitation arrives with the Release 1 and 2 stories; the logic that already
exists lives in ``agilina_agent.domain.facilitation`` and is tested without a
room or audio.
"""

import asyncio

import httpx
from livekit.agents import JobContext, WorkerOptions, WorkerPermissions, cli
from livekit.protocol.models import TrackSource

from agilina_agent.application.ports import SpeechSynthesizer
from agilina_agent.infrastructure.http_agilina_api import REQUEST_TIMEOUT, HttpAgilinaApi
from agilina_agent.infrastructure.livekit_ceremony_broadcaster import LiveKitCeremonyBroadcaster
from agilina_agent.infrastructure.logging_setup import configure_logging, get_logger
from agilina_agent.infrastructure.pending_results import PendingResults
from agilina_agent.infrastructure.settings import Settings, get_settings
from agilina_agent.infrastructure.speaches_transcriber import SpeachesTranscriber
from agilina_agent.infrastructure.speech_synthesizers import (
    ElevenLabsSynthesizer,
    RecordingSynthesizer,
)
from agilina_agent.infrastructure.worker_tokens import KeycloakWorkerTokens
from agilina_agent.presentation.room_job import RoomJob
from agilina_shared.enums import Language

logger = get_logger(__name__)


def agilina_api(settings: Settings) -> HttpAgilinaApi:
    client = httpx.AsyncClient(timeout=REQUEST_TIMEOUT)
    tokens = KeycloakWorkerTokens(
        keycloak_url=settings.keycloak_url,
        realm_prefix=settings.tenant_realm_prefix,
        client_id=settings.keycloak_worker_client,
        secret_of=settings.worker_secret,
        client=client,
    )
    return HttpAgilinaApi(
        base_url=settings.api_public_url,
        token_for=tokens.token_for,
        pending=PendingResults(settings.agent_pending_dir),
        client=client,
    )


async def resend_pending(settings: Settings) -> None:
    api = agilina_api(settings)
    try:
        await api.resend_pending()
    finally:
        await api.close()


def speech_synthesizer(settings: Settings, ctx: JobContext) -> SpeechSynthesizer:
    """The real voice with an ElevenLabs key; without it the simulated one, so the
    ceremony also runs locally and in the tests."""
    api_key = settings.elevenlabs_api_key.get_secret_value()
    if not api_key:
        return RecordingSynthesizer()
    synthesizer = ElevenLabsSynthesizer(
        ctx.room,
        api_key=api_key,
        model=settings.elevenlabs_model,
        voice_by_language={
            Language.ES: settings.elevenlabs_voice_es,
            Language.EN: settings.elevenlabs_voice_en,
        },
    )
    ctx.add_shutdown_callback(synthesizer.close)
    return synthesizer


async def entrypoint(ctx: JobContext) -> None:
    """Runs once per ceremony, in its own subprocess: wires the job here."""
    settings = get_settings()
    configure_logging(settings.log_level)

    api = agilina_api(settings)
    transcriber = SpeachesTranscriber(
        settings.stt_url, model=settings.stt_model, vocabulary=settings.stt_vocabulary
    )
    ctx.add_shutdown_callback(api.close)
    ctx.add_shutdown_callback(transcriber.close)
    job = RoomJob(
        api=api,
        synthesizer=speech_synthesizer(settings, ctx),
        transcriber=transcriber,
        default_language=settings.default_language,
        broadcaster_for=LiveKitCeremonyBroadcaster,
    )
    await job.run(ctx)


def worker_options(settings: Settings) -> WorkerOptions:
    """Registers without agent_name (automatic dispatch) and with least privilege:
    listen, speak through the microphone source (where the voice is published), publish
    its state attribute and use the data channel, which answering the room controls (an
    RPC) and publishing the ceremony state need (AGI-65); no camera or screen.
    WorkerPermissions offers no roomAdmin, so the agent never gets it."""
    return WorkerOptions(
        entrypoint_fnc=entrypoint,
        ws_url=settings.livekit_url,
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
        permissions=WorkerPermissions(
            can_publish=True,
            can_publish_sources=[TrackSource.MICROPHONE],
            can_subscribe=True,
            can_publish_data=True,
            can_update_metadata=True,
            hidden=False,
        ),
    )


def run() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    asyncio.run(resend_pending(settings))
    logger.info("Registering the worker in %s", settings.livekit_url or "(not configured)")

    cli.run_app(worker_options(settings))


__all__ = ["entrypoint", "run", "speech_synthesizer", "worker_options"]

if __name__ == "__main__":
    run()
