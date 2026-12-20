from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from agilina_api.teams.application.dtos.mode_changer import ModeChanger
from agilina_shared.enums import OperationMode


@dataclass(frozen=True)
class TeamModeView:
    """The team's mode and its last change; both ``None`` if it never changed (HU-11)."""

    team_id: UUID
    mode: OperationMode
    changed_at: datetime | None
    changed_by: ModeChanger | None
