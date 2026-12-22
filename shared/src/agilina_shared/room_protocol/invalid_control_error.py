from typing import Literal

from agilina_shared.room_protocol.rejection_reason import RejectionReason


class InvalidControlError(Exception):
    """The payload is not a control this version of the protocol understands."""

    def __init__(
        self,
        reason: Literal[RejectionReason.INVALID_MESSAGE, RejectionReason.UNSUPPORTED_VERSION],
    ) -> None:
        super().__init__(reason.value)
        self.reason = reason
