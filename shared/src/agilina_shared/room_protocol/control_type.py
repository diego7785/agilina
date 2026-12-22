from enum import StrEnum


class ControlType(StrEnum):
    """What a person can ask the agent to do from the room. A closed list: an unknown type
    is an invalid message, not a free-form request."""

    START_DAILY = "start_daily"
    END_TURN = "end_turn"
    END_CEREMONY = "end_ceremony"
    MODAL_RESPONSE = "modal_response"
