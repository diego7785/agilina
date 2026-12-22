"""Consulting the log of the scheduler in PostgreSQL (criterion 5)."""

from datetime import timedelta

import pytest

from agilina_api.shared.application.scheduling import JobRunStatus
from agilina_api.shared.infrastructure.scheduler import SqlJobRunLog, SqlJobRunQueries
from tests.api.builders import NOW, JobRunRecordBuilder

pytestmark = pytest.mark.integration


@pytest.fixture
async def runs(scheduler_catalog):
    """A completed attempt yesterday, a failed one retried now and the pending retry."""
    log = SqlJobRunLog(scheduler_catalog)
    completed = JobRunRecordBuilder().of_job("tests.a").due_at(NOW - timedelta(days=1)).build()
    await log.add_running(completed, completed.scheduled_for)
    await log.complete(completed.run_id, completed.scheduled_for)
    failed = JobRunRecordBuilder().of_job("tests.b").for_tenant("acme").due_at(NOW).build()
    await log.add_running(failed, NOW)
    await log.fail(failed.run_id, NOW, "RuntimeError: boom", NOW + timedelta(minutes=1))
    retry = (
        JobRunRecordBuilder()
        .of_job("tests.b")
        .for_tenant("acme")
        .attempt_number(2)
        .due_at(NOW + timedelta(minutes=1))
        .build()
    )
    await log.add_pending(retry)
    return completed, failed, retry


async def test_the_state_shows_every_attempt_the_latest_first(scheduler_catalog, runs):
    completed, failed, retry = runs

    views = await SqlJobRunQueries(scheduler_catalog).list_runs(None, None, 50)

    assert [view.run_id for view in views] == [retry.run_id, failed.run_id, completed.run_id]
    assert [view.status for view in views] == [
        JobRunStatus.PENDING,
        JobRunStatus.FAILED,
        JobRunStatus.COMPLETED,
    ]
    pending, failure, _ = views
    assert (pending.attempt, pending.max_attempts, pending.tenant) == (2, 3, "acme")
    assert (failure.error, failure.retry_at, failure.final) == (
        "RuntimeError: boom",
        NOW + timedelta(minutes=1),
        False,
    )
    assert failure.started_at == failure.finished_at == NOW


async def test_the_state_can_be_narrowed_to_a_status_a_job_and_a_number(scheduler_catalog, runs):
    completed, failed, retry = runs
    queries = SqlJobRunQueries(scheduler_catalog)

    assert [v.run_id for v in await queries.list_runs(JobRunStatus.FAILED, None, 50)] == [
        failed.run_id
    ]
    assert [v.run_id for v in await queries.list_runs(None, "tests.a", 50)] == [completed.run_id]
    assert [v.run_id for v in await queries.list_runs(None, None, 1)] == [retry.run_id]
    assert await queries.list_runs(JobRunStatus.RUNNING, "tests.b", 50) == ()
