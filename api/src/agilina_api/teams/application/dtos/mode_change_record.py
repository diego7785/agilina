from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from agilina_shared.enums import OperationMode


@dataclass(frozen=True)
class ModeChangeRecord:
    """One change of a team's mode, as it is stored (HU-11)."""

    change_id: UUID
    team_id: UUID
    previous_mode: OperationMode
    mode: OperationMode
    changed_by: UUID | None
    """``None`` once the account of who changed it no longer exists."""
    changed_at: datetime
