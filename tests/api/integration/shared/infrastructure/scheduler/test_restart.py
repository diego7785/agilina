"""The real scheduler over its store in PostgreSQL: a pending job survives a restart and runs
when the service is back (criterion 3 and the DoD), and a failure is retried by the policy
and recorded (criterion 4).

APScheduler only knows the real clock, so these tests wait real time: a second or two, with
a ceiling so a broken scheduler fails the test instead of hanging the suite.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import pytest
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from agilina_api.bootstrap import scheduled_jobs
from agilina_api.bootstrap.scheduling import Scheduling, build_scheduling
from agilina_api.shared.application.scheduling import JobRunStatus, RetryPolicy
from agilina_api.shared.application.scheduling.commands.recover_interrupted_runs import (
    RecoverInterruptedRuns,
)
from agilina_api.shared.application.scheduling.commands.schedule_job import ScheduleJob
from agilina_api.shared.application.scheduling.dtos import JobRunView, RegisteredTask
from agilina_api.shared.application.scheduling.queries.list_job_runs import ListJobRuns
from agilina_api.shared.infrastructure.clock import SystemClock
from agilina_api.shared.infrastructure.scheduler import InMemoryTaskCatalog, create_scheduler
from tests.api.builders import JobSpecBuilder
from tests.api.doubles import RecordingTask

pytestmark = pytest.mark.integration

PROBE = "tests.probe"
CEILING = timedelta(seconds=15)


@pytest.fixture(autouse=True)
def no_runner_left_behind(monkeypatch):
    monkeypatch.setattr(scheduled_jobs, "_runner", None)


def _service(
    platform_databases, sessions, task: RecordingTask, policy: RetryPolicy
) -> tuple[AsyncIOScheduler, Scheduling]:
    """What one start of the API builds: a scheduler on the catalog and its use cases."""
    scheduler = create_scheduler(platform_databases.settings)
    tasks = InMemoryTaskCatalog({PROBE: RegisteredTask(task, policy)})
    scheduling = build_scheduling(scheduler, sessions, SystemClock(), tasks)
    scheduled_jobs.install(scheduling.run_scheduled_job)
    return scheduler, scheduling


async def _until(
    scheduling: Scheduling, job_id: str, done: Callable[[tuple[JobRunView, ...]], bool]
) -> tuple[JobRunView, ...]:
    deadline = datetime.now(UTC) + CEILING
    while True:
        views = await scheduling.list_job_runs.handle(ListJobRuns(job_id=job_id))
        if done(views):
            return views
        assert datetime.now(UTC) < deadline, f"the job never got there: {views}"
        await asyncio.sleep(0.1)


def _completed(views: tuple[JobRunView, ...]) -> bool:
    return any(view.status is JobRunStatus.COMPLETED for view in views)


async def _stopped(scheduler: AsyncIOScheduler, body: Callable[[], Awaitable[object]]) -> object:
    try:
        return await body()
    finally:
        scheduler.shutdown(wait=False)


async def test_a_pending_job_survives_a_restart_and_runs_when_the_service_is_back(
    platform_databases, scheduler_catalog
):
    task = RecordingTask()
    first, scheduling = _service(platform_databases, scheduler_catalog, task, RetryPolicy())
    first.start()
    due = datetime.now(UTC) + timedelta(seconds=1)
    job = JobSpecBuilder().with_id("tests.restart").of_task(PROBE).at(due)
    await scheduling.schedule_job.handle(
        ScheduleJob(job.for_tenant("acme").with_payload(n=1).build())
    )
    first.shutdown(wait=False)  # the service stops before the job is due...

    await asyncio.sleep(1.5)  # ...and its time passes while it is down
    assert task.calls == []

    second, scheduling = _service(platform_databases, scheduler_catalog, task, RetryPolicy())
    await scheduling.recover_interrupted_runs.handle(RecoverInterruptedRuns())
    second.start()
    views = await _stopped(second, lambda: _until(scheduling, "tests.restart", _completed))

    assert task.calls == [("acme", {"n": 1})]
    [view] = views
    assert view.status is JobRunStatus.COMPLETED
    assert view.scheduled_for == due
    assert view.started_at is not None and view.started_at >= due


async def test_a_failing_job_is_retried_by_its_policy_and_its_failure_is_recorded(
    platform_databases, scheduler_catalog
):
    task = RecordingTask(ConnectionError("Microsoft Graph did not answer"))
    policy = RetryPolicy(delays=(timedelta(milliseconds=300),))
    scheduler, scheduling = _service(platform_databases, scheduler_catalog, task, policy)
    scheduler.start()
    due = datetime.now(UTC) + timedelta(milliseconds=300)
    await scheduling.schedule_job.handle(
        ScheduleJob(JobSpecBuilder().with_id("tests.retry").of_task(PROBE).at(due).build())
    )

    views = await _stopped(scheduler, lambda: _until(scheduling, "tests.retry", _completed))

    retry, failure = views
    assert (failure.attempt, failure.status) == (1, JobRunStatus.FAILED)
    assert failure.error == "ConnectionError: Microsoft Graph did not answer"
    assert failure.retry_at == retry.scheduled_for
    assert (retry.attempt, retry.max_attempts, retry.status) == (2, 2, JobRunStatus.COMPLETED)
    assert len(task.calls) == 2
