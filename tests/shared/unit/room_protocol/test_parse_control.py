"""A control is read the same way on every agent: the version first, then the type and its
fields. Whatever does not fit is rejected with a reason the room can show (AGI-65, CA1)."""

import pytest

from agilina_shared.room_protocol import (
    ROOM_PROTOCOL_VERSION,
    ControlType,
    EndCeremony,
    EndTurn,
    InvalidControlError,
    ModalResponse,
    RejectionReason,
    StartDaily,
    parse_control,
)


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ('{"v": 1, "type": "start_daily"}', StartDaily(v=1, type=ControlType.START_DAILY)),
        ('{"v": 1, "type": "end_turn"}', EndTurn(v=1, type=ControlType.END_TURN)),
        ('{"v": 1, "type": "end_ceremony"}', EndCeremony(v=1, type=ControlType.END_CEREMONY)),
        (
            '{"v": 1, "type": "modal_response", "modal_id": "m-1", "answer": "still_talking"}',
            ModalResponse(
                v=1, type=ControlType.MODAL_RESPONSE, modal_id="m-1", answer="still_talking"
            ),
        ),
    ],
)
def test_each_control_of_the_protocol_is_understood(payload: str, expected: object) -> None:
    assert parse_control(payload) == expected


def test_a_sender_written_in_the_message_is_ignored() -> None:
    """The sender is the identity LiveKit signed, never a field: there is none to read."""
    control = parse_control('{"v": 1, "type": "end_ceremony", "sender": "someone-else"}')

    assert control == EndCeremony(v=1, type=ControlType.END_CEREMONY)
    assert "sender" not in control.model_dump()


@pytest.mark.parametrize("version", [0, 2, 99])
def test_another_version_of_the_protocol_is_unsupported(version: int) -> None:
    with pytest.raises(InvalidControlError) as raised:
        parse_control(f'{{"v": {version}, "type": "start_daily"}}')

    assert raised.value.reason is RejectionReason.UNSUPPORTED_VERSION


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        "",
        '["v", 1]',
        '{"type": "start_daily"}',
        '{"v": "1", "type": "start_daily"}',
        '{"v": true, "type": "start_daily"}',
        '{"v": 1}',
        '{"v": 1, "type": "dance"}',
        '{"v": 1, "type": "modal_response", "answer": "done"}',
        '{"v": 1, "type": "modal_response", "modal_id": "", "answer": "done"}',
        '{"v": 1, "type": "modal_response", "modal_id": "m-1", "answer": ""}',
        '{"v": 1, "type": "modal_response", "modal_id": "' + "x" * 65 + '", "answer": "done"}',
    ],
)
def test_a_message_that_is_not_a_control_is_invalid(payload: str) -> None:
    with pytest.raises(InvalidControlError) as raised:
        parse_control(payload)

    assert raised.value.reason is RejectionReason.INVALID_MESSAGE


def test_the_protocol_is_at_version_1() -> None:
    """Bumping it is a change both sides make together (docs/protocolo-sala.md)."""
    assert ROOM_PROTOCOL_VERSION == 1
