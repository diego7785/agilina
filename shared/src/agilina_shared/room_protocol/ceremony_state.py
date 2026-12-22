from typing import Literal

from pydantic import Field

from agilina_shared.room_protocol.ceremony_phase import CeremonyPhase
from agilina_shared.room_protocol.room_message import RoomMessage


class CeremonyState(RoomMessage):
    """The whole state of the ceremony, published on the ``agilina.ceremony`` topic.

    A snapshot, never a delta: whoever receives it replaces what they had. The agent sends it to
    everyone on each change and to each person who joins, so a late arrival has it too.
    """

    v: Literal[1] = 1
    type: Literal["ceremony_state"] = "ceremony_state"
    phase: CeremonyPhase
    turn: str | None = Field(
        default=None,
        description="room_identity of whoever has the turn; none outside a turn.",
    )

    def to_json(self) -> str:
        # ``turn: null`` is part of the snapshot: it says nobody has the turn.
        return self.model_dump_json()
