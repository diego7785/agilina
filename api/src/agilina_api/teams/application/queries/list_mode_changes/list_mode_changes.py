from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class ListModeChanges:
    team_id: UUID
