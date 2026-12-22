"""Registering a job with its time expression (criterion 1) leaves its first attempt pending
in the log (criterion 2)."""

from datetime import timedelta

import pytest

from agilina_api.shared.application.scheduling import JobRunStatus, RetryPolicy
from agilina_api.shared.application.scheduling.commands.schedule_job import (
    ScheduleJob,
    ScheduleJobHandler,
)
from agilina_api.shared.application.scheduling.dtos import RegisteredTask
from agilina_api.shared.application.scheduling.errors import UnknownTaskError
from tests.api.builders import NOW, TASK, JobSpecBuilder, next_id
from tests.api.doubles import FakeJobScheduler, FakeTaskCatalog, InMemoryJobRunLog, RecordingTask

TOMORROW_AT_SIX = NOW.replace(hour=6) + timedelta(days=1)


@pytest.fixture
def scheduler() -> FakeJobScheduler:
    return FakeJobScheduler(cron_first_run=TOMORROW_AT_SIX)


@pytest.fixture
def log() -> InMemoryJobRunLog:
    return InMemoryJobRunLog()


@pytest.fixture
def handler(scheduler: FakeJobScheduler, log: InMemoryJobRunLog) -> ScheduleJobHandler:
    tasks = FakeTaskCatalog({TASK: RegisteredTask(RecordingTask())})
    return ScheduleJobHandler(tasks, scheduler, log, new_id=next_id)


async def test_a_one_off_job_is_scheduled_and_left_pending_at_its_time(handler, scheduler, log):
    job = JobSpecBuilder().for_tenant("acme").with_payload(ceremony_id="c-1").build()

    first_run = await handler.handle(ScheduleJob(job))

    assert scheduler.scheduled == [(job, 1)]
    [pending] = log.of_job(job.job_id)
    assert first_run == pending.record.scheduled_for == job.schedule.instant
    assert pending.status is JobRunStatus.PENDING
    assert (pending.record.attempt, pending.record.max_attempts) == (1, 3)
    assert (pending.record.tenant, pending.record.payload) == ("acme", {"ceremony_id": "c-1"})


async def test_a_recurring_job_is_left_pending_at_its_first_run(handler, log):
    job = JobSpecBuilder().every("0 6 * * *").build()

    assert await handler.handle(ScheduleJob(job)) == TOMORROW_AT_SIX
    assert [row.record.scheduled_for for row in log.of_job(job.job_id)] == [TOMORROW_AT_SIX]


async def test_scheduling_the_same_job_again_replaces_its_pending_attempt(handler, scheduler, log):
    await handler.handle(ScheduleJob(JobSpecBuilder().build()))
    later = NOW + timedelta(hours=3)

    await handler.handle(ScheduleJob(JobSpecBuilder().at(later).build()))

    assert [row.record.scheduled_for for row in log.of_job(JobSpecBuilder().job_id)] == [later]
    assert len(scheduler.scheduled) == 2  # the scheduler replaces the job by its id


async def test_the_attempts_follow_the_policy_of_the_task(scheduler, log):
    policy = RetryPolicy(delays=(timedelta(seconds=10),))
    tasks = FakeTaskCatalog({TASK: RegisteredTask(RecordingTask(), policy)})
    handler = ScheduleJobHandler(tasks, scheduler, log, new_id=next_id)

    await handler.handle(ScheduleJob(JobSpecBuilder().build()))

    [pending] = log.of_job(JobSpecBuilder().job_id)
    assert pending.record.max_attempts == 2


async def test_a_job_of_a_task_nobody_knows_is_refused(handler, scheduler, log):
    with pytest.raises(UnknownTaskError, match="tests.unknown"):
        await handler.handle(ScheduleJob(JobSpecBuilder().of_task("tests.unknown").build()))

    assert scheduler.scheduled == []
    assert log.rows == {}
