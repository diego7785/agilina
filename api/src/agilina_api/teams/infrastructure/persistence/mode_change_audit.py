"""How a change of a team's mode is written in ``audit_log`` and read back (HU-11)."""

from datetime import datetime
from uuid import UUID

from agilina_api.teams.application.dtos import ModeChangeRecord
from agilina_api.teams.infrastructure.persistence.orm_models import AuditLogRow
from agilina_shared.enums import OperationMode

MODE_CHANGED_ACTION = "team.mode_changed"
TEAM_ENTITY = "team"


def to_audit_row(change: ModeChangeRecord) -> AuditLogRow:
    return AuditLogRow(
        id=change.change_id,
        team_id=change.team_id,
        actor_user_id=change.changed_by,
        action=MODE_CHANGED_ACTION,
        entity_type=TEAM_ENTITY,
        entity_id=change.team_id,
        metadata_={"previous_mode": change.previous_mode.value, "mode": change.mode.value},
        occurred_at=change.changed_at,
    )


def to_record(
    *,
    change_id: UUID,
    team_id: UUID,
    changed_by: UUID | None,
    metadata: dict[str, str],
    changed_at: datetime,
) -> ModeChangeRecord:
    return ModeChangeRecord(
        change_id=change_id,
        team_id=team_id,
        previous_mode=OperationMode(metadata["previous_mode"]),
        mode=OperationMode(metadata["mode"]),
        changed_by=changed_by,
        changed_at=changed_at,
    )
