from dataclasses import dataclass
from uuid import UUID

from agilina_api.shared_kernel import DomainEvent
from agilina_shared.enums import OperationMode


@dataclass(frozen=True, kw_only=True)
class TeamModeChanged(DomainEvent):
    """An admin moved the team from one mode to the other (HU-11)."""

    team_id: UUID
    changed_by: UUID
    previous_mode: OperationMode
    mode: OperationMode
