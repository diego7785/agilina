"""Read side of the history of a team's mode (CQRS)."""

from typing import Protocol
from uuid import UUID

from agilina_api.teams.application.dtos import ModeChangeRecord


class ModeChangeQueries(Protocol):
    async def list_for_team(self, team_id: UUID) -> tuple[ModeChangeRecord, ...]:
        """The team's changes of mode, the most recent first; empty if there is none."""
        ...
