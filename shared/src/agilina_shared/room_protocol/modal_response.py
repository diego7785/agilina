from typing import Literal

from pydantic import Field

from agilina_shared.room_protocol.control_message import ControlMessage
from agilina_shared.room_protocol.control_type import ControlType


class ModalResponse(ControlMessage):
    type: Literal[ControlType.MODAL_RESPONSE]
    modal_id: str = Field(min_length=1, max_length=64)
    answer: str = Field(
        min_length=1,
        max_length=64,
        description="One of the options of that modal; the story that opens it checks which.",
    )
