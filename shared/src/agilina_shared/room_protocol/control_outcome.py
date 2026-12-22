from typing import Literal, Self

from pydantic import model_validator

from agilina_shared.room_protocol.rejection_reason import RejectionReason
from agilina_shared.room_protocol.room_message import RoomMessage


class ControlOutcome(RoomMessage):
    """The agent's answer to a control: the response of the ``agilina.control`` RPC.

    A rejection is an answer, not an RPC error: RPC errors are left for the transport (no agent,
    timeout), which the room tells apart.
    """

    v: Literal[1] = 1
    outcome: Literal["accepted", "rejected"]
    reason: RejectionReason | None = None

    @classmethod
    def accepted(cls) -> Self:
        return cls(outcome="accepted")

    @classmethod
    def rejected(cls, reason: RejectionReason) -> Self:
        return cls(outcome="rejected", reason=reason)

    @model_validator(mode="after")
    def _a_reason_only_for_a_rejection(self) -> Self:
        if (self.outcome == "rejected") != (self.reason is not None):
            raise ValueError("A rejection carries a reason and an acceptance does not")
        return self
