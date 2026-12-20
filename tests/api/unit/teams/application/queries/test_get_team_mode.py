"""GetTeamMode: the team's mode and its last change, what the change answers (HU-11)."""

from datetime import timedelta

import pytest

from agilina_api.teams.application.dtos import (
    MemberContact,
    ModeChanger,
    ModeChangeRecord,
    TeamView,
)
from agilina_api.teams.application.queries.get_team_mode import GetTeamMode, GetTeamModeHandler
from agilina_api.teams.domain.errors import TeamNotFoundError
from agilina_shared.enums import Language, OperationMode
from tests.api.builders import NOW, next_id
from tests.api.doubles import (
    FakeMemberContacts,
    FakeModeChangeLog,
    FakeModeChangeQueries,
    FakeTeamQueries,
)


def _handler(team_id, log, contacts=None):
    view = TeamView(
        team_id=team_id, name="Atlas", mode=OperationMode.AUTONOMOUS, language=Language.EN
    )
    return GetTeamModeHandler(
        FakeTeamQueries(views={team_id: view}),
        FakeModeChangeQueries(log),
        contacts or FakeMemberContacts(),
    )


async def test_a_team_that_never_changed_has_its_mode_and_no_last_change():
    team = next_id()

    view = await _handler(team, FakeModeChangeLog()).handle(GetTeamMode(team_id=team))

    assert (view.team_id, view.mode) == (team, OperationMode.AUTONOMOUS)
    assert view.changed_at is None and view.changed_by is None


async def test_the_last_change_says_when_and_who():
    team, ana = next_id(), next_id()
    log = FakeModeChangeLog()
    for days, mode in ((0, OperationMode.AUTONOMOUS), (21, OperationMode.SUPPORT)):
        log.records.append(
            ModeChangeRecord(
                change_id=next_id(),
                team_id=team,
                previous_mode=OperationMode.SUPPORT,
                mode=mode,
                changed_by=ana,
                changed_at=NOW + timedelta(days=days),
            )
        )
    contacts = FakeMemberContacts({ana: MemberContact(full_name="Ana Gil", email="a@x.test")})

    view = await _handler(team, log, contacts).handle(GetTeamMode(team_id=team))

    assert view.changed_at == NOW + timedelta(days=21)
    assert view.changed_by == ModeChanger(user_id=ana, full_name="Ana Gil")


async def test_a_last_change_whose_author_was_deleted_has_no_author():
    team = next_id()
    log = FakeModeChangeLog()
    log.records.append(
        ModeChangeRecord(
            change_id=next_id(),
            team_id=team,
            previous_mode=OperationMode.SUPPORT,
            mode=OperationMode.AUTONOMOUS,
            changed_by=None,
            changed_at=NOW,
        )
    )

    view = await _handler(team, log).handle(GetTeamMode(team_id=team))

    assert view.changed_at == NOW and view.changed_by is None


async def test_a_team_that_does_not_exist_is_refused():
    with pytest.raises(TeamNotFoundError):
        await _handler(next_id(), FakeModeChangeLog()).handle(GetTeamMode(team_id=next_id()))
