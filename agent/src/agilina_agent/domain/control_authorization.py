"""Who may send which room control (AGI-65).

The controls reach the agent through LiveKit, not through the API, so this is the one place
that checks them during the ceremony. The sender is the identity LiveKit signed in the token;
nothing in the message is read but its type. The check is against the roster and roles the
agent received in the ceremony context (AGI-64), always on the internal role, never on the
label the team's mode shows.

These are the rules of the role only. A rule that depends on the state of the ceremony (only
your own turn, the last turn may close, the addressee of a modal) belongs to the story of
that control, which rejects with its own reason.
"""

from collections.abc import Iterable, Mapping
from types import MappingProxyType

from agilina_shared.contract import ParticipantContext
from agilina_shared.enums import TeamRole
from agilina_shared.room_protocol import ControlType, RejectionReason

_EVERYONE = frozenset(TeamRole)

ALLOWED_ROLES: Mapping[ControlType, frozenset[TeamRole]] = MappingProxyType(
    {
        # Anyone connected starts the daily, not only the Admin (AGI-71).
        ControlType.START_DAILY: _EVERYONE,
        # A member ends their own turn; that it is their own is a rule of state (AGI-73).
        ControlType.END_TURN: _EVERYONE,
        # Closing triggers the post-processing and cannot be undone (AGI-78).
        ControlType.END_CEREMONY: frozenset({TeamRole.ADMIN}),
        # Whoever the modal was sent to answers it; the story that opens it checks that.
        ControlType.MODAL_RESPONSE: _EVERYONE,
    }
)


class ControlRejectedError(Exception):
    """The agent does not carry out the control, for ``reason``."""

    def __init__(self, reason: RejectionReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


def find_participant(
    roster: Iterable[ParticipantContext], room_identity: str
) -> ParticipantContext | None:
    """The participant of the roster who joins the room as ``room_identity``, if any."""
    return next((p for p in roster if p.room_identity == room_identity), None)


def authorize(
    control_type: ControlType, sender_identity: str, roster: Iterable[ParticipantContext]
) -> ParticipantContext:
    """The participant who sent the control, if their role may perform it.

    Raises ``ControlRejectedError`` with ``not_in_roster`` (another agent or a person who was
    not invited included) or ``role_not_allowed``.
    """
    sender = find_participant(roster, sender_identity)
    if sender is None:
        raise ControlRejectedError(RejectionReason.NOT_IN_ROSTER)
    if sender.role not in ALLOWED_ROLES[control_type]:
        raise ControlRejectedError(RejectionReason.ROLE_NOT_ALLOWED)
    return sender
