from typing import Literal

from agilina_shared.room_protocol.control_message import ControlMessage
from agilina_shared.room_protocol.control_type import ControlType


class EndTurn(ControlMessage):
    type: Literal[ControlType.END_TURN]
