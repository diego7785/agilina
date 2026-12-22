"""What the agent does with a room control (AGI-65).

The order is fixed: the message must be a control of this version of the protocol, the agent
must have a roster to check it against, the sender (the identity LiveKit signed, never a field
of the message) must be in that roster and their role must allow the control. Only then does
the handler of that control run. A rejection is an answer with its reason, never an exception
towards the room.
"""

import logging
from collections.abc import Mapping

from agilina_agent.application.ports import ControlHandler
from agilina_agent.domain.control_authorization import ControlRejectedError, authorize
from agilina_shared.contract import CeremonyContext
from agilina_shared.room_protocol import (
    ControlOutcome,
    ControlType,
    InvalidControlError,
    RejectionReason,
    parse_control,
)

logger = logging.getLogger(__name__)


class ControlDispatcher:
    """One per room. ``context`` is ``None`` when the API did not hand it over: then there is
    no roster and no control is carried out. ``handlers`` say what each control does; a valid
    control with no handler is ``not_available`` (each story registers its own: AGI-71, AGI-73,
    AGI-78)."""

    def __init__(
        self,
        context: CeremonyContext | None,
        handlers: Mapping[ControlType, ControlHandler],
    ) -> None:
        self._context = context
        self._handlers = handlers

    async def dispatch(self, sender_identity: str, payload: str) -> ControlOutcome:
        try:
            control = parse_control(payload)
        except InvalidControlError as error:
            return self._rejected(sender_identity, None, error.reason)

        if self._context is None:
            return self._rejected(sender_identity, control.type, RejectionReason.NO_FACILITATION)

        try:
            sender = authorize(control.type, sender_identity, self._context.participants)
        except ControlRejectedError as error:
            return self._rejected(sender_identity, control.type, error.reason)

        handler = self._handlers.get(control.type)
        if handler is None:
            return self._rejected(sender_identity, control.type, RejectionReason.NOT_AVAILABLE)

        try:
            await handler.handle(sender, control)
        except ControlRejectedError as error:
            return self._rejected(sender_identity, control.type, error.reason)
        logger.info("Control %s from %s accepted", control.type, sender_identity)
        return ControlOutcome.accepted()

    @staticmethod
    def _rejected(
        sender_identity: str, control_type: ControlType | None, reason: RejectionReason
    ) -> ControlOutcome:
        # The type and the reason, never the payload: it is whatever a browser sent.
        logger.info(
            "Control %s from %s rejected: %s",
            control_type or "(unreadable)",
            sender_identity,
            reason,
        )
        return ControlOutcome.rejected(reason)
