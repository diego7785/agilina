"""ListModeChanges: the history of a team's mode, most recent first, with who made each change
(HU-11)."""

from datetime import timedelta

from agilina_api.teams.application.dtos import MemberContact, ModeChanger, ModeChangeRecord
from agilina_api.teams.application.queries.list_mode_changes import (
    ListModeChanges,
    ListModeChangesHandler,
)
from agilina_shared.enums import OperationMode
from tests.api.builders import NOW, next_id
from tests.api.doubles import FakeMemberContacts, FakeModeChangeLog, FakeModeChangeQueries


def _change(team_id, by, mode, at) -> ModeChangeRecord:
    other = OperationMode.SUPPORT if mode is OperationMode.AUTONOMOUS else OperationMode.AUTONOMOUS
    return ModeChangeRecord(
        change_id=next_id(),
        team_id=team_id,
        previous_mode=other,
        mode=mode,
        changed_by=by,
        changed_at=at,
    )


async def test_the_changes_come_most_recent_first_with_the_name_of_who_made_them():
    team, ana = next_id(), next_id()
    log = FakeModeChangeLog()
    log.records += [
        _change(team, ana, OperationMode.AUTONOMOUS, NOW),
        _change(team, ana, OperationMode.SUPPORT, NOW + timedelta(days=21)),
        _change(next_id(), ana, OperationMode.AUTONOMOUS, NOW),
    ]
    contacts = FakeMemberContacts({ana: MemberContact(full_name="Ana Gil", email="a@x.test")})

    views = await ListModeChangesHandler(FakeModeChangeQueries(log), contacts).handle(
        ListModeChanges(team_id=team)
    )

    assert [(v.previous_mode, v.mode, v.changed_at) for v in views] == [
        (OperationMode.AUTONOMOUS, OperationMode.SUPPORT, NOW + timedelta(days=21)),
        (OperationMode.SUPPORT, OperationMode.AUTONOMOUS, NOW),
    ]
    assert views[0].changed_by == ModeChanger(user_id=ana, full_name="Ana Gil")


async def test_an_account_that_no_longer_exists_has_no_name_and_a_deleted_one_no_author():
    team, gone = next_id(), next_id()
    log = FakeModeChangeLog()
    log.records += [
        _change(team, gone, OperationMode.AUTONOMOUS, NOW),
        _change(team, None, OperationMode.SUPPORT, NOW + timedelta(days=1)),
    ]

    views = await ListModeChangesHandler(FakeModeChangeQueries(log), FakeMemberContacts()).handle(
        ListModeChanges(team_id=team)
    )

    assert views[0].changed_by is None
    assert views[1].changed_by == ModeChanger(user_id=gone, full_name=None)


async def test_a_team_that_never_changed_its_mode_has_an_empty_history():
    views = await ListModeChangesHandler(FakeModeChangeQueries(), FakeMemberContacts()).handle(
        ListModeChanges(team_id=next_id())
    )

    assert views == ()
