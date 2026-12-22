"""The answer to a control: what the room reads to tell the person what happened."""

import json

import pytest
from pydantic import ValidationError

from agilina_shared.room_protocol import ROOM_PROTOCOL_VERSION, ControlOutcome, RejectionReason


def test_an_accepted_control_answers_without_a_reason() -> None:
    assert json.loads(ControlOutcome.accepted().to_json()) == {"v": 1, "outcome": "accepted"}


@pytest.mark.parametrize("reason", list(RejectionReason))
def test_a_rejection_carries_its_reason(reason: RejectionReason) -> None:
    assert json.loads(ControlOutcome.rejected(reason).to_json()) == {
        "v": 1,
        "outcome": "rejected",
        "reason": reason.value,
    }


def test_it_speaks_the_current_version_of_the_protocol() -> None:
    assert ControlOutcome.accepted().v == ROOM_PROTOCOL_VERSION


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [("rejected", None), ("accepted", RejectionReason.NOT_IN_ROSTER)],
)
def test_a_reason_goes_with_a_rejection_and_only_with_one(
    outcome: str, reason: RejectionReason | None
) -> None:
    with pytest.raises(ValidationError):
        ControlOutcome.model_validate({"outcome": outcome, "reason": reason})
