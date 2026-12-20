from agilina_api.teams.application.dtos import TeamModeView
from agilina_api.teams.application.ports.outbound import (
    MemberContactsDirectory,
    ModeChangeQueries,
    TeamQueries,
)
from agilina_api.teams.application.queries.build_mode_change_view import build_mode_change_view
from agilina_api.teams.application.queries.get_team_mode.get_team_mode import GetTeamMode
from agilina_api.teams.domain.errors import TeamNotFoundError


class GetTeamModeHandler:
    """The team's mode and its last change: what a command that changed it answers (CQRS:
    the command returns nothing, the route reads the result back)."""

    def __init__(
        self,
        teams: TeamQueries,
        changes: ModeChangeQueries,
        contacts: MemberContactsDirectory,
    ) -> None:
        self._teams = teams
        self._changes = changes
        self._contacts = contacts

    async def handle(self, query: GetTeamMode) -> TeamModeView:
        team = await self._teams.get_team(query.team_id)
        if team is None:
            raise TeamNotFoundError(f"Team {query.team_id} does not exist")
        records = await self._changes.list_for_team(query.team_id)
        if not records:
            return TeamModeView(
                team_id=team.team_id, mode=team.mode, changed_at=None, changed_by=None
            )
        last = records[0]
        contacts = await self._contacts.contacts_of(
            [] if last.changed_by is None else [last.changed_by]
        )
        view = build_mode_change_view(last, contacts)
        return TeamModeView(
            team_id=team.team_id,
            mode=team.mode,
            changed_at=view.changed_at,
            changed_by=view.changed_by,
        )
