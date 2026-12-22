"""The snapshot of the ceremony the room applies without reloading (AGI-65, CA5)."""

import json

import pytest
from pydantic import ValidationError

from agilina_shared.room_protocol import ROOM_PROTOCOL_VERSION, CeremonyPhase, CeremonyState


def test_outside_a_turn_it_says_so_with_a_null_turn() -> None:
    state = CeremonyState(phase=CeremonyPhase.WAITING)

    assert json.loads(state.to_json()) == {
        "v": 1,
        "type": "ceremony_state",
        "phase": "waiting",
        "turn": None,
    }


def test_during_a_turn_it_names_whoever_has_it() -> None:
    state = CeremonyState(phase=CeremonyPhase.IN_PROGRESS, turn="6f1c2a9e")

    assert json.loads(state.to_json()) == {
        "v": 1,
        "type": "ceremony_state",
        "phase": "in_progress",
        "turn": "6f1c2a9e",
    }


def test_it_speaks_the_current_version_of_the_protocol() -> None:
    assert CeremonyState(phase=CeremonyPhase.CLOSED).v == ROOM_PROTOCOL_VERSION


def test_an_unknown_field_is_a_bug_of_the_agent() -> None:
    with pytest.raises(ValidationError):
        CeremonyState.model_validate({"phase": "waiting", "extra": 1})
