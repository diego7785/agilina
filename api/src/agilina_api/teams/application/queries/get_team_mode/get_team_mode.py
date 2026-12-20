from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class GetTeamMode:
    team_id: UUID
