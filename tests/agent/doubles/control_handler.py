"""``ControlHandler`` in memory: what it was asked to do, and an optional refusal."""

from dataclasses import dataclass, field

from agilina_agent.domain.control_authorization import ControlRejectedError
from agilina_shared.contract import ParticipantContext
from agilina_shared.room_protocol import Control, RejectionReason


@dataclass
class RecordingControlHandler:
    """With ``refusing`` it rejects every control for that reason, like a rule of state."""

    refusing: RejectionReason | None = None
    handled: list[tuple[ParticipantContext, Control]] = field(default_factory=list)

    async def handle(self, sender: ParticipantContext, control: Control) -> None:
        if self.refusing is not None:
            raise ControlRejectedError(self.refusing)
        self.handled.append((sender, control))
