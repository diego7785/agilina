"""What the agent does with a room control: read it, check the sender against the roster and
their role, and only then hand it to its handler (AGI-65). Every rejection is an answer with
its reason, and none reaches the handler."""

import json
import logging

import pytest

from agilina_agent.application.control_dispatcher import ControlDispatcher
from agilina_shared.contract import CeremonyContext, ParticipantContext
from agilina_shared.room_protocol import (
    ControlOutcome,
    ControlType,
    EndCeremony,
    ModalResponse,
    RejectionReason,
    StartDaily,
)
from tests.agent.doubles import RecordingControlHandler
from tests.shared.builders import CeremonyContextBuilder, ParticipantContextBuilder

START = '{"v": 1, "type": "start_daily"}'
END_CEREMONY = '{"v": 1, "type": "end_ceremony"}'


def _ceremony() -> tuple[CeremonyContext, ParticipantContext, ParticipantContext]:
    admin = ParticipantContextBuilder().named("Diego").as_admin().in_turn(1).build()
    member = ParticipantContextBuilder().named("Angélica").in_turn(2).build()
    return CeremonyContextBuilder().with_participants(admin, member).build(), admin, member


def _every_control_handled_by(
    handler: RecordingControlHandler,
) -> dict[ControlType, RecordingControlHandler]:
    return dict.fromkeys(ControlType, handler)


async def test_a_control_of_someone_in_the_roster_with_the_right_role_is_accepted() -> None:
    context, _, member = _ceremony()
    handler = RecordingControlHandler()
    dispatcher = ControlDispatcher(context, _every_control_handled_by(handler))

    outcome = await dispatcher.dispatch(member.room_identity, START)

    assert outcome == ControlOutcome.accepted()
    assert handler.handled == [(member, StartDaily(v=1, type=ControlType.START_DAILY))]


async def test_the_handler_receives_the_fields_of_the_control() -> None:
    context, admin, _ = _ceremony()
    handler = RecordingControlHandler()
    dispatcher = ControlDispatcher(context, _every_control_handled_by(handler))
    payload = '{"v": 1, "type": "modal_response", "modal_id": "m-1", "answer": "done"}'

    await dispatcher.dispatch(admin.room_identity, payload)

    assert handler.handled == [
        (admin, ModalResponse(v=1, type=ControlType.MODAL_RESPONSE, modal_id="m-1", answer="done"))
    ]


async def test_a_control_from_outside_the_roster_is_rejected() -> None:
    context, _, _ = _ceremony()
    handler = RecordingControlHandler()
    dispatcher = ControlDispatcher(context, _every_control_handled_by(handler))

    outcome = await dispatcher.dispatch("not-invited", START)

    assert outcome == ControlOutcome.rejected(RejectionReason.NOT_IN_ROSTER)
    assert handler.handled == []


async def test_a_control_the_role_does_not_allow_is_rejected() -> None:
    context, _, member = _ceremony()
    handler = RecordingControlHandler()
    dispatcher = ControlDispatcher(context, _every_control_handled_by(handler))

    outcome = await dispatcher.dispatch(member.room_identity, END_CEREMONY)

    assert outcome == ControlOutcome.rejected(RejectionReason.ROLE_NOT_ALLOWED)
    assert handler.handled == []


async def test_a_sender_written_in_the_message_does_not_replace_the_signed_one() -> None:
    """A member who claims to be the admin is still the member (CA2)."""
    context, admin, member = _ceremony()
    handler = RecordingControlHandler()
    dispatcher = ControlDispatcher(context, _every_control_handled_by(handler))
    spoofed = json.dumps(
        {"v": 1, "type": "end_ceremony", "sender": admin.room_identity, "name": admin.name}
    )

    rejected = await dispatcher.dispatch(member.room_identity, spoofed)
    accepted = await dispatcher.dispatch(admin.room_identity, spoofed)

    assert rejected == ControlOutcome.rejected(RejectionReason.ROLE_NOT_ALLOWED)
    assert accepted == ControlOutcome.accepted()
    assert handler.handled == [(admin, EndCeremony(v=1, type=ControlType.END_CEREMONY))]


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        ("not json", RejectionReason.INVALID_MESSAGE),
        ('{"v": 1, "type": "dance"}', RejectionReason.INVALID_MESSAGE),
        ('{"v": 2, "type": "start_daily"}', RejectionReason.UNSUPPORTED_VERSION),
    ],
)
async def test_a_message_that_is_not_a_control_is_rejected_before_looking_at_the_sender(
    payload: str, reason: RejectionReason
) -> None:
    handler = RecordingControlHandler()
    dispatcher = ControlDispatcher(_ceremony()[0], _every_control_handled_by(handler))

    outcome = await dispatcher.dispatch("not-invited", payload)

    assert outcome == ControlOutcome.rejected(reason)
    assert handler.handled == []


async def test_without_the_context_no_control_is_carried_out() -> None:
    handler = RecordingControlHandler()
    dispatcher = ControlDispatcher(None, _every_control_handled_by(handler))

    outcome = await dispatcher.dispatch("anyone", START)

    assert outcome == ControlOutcome.rejected(RejectionReason.NO_FACILITATION)
    assert handler.handled == []


async def test_a_valid_control_nobody_handles_yet_is_not_available() -> None:
    context, admin, _ = _ceremony()

    outcome = await ControlDispatcher(context, {}).dispatch(admin.room_identity, START)

    assert outcome == ControlOutcome.rejected(RejectionReason.NOT_AVAILABLE)


async def test_a_handler_can_reject_by_a_rule_of_state() -> None:
    context, admin, _ = _ceremony()
    handler = RecordingControlHandler(refusing=RejectionReason.NOT_AVAILABLE)
    dispatcher = ControlDispatcher(context, _every_control_handled_by(handler))

    outcome = await dispatcher.dispatch(admin.room_identity, START)

    assert outcome == ControlOutcome.rejected(RejectionReason.NOT_AVAILABLE)


async def test_a_rejection_is_logged_with_its_reason_but_never_the_payload(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    payload = '{"v": 1, "type": "end_ceremony", "secret": "do-not-log-me"}'
    context, _, member = _ceremony()

    await ControlDispatcher(context, {}).dispatch(member.room_identity, payload)
    await ControlDispatcher(context, {}).dispatch(member.room_identity, "garbage do-not-log-me")

    assert f"end_ceremony from {member.room_identity} rejected: role_not_allowed" in caplog.text
    assert "(unreadable)" in caplog.text
    assert "do-not-log-me" not in caplog.text
