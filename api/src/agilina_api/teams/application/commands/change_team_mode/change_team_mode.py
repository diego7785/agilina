from dataclasses import dataclass
from uuid import UUID

from agilina_shared.enums import OperationMode


@dataclass(frozen=True)
class ChangeTeamMode:
    team_id: UUID
    mode: OperationMode
    requested_by: UUID
    """The admin who asks: the change is recorded in their name."""
