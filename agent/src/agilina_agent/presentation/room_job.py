"""LiveKit job: what the worker does once per ceremony, in its own subprocess.

This is the driving adapter of the worker. It receives its collaborators from
the composition root (``main.py``) and never imports the infrastructure layer.

The room name says which tenant and ceremony it is (``parse_room_name``). Agilina
publishes its state in the ``agilina.state`` participant attribute, waits for the first
person and greets once per room. Without the context there is no facilitation: Agilina
says so in the room and the machine is never created (CA5).

On standby Agilina is subscribed to the audio but never calls the transcriber: nothing
said before the ceremony starts is transcribed, stored or logged.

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
from collections.abc import Callable, Mapping

from livekit import rtc
from livekit.agents import AutoSubscribe, JobContext

from agilina_agent.application.control_dispatcher import ControlDispatcher
from agilina_agent.application.errors import ContextUnavailableError, SpeechUnavailableError
from agilina_agent.application.ports import (
    AgilinaApi,
    CeremonyBroadcaster,
    ControlHandler,
    SpeechSynthesizer,
    Transcriber,
)
from agilina_agent.domain.facilitation import FacilitationMachine
from agilina_shared.contract import CeremonyContext
from agilina_shared.enums import Language
from agilina_shared.i18n import render_text
from agilina_shared.room_name import parse_room_name
from agilina_shared.room_protocol import CONTROL_METHOD, ControlType

logger = logging.getLogger(__name__)

# Participant attribute the room screen reads: a contract between the agent and the web.
STATE_ATTRIBUTE = "agilina.state"
# Same contract: the last sentence Agilina could not say, or empty.
TEXT_ATTRIBUTE = "agilina.text"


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
    ) -> None:
        self._api = api
        self._synthesizer = synthesizer
        # Not called on standby: it only listens once someone starts the daily.
        self._transcriber = transcriber
        self._default_language = default_language
        # The facilitation of this room, for AGI-62; None while there is no context.
        self.machine: FacilitationMachine | None = None
        self._showing_text = False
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
        state = "no_facilitation" if context is None else "standby"
        await ctx.room.local_participant.set_attributes({STATE_ATTRIBUTE: state})
        if context is not None:
            self.machine = FacilitationMachine(context)

        # Also without the context: the controls are then answered with no_facilitation.
        self._dispatcher = ControlDispatcher(context, self._handlers)
        ctx.room.local_participant.register_rpc_method(CONTROL_METHOD, self._on_control)
        if self.machine is not None:
            self._broadcaster = self._broadcaster_for(ctx.room)
            ctx.room.on("participant_connected", self._on_participant_connected)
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

    async def _on_control(self, data: rtc.RpcInvocationData) -> str:
        """The ``agilina.control`` RPC. Only registered once the dispatcher exists."""
        assert self._dispatcher is not None
        outcome = await self._dispatcher.dispatch(data.caller_identity, data.payload)
        return outcome.to_json()

    def _on_participant_connected(self, participant: rtc.RemoteParticipant) -> None:
        """Whoever joins late gets the state of the ceremony, only them."""
        task = asyncio.create_task(self._send_state_to(participant.identity))
        self._sending.add(task)
        task.add_done_callback(self._sending.discard)

    async def _send_state_to(self, identity: str) -> None:
        assert self.machine is not None and self._broadcaster is not None
        await self._broadcaster.publish_state(self.machine.snapshot(), to=identity)

    async def _context_of(self, room_name: str) -> CeremonyContext | None:
        ceremony = parse_room_name(room_name)
        if ceremony is None:
            logger.error("Room %s is not named after a ceremony: no facilitation", room_name)
            return None

        tenant, ceremony_id = ceremony
        try:
            return await self._api.get_context(tenant, ceremony_id)
        except ContextUnavailableError:
            logger.error("No context for room %s: no facilitation", room_name)
            return None
