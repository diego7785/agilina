from typing import Literal

from agilina_shared.room_protocol.control_message import ControlMessage
from agilina_shared.room_protocol.control_type import ControlType


class StartDaily(ControlMessage):
    type: Literal[ControlType.START_DAILY]
