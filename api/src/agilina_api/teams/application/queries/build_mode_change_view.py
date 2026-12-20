from collections.abc import Mapping
from uuid import UUID

from agilina_api.teams.application.dtos import (
    MemberContact,
    ModeChanger,
    ModeChangeRecord,
    ModeChangeView,
)


def build_mode_change_view(
    record: ModeChangeRecord, contacts: Mapping[UUID, MemberContact]
) -> ModeChangeView:
    """A stored change with the name of who made it, when identity still knows them."""
    changer = None
    if record.changed_by is not None:
        contact = contacts.get(record.changed_by)
        changer = ModeChanger(
            user_id=record.changed_by, full_name=contact.full_name if contact else None
        )
    return ModeChangeView(
        previous_mode=record.previous_mode,
        mode=record.mode,
        changed_at=record.changed_at,
        changed_by=changer,
    )
