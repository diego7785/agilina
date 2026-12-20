import logging
from collections.abc import Callable
from uuid import UUID, uuid4

from agilina_api.shared.application.ports import Clock
from agilina_api.teams.application.commands.change_team_mode.change_team_mode import (
    ChangeTeamMode,
)
from agilina_api.teams.application.dtos import ModeChangeRecord
from agilina_api.teams.application.ports.outbound import TeamsUnitOfWork
from agilina_api.teams.domain.errors import ModeChangeDuringActiveSprintError, TeamNotFoundError
from agilina_api.teams.domain.events import TeamModeChanged

logger = logging.getLogger(__name__)


class ChangeTeamModeHandler:
    """It does not check who asks: the route lets only the team's admins get here.

    The sprint is not part of the ``Team`` aggregate, so the use case asks whether one is in
    progress, inside the same transaction and once the team is loaded (and locked), and
    refuses before touching the aggregate; it goes first, so the answer does not depend on
    which mode was asked for. The mode and the record of the change are saved in that one
    transaction: either both are, or neither. Asking for the mode the team already has
    changes nothing and records nothing.
    """

    def __init__(
        self,
        uow_factory: Callable[[], TeamsUnitOfWork],
        clock: Clock,
        new_id: Callable[[], UUID] = uuid4,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._new_id = new_id

    async def handle(self, command: ChangeTeamMode) -> None:
        async with self._uow_factory() as uow:
            team = await uow.teams.get(command.team_id)
            if team is None:
                raise TeamNotFoundError(f"Team {command.team_id} does not exist")
            if await uow.active_sprints.has_active_sprint(command.team_id):
                raise ModeChangeDuringActiveSprintError(
                    f"Team {command.team_id} has a sprint in progress"
                )
            team.change_mode(
                mode=command.mode, changed_by=command.requested_by, now=self._clock.now()
            )
            changes = [e for e in team.pull_events() if isinstance(e, TeamModeChanged)]
            for change in changes:
                await uow.mode_changes.record(
                    ModeChangeRecord(
                        change_id=self._new_id(),
                        team_id=change.team_id,
                        previous_mode=change.previous_mode,
                        mode=change.mode,
                        changed_by=change.changed_by,
                        changed_at=change.occurred_at,
                    )
                )
            if changes:
                await uow.teams.save(team)
                await uow.commit()
        for change in changes:
            logger.info(
                "Team %s: user %s changed the mode from %s to %s",
                change.team_id,
                change.changed_by,
                change.previous_mode,
                change.mode,
            )
