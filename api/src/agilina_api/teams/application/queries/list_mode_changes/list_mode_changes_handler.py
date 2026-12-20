from agilina_api.teams.application.dtos import ModeChangeView
from agilina_api.teams.application.ports.outbound import MemberContactsDirectory, ModeChangeQueries
from agilina_api.teams.application.queries.build_mode_change_view import build_mode_change_view
from agilina_api.teams.application.queries.list_mode_changes.list_mode_changes import (
    ListModeChanges,
)


class ListModeChangesHandler:
    """The history of the team's mode with the name of who made each change. It does not
    check who asks: the route lets only the team's admins get here."""

    def __init__(self, queries: ModeChangeQueries, contacts: MemberContactsDirectory) -> None:
        self._queries = queries
        self._contacts = contacts

    async def handle(self, query: ListModeChanges) -> tuple[ModeChangeView, ...]:
        records = await self._queries.list_for_team(query.team_id)
        contacts = await self._contacts.contacts_of(
            {record.changed_by for record in records if record.changed_by is not None}
        )
        return tuple(build_mode_change_view(record, contacts) for record in records)
