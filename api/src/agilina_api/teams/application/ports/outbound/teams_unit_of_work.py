"""One transaction around a teams command."""

from typing import Protocol

from agilina_api.shared.application.ports import UnitOfWork
from agilina_api.teams.application.ports.outbound.active_sprints import ActiveSprints
from agilina_api.teams.application.ports.outbound.mode_change_log import ModeChangeLog
from agilina_api.teams.domain.repositories import SprintRepository, TeamRepository


class TeamsUnitOfWork(UnitOfWork, Protocol):
    teams: TeamRepository
    sprints: SprintRepository
    active_sprints: ActiveSprints
    """Read inside the same transaction, after the team is loaded (and locked)."""
    mode_changes: ModeChangeLog
    """Written in the same transaction as the mode it records."""
