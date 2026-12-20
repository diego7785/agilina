"""ChangeTeamMode: an admin moves the team between support and autonomous, unless it has a sprint
in progress, and the change is recorded with who made it and when (HU-11)."""

import logging

import pytest

from agilina_api.teams.application.commands.change_team_mode import (
    ChangeTeamMode,
    ChangeTeamModeHandler,
)
from agilina_api.teams.domain.errors import ModeChangeDuringActiveSprintError, TeamNotFoundError
from agilina_shared.enums import OperationMode
from tests.api.builders import NOW, TeamBuilder, next_id
from tests.api.doubles import FakeActiveSprints, FakeClock, FakeTeamsUnitOfWork


class Scenario:
    """Ana is the admin of Atlas, which starts in support mode."""

    def __init__(self) -> None:
        self.ana = next_id()
        self.uow = FakeTeamsUnitOfWork()
        self.change_id = next_id()
        self.handler = ChangeTeamModeHandler(
            lambda: self.uow, FakeClock(), new_id=lambda: self.change_id
        )

    async def a_team(self):
        return await TeamBuilder().with_admin(self.ana).saved_in(self.uow.teams)

    def command(self, team_id, mode: OperationMode) -> ChangeTeamMode:
        return ChangeTeamMode(team_id=team_id, mode=mode, requested_by=self.ana)


@pytest.fixture
def scenario() -> Scenario:
    return Scenario()


async def test_the_mode_changes_and_the_change_is_recorded_in_the_same_transaction(scenario):
    team = await scenario.a_team()

    await scenario.handler.handle(scenario.command(team.id, OperationMode.AUTONOMOUS))

    assert scenario.uow.teams.teams[team.id].mode is OperationMode.AUTONOMOUS
    [record] = scenario.uow.mode_changes.records
    assert (record.change_id, record.team_id) == (scenario.change_id, team.id)
    assert (record.previous_mode, record.mode) == (OperationMode.SUPPORT, OperationMode.AUTONOMOUS)
    assert (record.changed_by, record.changed_at) == (scenario.ana, NOW)
    assert scenario.uow.committed is True


async def test_a_team_can_go_back_to_support(scenario):
    team = await scenario.a_team()
    await scenario.handler.handle(scenario.command(team.id, OperationMode.AUTONOMOUS))

    await scenario.handler.handle(scenario.command(team.id, OperationMode.SUPPORT))

    assert scenario.uow.teams.teams[team.id].mode is OperationMode.SUPPORT
    assert [r.mode for r in scenario.uow.mode_changes.records] == [
        OperationMode.AUTONOMOUS,
        OperationMode.SUPPORT,
    ]


async def test_with_a_sprint_in_progress_nothing_changes_and_nothing_is_recorded(scenario):
    team = await scenario.a_team()
    scenario.uow.active_sprints = FakeActiveSprints({team.id})

    with pytest.raises(ModeChangeDuringActiveSprintError):
        await scenario.handler.handle(scenario.command(team.id, OperationMode.AUTONOMOUS))

    assert scenario.uow.teams.teams[team.id].mode is OperationMode.SUPPORT
    assert scenario.uow.mode_changes.records == []
    assert scenario.uow.teams.saved == [] and scenario.uow.committed is False


async def test_the_sprint_blocks_even_the_mode_the_team_already_has(scenario):
    team = await scenario.a_team()
    scenario.uow.active_sprints = FakeActiveSprints({team.id})

    with pytest.raises(ModeChangeDuringActiveSprintError):
        await scenario.handler.handle(scenario.command(team.id, OperationMode.SUPPORT))


async def test_asking_for_the_current_mode_changes_and_records_nothing(scenario):
    team = await scenario.a_team()

    await scenario.handler.handle(scenario.command(team.id, OperationMode.SUPPORT))

    assert scenario.uow.mode_changes.records == []
    assert scenario.uow.teams.saved == [] and scenario.uow.committed is False


async def test_a_team_that_does_not_exist_is_refused(scenario):
    with pytest.raises(TeamNotFoundError):
        await scenario.handler.handle(scenario.command(next_id(), OperationMode.AUTONOMOUS))

    assert scenario.uow.mode_changes.records == []


async def test_the_change_is_logged_with_who_made_it(scenario, caplog):
    team = await scenario.a_team()

    with caplog.at_level(logging.INFO):
        await scenario.handler.handle(scenario.command(team.id, OperationMode.AUTONOMOUS))

    assert f"user {scenario.ana} changed the mode from support to autonomous" in caplog.text
