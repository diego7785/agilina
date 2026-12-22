"""Who may send which room control: the sender must be in the roster of the ceremony and
their role must allow the control (AGI-65, CA3 and CA4). Nothing but the type of the control
is read from the message."""

import pytest

from agilina_agent.domain.control_authorization import (
    ALLOWED_ROLES,
    ControlRejectedError,
    authorize,
)
from agilina_shared.enums import TeamRole
from agilina_shared.room_protocol import ControlType, RejectionReason
from tests.shared.builders import ParticipantContextBuilder

ROLE_TABLE = [
    (ControlType.START_DAILY, TeamRole.ADMIN, True),
    (ControlType.START_DAILY, TeamRole.MEMBER, True),
    (ControlType.END_TURN, TeamRole.ADMIN, True),
    (ControlType.END_TURN, TeamRole.MEMBER, True),
    (ControlType.END_CEREMONY, TeamRole.ADMIN, True),
    (ControlType.END_CEREMONY, TeamRole.MEMBER, False),
    (ControlType.MODAL_RESPONSE, TeamRole.ADMIN, True),
    (ControlType.MODAL_RESPONSE, TeamRole.MEMBER, True),
]


def _roster() -> tuple[ParticipantContextBuilder, ParticipantContextBuilder]:
    return (
        ParticipantContextBuilder().named("Diego").as_admin().in_turn(1),
        ParticipantContextBuilder().named("Angélica").in_turn(2),
    )


@pytest.mark.parametrize(("control_type", "role", "allowed"), ROLE_TABLE)
def test_the_role_of_the_sender_decides_whether_the_control_goes_ahead(
    control_type: ControlType, role: TeamRole, allowed: bool
) -> None:
    admin, member = (builder.build() for builder in _roster())
    sender = admin if role is TeamRole.ADMIN else member

    if allowed:
        assert authorize(control_type, sender.room_identity, [admin, member]) == sender
    else:
        with pytest.raises(ControlRejectedError) as raised:
            authorize(control_type, sender.room_identity, [admin, member])
        assert raised.value.reason is RejectionReason.ROLE_NOT_ALLOWED


def test_the_role_table_covers_every_control_of_the_protocol() -> None:
    assert set(ALLOWED_ROLES) == set(ControlType)
    assert len(ROLE_TABLE) == len(ControlType) * len(TeamRole)


@pytest.mark.parametrize("control_type", list(ControlType))
@pytest.mark.parametrize(
    "outsider", ["not-invited-user", "agent-AJ_other", ""], ids=["person", "agent", "empty"]
)
def test_a_sender_outside_the_roster_is_rejected_whatever_the_control(
    control_type: ControlType, outsider: str
) -> None:
    roster = [builder.build() for builder in _roster()]

    with pytest.raises(ControlRejectedError) as raised:
        authorize(control_type, outsider, roster)

    assert raised.value.reason is RejectionReason.NOT_IN_ROSTER


def test_the_roster_is_matched_by_the_room_identity_not_by_the_name() -> None:
    admin, member = (builder.build() for builder in _roster())

    with pytest.raises(ControlRejectedError) as raised:
        authorize(ControlType.END_CEREMONY, admin.name, [admin, member])

    assert raised.value.reason is RejectionReason.NOT_IN_ROSTER
