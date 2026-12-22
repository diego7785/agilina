"""Running a due job: its state is recorded (criteria 1 and 2) and a failure is retried by
the policy and recorded (criterion 4)."""

from datetime import timedelta

import pytest

from agilina_api.shared.application.scheduling import JobRunStatus, RetryPolicy
from agilina_api.shared.application.scheduling.commands.run_scheduled_job import (
    MAX_ERROR_LENGTH,
    RunScheduledJob,
    RunScheduledJobHandler,
)
from agilina_api.shared.application.scheduling.dtos import RegisteredTask
from agilina_api.shared.application.scheduling.errors import PermanentJobError
from agilina_api.shared.application.scheduling.schedules import AtInstant
from tests.api.builders import JOB_ID, NOW, TASK, JobRunRecordBuilder, next_id
from tests.api.doubles import (
    FakeClock,
    FakeJobScheduler,
    FakeTaskCatalog,
    InMemoryJobRunLog,
    RecordingTask,
)


@pytest.fixture
def task() -> RecordingTask:
    return RecordingTask()


@pytest.fixture
def scheduler() -> FakeJobScheduler:
    return FakeJobScheduler()


@pytest.fixture
def log() -> InMemoryJobRunLog:
    return InMemoryJobRunLog()


def _handler(
    task: RecordingTask,
    log: InMemoryJobRunLog,
    scheduler: FakeJobScheduler,
    policy: RetryPolicy | None = None,
) -> RunScheduledJobHandler:
    registered = RegisteredTask(task) if policy is None else RegisteredTask(task, policy)
    tasks = FakeTaskCatalog({TASK: registered})
    return RunScheduledJobHandler(tasks, log, scheduler, FakeClock(), new_id=next_id)


async def test_a_due_job_runs_its_task_and_its_pending_attempt_ends_completed(task, log, scheduler):
    pending = JobRunRecordBuilder().due_at(NOW).for_tenant("acme").build()
    await log.add_pending(pending)

    await _handler(task, log, scheduler).handle(
        RunScheduledJob(JOB_ID, TASK, 1, "acme", {"ceremony_id": "c-1"})
    )

    assert task.calls == [("acme", {"ceremony_id": "c-1"})]
    [row] = log.of_job(JOB_ID)
    assert row.record.run_id == pending.run_id
    assert (row.status, row.started_at, row.finished_at) == (JobRunStatus.COMPLETED, NOW, NOW)


async def test_a_job_with_no_pending_attempt_is_recorded_when_it_fires(task, log, scheduler):
    await _handler(task, log, scheduler).handle(RunScheduledJob(JOB_ID, TASK))

    [row] = log.of_job(JOB_ID)
    assert row.status is JobRunStatus.COMPLETED
    assert (row.record.scheduled_for, row.record.attempt, row.record.max_attempts) == (NOW, 1, 3)


async def test_a_failure_is_recorded_and_retried_a_minute_later(log, scheduler):
    task = RecordingTask(RuntimeError("Slack did not answer"))

    await _handler(task, log, scheduler).handle(
        RunScheduledJob(JOB_ID, TASK, 1, "acme", {"ceremony_id": "c-1"})
    )

    retry_at = NOW + timedelta(minutes=1)
    failed, retry = log.of_job(JOB_ID)
    assert failed.status is JobRunStatus.FAILED
    assert failed.error == "RuntimeError: Slack did not answer"
    assert failed.retry_at == retry_at
    assert retry.status is JobRunStatus.PENDING
    assert (retry.record.attempt, retry.record.scheduled_for) == (2, retry_at)
    [(job, attempt)] = scheduler.scheduled
    assert (job.job_id, job.task, job.schedule, attempt) == (JOB_ID, TASK, AtInstant(retry_at), 2)
    assert (job.tenant, job.payload) == ("acme", {"ceremony_id": "c-1"})


async def test_the_second_attempt_takes_its_pending_row_and_waits_five_minutes_if_it_fails(
    log, scheduler
):
    pending = JobRunRecordBuilder().attempt_number(2).due_at(NOW).build()
    await log.add_pending(pending)

    await _handler(RecordingTask(ConnectionError("down")), log, scheduler).handle(
        RunScheduledJob(JOB_ID, TASK, attempt=2)
    )

    assert log.rows[pending.run_id].status is JobRunStatus.FAILED
    assert log.rows[pending.run_id].retry_at == NOW + timedelta(minutes=5)
    assert [attempt for _, attempt in scheduler.scheduled] == [3]


async def test_a_failure_on_the_last_attempt_leaves_the_job_failed_for_good(log, scheduler):
    await _handler(RecordingTask(RuntimeError("boom")), log, scheduler).handle(
        RunScheduledJob(JOB_ID, TASK, attempt=3)
    )

    [row] = log.of_job(JOB_ID)
    assert (row.status, row.retry_at) == (JobRunStatus.FAILED, None)
    assert scheduler.scheduled == []


async def test_a_permanent_failure_is_not_retried(log, scheduler):
    task = RecordingTask(PermanentJobError("The Slack credential was revoked"))

    await _handler(task, log, scheduler).handle(RunScheduledJob(JOB_ID, TASK))

    [row] = log.of_job(JOB_ID)
    assert row.error == "PermanentJobError: The Slack credential was revoked"
    assert row.retry_at is None
    assert scheduler.scheduled == []


async def test_a_job_of_a_task_nobody_knows_fails_without_retries(task, log, scheduler):
    await _handler(task, log, scheduler).handle(RunScheduledJob(JOB_ID, "tests.gone", attempt=2))

    [row] = log.of_job(JOB_ID)
    assert row.status is JobRunStatus.FAILED
    assert row.error == "UnknownTaskError: there is no task named tests.gone"
    assert (row.record.attempt, row.record.max_attempts, row.retry_at) == (2, 2, None)
    assert task.calls == []


async def test_the_retries_follow_the_policy_of_the_task(log, scheduler):
    policy = RetryPolicy(delays=(timedelta(seconds=10),))
    handler = _handler(RecordingTask(RuntimeError("boom")), log, scheduler, policy)

    await handler.handle(RunScheduledJob(JOB_ID, TASK))

    failed, retry = log.of_job(JOB_ID)
    assert failed.retry_at == retry.record.scheduled_for == NOW + timedelta(seconds=10)
    assert retry.record.max_attempts == 2


async def test_the_recorded_error_is_cut_short(log, scheduler):
    await _handler(RecordingTask(RuntimeError("x" * 2000)), log, scheduler).handle(
        RunScheduledJob(JOB_ID, TASK, attempt=3)
    )

    [row] = log.of_job(JOB_ID)
    assert row.error is not None and len(row.error) == MAX_ERROR_LENGTH


async def test_after_the_first_attempt_of_a_recurring_job_its_next_run_is_left_pending(
    task, log, scheduler
):
    tomorrow = NOW + timedelta(days=1)
    scheduler.next_runs[JOB_ID] = tomorrow

    await _handler(task, log, scheduler).handle(RunScheduledJob(JOB_ID, TASK))

    done, coming = log.of_job(JOB_ID)
    assert done.status is JobRunStatus.COMPLETED
    assert coming.status is JobRunStatus.PENDING
    assert (coming.record.attempt, coming.record.scheduled_for) == (1, tomorrow)


async def test_a_retry_does_not_leave_the_next_run_pending_again(task, log, scheduler):
    scheduler.next_runs[JOB_ID] = NOW + timedelta(days=1)

    await _handler(task, log, scheduler).handle(RunScheduledJob(JOB_ID, TASK, attempt=2))

    assert [row.record.attempt for row in log.of_job(JOB_ID)] == [2]
