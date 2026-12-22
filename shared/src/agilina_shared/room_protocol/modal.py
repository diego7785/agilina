from typing import Literal

from pydantic import Field

from agilina_shared.room_protocol.modal_kind import ModalKind
from agilina_shared.room_protocol.room_message import RoomMessage


class Modal(RoomMessage):
    """A question the agent asks one person on screen, on the ``agilina.ceremony`` topic and
    only to them. The answer comes back as a ``modal_response`` control with the same id."""

    v: Literal[1] = 1
    type: Literal["modal"] = "modal"
    modal_id: str = Field(min_length=1, max_length=64)
    kind: ModalKind
