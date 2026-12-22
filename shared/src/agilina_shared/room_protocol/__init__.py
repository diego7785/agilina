"""Protocol of the room: controls from the browsers to the agent, state and modals back.

Both directions ride on the connection browsers and agent already keep with LiveKit, so
nothing goes through the API and the worker listens on no port (AGI-65). The controls are
the payload of a LiveKit RPC to the agent; the state and the modals, messages on a data
channel topic. The web mirrors these types in TypeScript (``features/ceremonies/domain``):
a change here changes them there in the same commit. Documented in docs/protocolo-sala.md.
"""

from agilina_shared.room_protocol.ceremony_phase import CeremonyPhase
from agilina_shared.room_protocol.ceremony_state import CeremonyState
from agilina_shared.room_protocol.control import Control
from agilina_shared.room_protocol.control_outcome import ControlOutcome
from agilina_shared.room_protocol.control_type import ControlType
from agilina_shared.room_protocol.end_ceremony import EndCeremony
from agilina_shared.room_protocol.end_turn import EndTurn
from agilina_shared.room_protocol.invalid_control_error import InvalidControlError
from agilina_shared.room_protocol.modal import Modal
from agilina_shared.room_protocol.modal_kind import ModalKind
from agilina_shared.room_protocol.modal_response import ModalResponse
from agilina_shared.room_protocol.parse_control import parse_control
from agilina_shared.room_protocol.rejection_reason import RejectionReason
from agilina_shared.room_protocol.start_daily import StartDaily
from agilina_shared.room_protocol.version import (
    CEREMONY_TOPIC,
    CONTROL_METHOD,
    ROOM_PROTOCOL_VERSION,
)

__all__ = [
    "CEREMONY_TOPIC",
    "CONTROL_METHOD",
    "ROOM_PROTOCOL_VERSION",
    "CeremonyPhase",
    "CeremonyState",
    "Control",
    "ControlOutcome",
    "ControlType",
    "EndCeremony",
    "EndTurn",
    "InvalidControlError",
    "Modal",
    "ModalKind",
    "ModalResponse",
    "RejectionReason",
    "StartDaily",
    "parse_control",
]
