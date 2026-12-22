"""An attempt a restart cut short is recorded as failed and tried again (criterion 3)."""

from datetime import timedelta

from agilina_api.shared.application.scheduling import JobRunStatus
from agilina_api.shared.application.scheduling.commands.recover_interrupted_runs import (
    INTERRUPTED,
    RecoverInterruptedRuns,
    RecoverInterruptedRunsHandler,
)
from agilina_api.shared.application.scheduling.dtos import RegisteredTask
from tests.api.builders import NOW, TASK, JobRunRecordBuilder, next_id
from tests.api.doubles import (
    FakeClock,
    FakeJobScheduler,
    FakeTaskCatalog,
    InMemoryJobRunLog,
    RecordingTask,
)


def _handler(log: InMemoryJobRunLog, scheduler: FakeJobScheduler) -> RecoverInterruptedRunsHandler:
    tasks = FakeTaskCatalog({TASK: RegisteredTask(RecordingTask())})
    return RecoverInterruptedRunsHandler(tasks, log, scheduler, FakeClock(), new_id=next_id)


async def test_an_interrupted_attempt_is_failed_and_its_next_attempt_scheduled():
    log, scheduler = InMemoryJobRunLog(), FakeJobScheduler()
    interrupted = JobRunRecordBuilder().due_at(NOW - timedelta(minutes=2)).build()
    await log.add_running(interrupted, NOW - timedelta(minutes=2))

    assert await _handler(log, scheduler).handle(RecoverInterruptedRuns()) == 1

    row = log.rows[interrupted.run_id]
    assert (row.status, row.error) == (JobRunStatus.FAILED, INTERRUPTED)
    assert row.retry_at == NOW + timedelta(minutes=1)
    assert [attempt for _, attempt in scheduler.scheduled] == [2]


async def test_an_interrupted_attempt_of_a_task_nobody_knows_is_not_retried():
    log, scheduler = InMemoryJobRunLog(), FakeJobScheduler()
    interrupted = JobRunRecordBuilder().of_task("tests.gone").build()
    await log.add_running(interrupted, NOW)

    await _handler(log, scheduler).handle(RecoverInterruptedRuns())

    assert log.rows[interrupted.run_id].retry_at is None
    assert scheduler.scheduled == []


async def test_with_nothing_running_nothing_changes():
    log, scheduler = InMemoryJobRunLog(), FakeJobScheduler()
    await log.add_pending(JobRunRecordBuilder().build())

    assert await _handler(log, scheduler).handle(RecoverInterruptedRuns()) == 0
    assert [row.status for row in log.rows.values()] == [JobRunStatus.PENDING]
