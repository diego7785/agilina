"""Any room control, told apart by its ``type`` (see ``ControlMessage``)."""

from typing import Annotated

from pydantic import Field

from agilina_shared.room_protocol.end_ceremony import EndCeremony
from agilina_shared.room_protocol.end_turn import EndTurn
from agilina_shared.room_protocol.modal_response import ModalResponse
from agilina_shared.room_protocol.start_daily import StartDaily

Control = Annotated[
    StartDaily | EndTurn | EndCeremony | ModalResponse,
    Field(discriminator="type"),
]
