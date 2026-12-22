"""The start-up of the scheduler on the real catalog: what a restart interrupted is recovered,
the test job is scheduled at its fixed time and the scheduler starts."""

from datetime import UTC, datetime, timedelta

import pytest

from agilina_api.bootstrap import scheduled_jobs
from agilina_api.bootstrap.scheduling import start_scheduler
from agilina_api.shared.application.scheduling import JobRunStatus
from agilina_api.shared.application.scheduling.commands.recover_interrupted_runs import (
    INTERRUPTED,
)
from agilina_api.shared.application.scheduling.heartbeat_task import (
    HEARTBEAT_JOB_ID,
    HEARTBEAT_TASK,
)
from agilina_api.shared.infrastructure.clock import SystemClock
from agilina_api.shared.infrastructure.scheduler import SqlJobRunLog, SqlJobRunQueries
from agilina_api.shared.infrastructure.settings import get_settings
from tests.api.builders import JobRunRecordBuilder

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def no_runner_left_behind(monkeypatch):
    monkeypatch.setattr(scheduled_jobs, "_runner", None)


async def test_the_start_recovers_interrupted_runs_and_schedules_the_heartbeat(
    platform_databases, scheduler_catalog, monkeypatch
):
    monkeypatch.setenv("AGILINA_SCHEDULER_HEARTBEAT_CRON", "30 5 * * *")
    get_settings.cache_clear()
    interrupted = (
        JobRunRecordBuilder()
        .of_job(HEARTBEAT_JOB_ID)
        .of_task(HEARTBEAT_TASK)
        .due_at(datetime.now(UTC) - timedelta(minutes=3))
        .build()
    )
    await SqlJobRunLog(scheduler_catalog).add_running(interrupted, interrupted.scheduled_for)

    scheduler = await start_scheduler(get_settings(), scheduler_catalog, SystemClock())
    try:
        assert scheduler.running
        stored_next_run = scheduler.get_job(HEARTBEAT_JOB_ID).next_run_time
        assert scheduler.get_job(f"{HEARTBEAT_JOB_ID}#attempt-2") is not None
    finally:
        scheduler.shutdown(wait=False)

    views = await SqlJobRunQueries(scheduler_catalog).list_runs(None, HEARTBEAT_JOB_ID, 10)
    by_status = {view.status: view for view in views}
    assert by_status[JobRunStatus.FAILED].error == INTERRUPTED
    heartbeat = next(view for view in views if view.attempt == 1 and view.status.value == "pending")
    assert (heartbeat.scheduled_for.hour, heartbeat.scheduled_for.minute) == (5, 30)
    assert heartbeat.scheduled_for == stored_next_run
    assert scheduled_jobs._runner is not None  # noqa: SLF001 - installed before the start
