"""The mode of a team against a real PostgreSQL: the change and its record are written in one
transaction in ``audit_log`` and read back, most recent first (HU-11)."""

from datetime import timedelta

import pytest
from sqlalchemy import text

from agilina_api.teams.application.commands.change_team_mode import ChangeTeamMode
from agilina_api.teams.domain.errors import ModeChangeDuringActiveSprintError
from agilina_shared.enums import OperationMode
from tests.api.builders import NOW, SprintBuilder, TeamBuilder
from tests.api.integration.support import stored_sprint, stored_team, stored_user
from tests.api.integration.world import World

pytestmark = pytest.mark.integration


async def _atlas(session_factory):
    ana = await stored_user(session_factory)
    team = await stored_team(session_factory, TeamBuilder().with_admin(ana.id))
    return team, ana.id


async def _stored_mode(engine, team_id):
    async with engine.connect() as connection:
        row = await connection.execute(
            text("SELECT mode::text FROM team WHERE id = :id"), {"id": team_id}
        )
        return row.scalar_one()


async def test_the_mode_and_its_record_are_stored_and_read_back(session_factory, engine):
    team, ana = await _atlas(session_factory)
    world = World(session_factory)

    await world.change_mode.handle(ChangeTeamMode(team.id, OperationMode.AUTONOMOUS, ana))

    assert await _stored_mode(engine, team.id) == "autonomous"
    [change] = await world.mode_changes.list_for_team(team.id)
    assert (change.previous_mode, change.mode) == (OperationMode.SUPPORT, OperationMode.AUTONOMOUS)
    assert (change.changed_by, change.changed_at) == (ana, NOW)
    assert change.team_id == team.id


async def test_the_history_is_most_recent_first_and_only_the_teams_own(session_factory):
    team, ana = await _atlas(session_factory)
    other = await stored_team(session_factory, TeamBuilder().with_admin(ana))
    world = World(session_factory)
    await world.change_mode.handle(ChangeTeamMode(team.id, OperationMode.AUTONOMOUS, ana))
    await world.change_mode.handle(ChangeTeamMode(other.id, OperationMode.AUTONOMOUS, ana))
    world.clock.advance(days=21)
    await world.change_mode.handle(ChangeTeamMode(team.id, OperationMode.SUPPORT, ana))

    changes = await world.mode_changes.list_for_team(team.id)

    assert [c.mode for c in changes] == [OperationMode.SUPPORT, OperationMode.AUTONOMOUS]
    assert changes[0].changed_at == NOW + timedelta(days=21)


async def test_a_team_that_never_changed_has_no_history(session_factory):
    team, _ = await _atlas(session_factory)

    assert await World(session_factory).mode_changes.list_for_team(team.id) == ()


async def test_with_an_active_sprint_neither_the_mode_nor_a_record_is_stored(
    session_factory, engine
):
    team, ana = await _atlas(session_factory)
    await stored_sprint(session_factory, SprintBuilder().for_team(team))
    world = World(session_factory)

    with pytest.raises(ModeChangeDuringActiveSprintError):
        await world.change_mode.handle(ChangeTeamMode(team.id, OperationMode.AUTONOMOUS, ana))

    assert await _stored_mode(engine, team.id) == "support"
    assert await world.mode_changes.list_for_team(team.id) == ()


async def test_the_record_keeps_the_change_when_its_author_is_deleted(session_factory, engine):
    team, ana = await _atlas(session_factory)
    world = World(session_factory)
    await world.change_mode.handle(ChangeTeamMode(team.id, OperationMode.AUTONOMOUS, ana))
    async with engine.begin() as connection:
        await connection.execute(text("UPDATE audit_log SET actor_user_id = NULL"))

    [change] = await world.mode_changes.list_for_team(team.id)

    assert change.changed_by is None
