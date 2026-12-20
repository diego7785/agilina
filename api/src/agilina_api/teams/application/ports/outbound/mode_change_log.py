"""Port: where the changes of a team's mode are written (HU-11)."""

from typing import Protocol

from agilina_api.teams.application.dtos import ModeChangeRecord


class ModeChangeLog(Protocol):
    async def record(self, change: ModeChangeRecord) -> None:
        """Write the change in the transaction it is called in."""
        ...
