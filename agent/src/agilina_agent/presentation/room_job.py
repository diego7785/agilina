"""LiveKit job: what the worker does once per ceremony, in its own subprocess.

This is the driving adapter of the worker. It receives its collaborators from
the composition root (``main.py``) and never imports the infrastructure layer.

The room name says which tenant and ceremony it is (``parse_room_name``). Agilina
publishes its state in the ``agilina.state`` participant attribute, waits for the first
person and greets once per room. Without the context there is no facilitation: Agilina
says so in the room and the machine is never created (CA5).

On standby Agilina is subscribed to the audio but captures and transcribes nothing:
nothing said before the daily starts is transcribed, stored or logged. ``start_daily`` is
the only way into the daily (AGI-120). Today the development trigger calls it; the handler
of the ``start_daily`` room control will call the same method (AGI-71).
From then on each roster participant's microphone is transcribed (``LiveTranscription``)
and kept in a ``CeremonyRecord``. If the transcription service stops answering, Agilina
says so, publishes ``no_facilitation`` and the degraded phase, and the daily goes on
without her. When the job
ends, ``finish`` delivers the result once, with the whole transcript.

What Agilina could not say out loud is published in the ``agilina.text`` attribute so the
room shows it as text, and the ceremony goes on (AGI-69). It is cleared once the voice
is heard again, so the room never shows an old sentence.

The room controls arrive as the ``agilina.control`` RPC (AGI-65). The sender is the
``caller_identity`` LiveKit puts from the signed token, the only identity the agent reads;
the ``ControlDispatcher`` checks it against the roster and answers with the outcome. With the
context, the agent sends the state of the ceremony to everyone once it is in and to each
person who joins after, on the ``agilina.ceremony`` topic.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime

from livekit import rtc
from livekit.agents import AutoSubscribe, JobContext

from agilina_agent.application.control_dispatcher import ControlDispatcher
from agilina_agent.application.errors import ContextUnavailableError, SpeechUnavailableError
from agilina_agent.application.live_transcription import LiveTranscription
from agilina_agent.application.ports import (
    AgilinaApi,
    CeremonyBroadcaster,
    ControlHandler,
    SpeechCapture,
    SpeechSynthesizer,
    Transcriber,
)
from agilina_agent.domain.ceremony_record import CeremonyRecord
from agilina_agent.domain.facilitation import ActionNotAllowedError, FacilitationMachine
from agilina_shared.contract import CeremonyContext
from agilina_shared.enums import Language, TeamRole
from agilina_shared.i18n import render_text
from agilina_shared.room_name import parse_room_name
from agilina_shared.room_protocol import CONTROL_METHOD, ControlType

logger = logging.getLogger(__name__)

# Participant attribute the room screen reads: a contract between the agent and the web.
STATE_ATTRIBUTE = "agilina.state"
# Same contract: the last sentence Agilina could not say, or empty.
TEXT_ATTRIBUTE = "agilina.text"
NO_FACILITATION = "no_facilitation"
STANDBY = "standby"

# How long the end of the job waits for the final text of the segments already sent. It
# must fit, with the delivery, in LiveKit's shutdown_process_timeout (10 s by default).
FINALS_GRACE_SECONDS = 3.0


def _utc_now() -> datetime:
    return datetime.now(UTC)


class RoomJob:
    def __init__(
        self,
        api: AgilinaApi,
        synthesizer: SpeechSynthesizer,
        transcriber: Transcriber,
        default_language: Language,
        *,
        broadcaster_for: Callable[[rtc.Room], CeremonyBroadcaster],
        handlers: Mapping[ControlType, ControlHandler] | None = None,
        capture: SpeechCapture,
        now: Callable[[], datetime] = _utc_now,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        dev_start_after: float | None = None,
    ) -> None:
        self._api = api
        self._synthesizer = synthesizer
        # Neither is used on standby: they only listen once someone starts the daily.
        self._transcriber = transcriber
        self._capture = capture
        self._default_language = default_language
        self._now = now
        self._monotonic = monotonic
        self._sleep = sleep
        self._dev_start_after = dev_start_after
        self._tenant: str | None = None
        # The facilitation of this room, for AGI-62; None while there is no context.
        self.machine: FacilitationMachine | None = None
        # Both exist only once the daily started.
        self.record: CeremonyRecord | None = None
        self.live: LiveTranscription | None = None
        self._showing_text = False
        self._finished = False
        self._broadcaster_for = broadcaster_for
        # Empty until the stories of each control register theirs (AGI-71, AGI-73, AGI-78).
        self._handlers: Mapping[ControlType, ControlHandler] = handlers or {}
        self._dispatcher: ControlDispatcher | None = None
        self._broadcaster: CeremonyBroadcaster | None = None
        # Sends scheduled from LiveKit's synchronous callbacks, kept so none is collected.
        self._sending: set[asyncio.Task[None]] = set()

    async def run(self, ctx: JobContext) -> None:
        await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
        logger.info("Agilina joined room %s", ctx.room.name)

        context = await self._context_of(ctx.room.name)
        state = NO_FACILITATION if context is None else STANDBY
        await ctx.room.local_participant.set_attributes({STATE_ATTRIBUTE: state})
        if context is not None:
            self.machine = FacilitationMachine(context)

        # Also without the context: the controls are then answered with no_facilitation.
        self._dispatcher = ControlDispatcher(context, self._handlers)
        ctx.room.local_participant.register_rpc_method(CONTROL_METHOD, self._on_control)
        if self.machine is not None:
            self._broadcaster = self._broadcaster_for(ctx.room)
            ctx.room.on("participant_connected", self._on_participant_connected)
            ctx.room.on("participant_disconnected", self._on_participant_disconnected)
            # Those already in the room got here first: they get the state now.
            await self._broadcaster.publish_state(self.machine.snapshot())

        # Awaited once, not on every participant_connected: one greeting per room.
        await ctx.wait_for_participant()
        if context is None:
            text = render_text("context_unavailable", self._default_language)
            await self.say(ctx, text, self._default_language)
            return

        text = render_text(
            "standby_greeting",
            context.language,
            day=context.sprint_day,
            total=context.sprint_total_days,
        )
        await self.say(ctx, text, context.language)

        if self._dev_start_after is not None:
            await self._start_by_development_trigger(ctx, context, self._dev_start_after)

    async def start_daily(self, ctx: JobContext, room_identity: str) -> None:
        """Starts the daily on behalf of ``room_identity``, as the roster allows.

        From here on the microphone of every roster participant in the room, and of those
        who join later, is transcribed. A sender the roster does not allow, or a second
        start, changes nothing.
        """
        if self.machine is None:
            logger.warning("Room %s has no context: the daily cannot start", ctx.room.name)
            return
        try:
            greeting = self.machine.start(room_identity)
        except ActionNotAllowedError as refusal:
            logger.warning("The daily of room %s was not started: %s", ctx.room.name, refusal)
            return

        context = self.machine.context
        record = CeremonyRecord(context, self._now())
        self.record = record
        self.live = LiveTranscription(
            self._transcriber,
            self._capture,
            record,
            context.language,
            daily_started=self._monotonic(),
            monotonic=self._monotonic,
            on_unavailable=lambda detail: self._on_transcription_unavailable(ctx, detail),
        )
        logger.info("The daily of room %s started", ctx.room.name)
        for identity in list(ctx.room.remote_participants):
            self._follow(identity)
        await self._broadcast_state()
        await self.say(ctx, greeting, context.language)

    async def finish(self) -> None:
        """Delivers the result of the daily, once, when the job ends.

        A daily that never started delivers nothing: standby stores nothing. The API
        adapter keeps the result on disk before sending it, so one cut off here is resent
        at the next start of the worker. Nothing raises out of here: the clients still
        have to close.
        """
        if self._finished or self.live is None or self.record is None or self._tenant is None:
            return
        self._finished = True
        await self.live.stop(FINALS_GRACE_SECONDS)
        result = self.record.result(self._now())
        try:
            await self._api.deliver_result(self._tenant, result)
        except Exception as error:
            # Never the payload: it is the transcript.
            logger.error(
                "The result of ceremony %s was not delivered (%s)",
                result.ceremony_id,
                type(error).__name__,
            )

    async def say(self, ctx: JobContext, text: str, language: Language) -> None:
        """Says a sentence in the room or, if the voice does not come out, shows it as text."""
        try:
            await self._synthesizer.synthesize(text, language)
        except SpeechUnavailableError:
            await ctx.room.local_participant.set_attributes({TEXT_ATTRIBUTE: text})
            self._showing_text = True
            return
        if self._showing_text:
            await ctx.room.local_participant.set_attributes({TEXT_ATTRIBUTE: ""})
            self._showing_text = False

    async def _start_by_development_trigger(
        self, ctx: JobContext, context: CeremonyContext, wait: float
    ) -> None:
        admin = next((p for p in context.participants if p.role is TeamRole.ADMIN), None)
        if admin is None:
            logger.warning("Development trigger: the roster has no Admin to start the daily")
            return
        await self._sleep(wait)
        logger.warning(
            "Development trigger: starting the daily of room %s on behalf of the Admin",
            ctx.room.name,
        )
        await self.start_daily(ctx, admin.room_identity)

    async def _on_transcription_unavailable(self, ctx: JobContext, detail: str) -> None:
        """Degraded mode: Agilina says so, the room shows «Sin facilitación» and the daily
        goes on without her until the room closes."""
        if self.machine is None or self.record is None:
            return
        text = self.machine.degrade(detail)
        self.record.degraded(self._now(), detail)
        await ctx.room.local_participant.set_attributes({STATE_ATTRIBUTE: NO_FACILITATION})
        await self._broadcast_state()
        await self.say(ctx, text, self.machine.context.language)

    def _on_participant_connected(self, participant: rtc.RemoteParticipant) -> None:
        """Whoever joins late gets the state of the ceremony, only them, and is transcribed
        if the daily already started."""
        task = asyncio.create_task(self._send_state_to(participant.identity))
        self._sending.add(task)
        task.add_done_callback(self._sending.discard)
        self._follow(participant.identity)

    def _on_participant_disconnected(self, participant: rtc.RemoteParticipant) -> None:
        if self.live is not None:
            self.live.unfollow(participant.identity)

    def _follow(self, room_identity: str) -> None:
        """Only roster members, and only once the daily started: an agent or anyone else
        in the room is never captured, so their audio never reaches the service."""
        if self.record is None or self.live is None:
            return
        if self.record.joined(room_identity):
            self.live.follow(room_identity)

    async def _on_control(self, data: rtc.RpcInvocationData) -> str:
        """The ``agilina.control`` RPC. Only registered once the dispatcher exists."""
        assert self._dispatcher is not None
        outcome = await self._dispatcher.dispatch(data.caller_identity, data.payload)
        return outcome.to_json()

    async def _send_state_to(self, identity: str) -> None:
        assert self.machine is not None and self._broadcaster is not None
        await self._broadcaster.publish_state(self.machine.snapshot(), to=identity)

    async def _broadcast_state(self) -> None:
        """Everyone in the room gets the new state of the ceremony."""
        if self.machine is not None and self._broadcaster is not None:
            await self._broadcaster.publish_state(self.machine.snapshot())

    async def _context_of(self, room_name: str) -> CeremonyContext | None:
        ceremony = parse_room_name(room_name)
        if ceremony is None:
            logger.error("Room %s is not named after a ceremony: no facilitation", room_name)
            return None

        tenant, ceremony_id = ceremony
        self._tenant = tenant
        try:
            return await self._api.get_context(tenant, ceremony_id)
        except ContextUnavailableError:
            logger.error("No context for room %s: no facilitation", room_name)
            return None
