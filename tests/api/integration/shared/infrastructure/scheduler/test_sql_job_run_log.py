"""The log of the scheduler in PostgreSQL: every change of state is kept (criterion 2)."""

from datetime import timedelta

import pytest
from sqlalchemy import text

from agilina_api.shared.application.scheduling import JobRunStatus
from agilina_api.shared.infrastructure.scheduler import SqlJobRunLog
from tests.api.builders import JOB_ID, NOW, JobRunRecordBuilder, next_id

pytestmark = pytest.mark.integration


async def _row(sessions, run_id):
    async with sessions() as session:
        return (
            await session.execute(text("SELECT * FROM job_run WHERE id = :id"), {"id": run_id})
        ).one()


async def test_a_pending_attempt_is_claimed_and_completed(scheduler_catalog):
    log = SqlJobRunLog(scheduler_catalog)
    run = JobRunRecordBuilder().for_tenant("acme").with_payload(ceremony_id="c-1").build()
    await log.add_pending(run)

    assert await log.claim_pending(JOB_ID, 1, NOW) == run.run_id
    await log.complete(run.run_id, NOW + timedelta(seconds=3))

    row = await _row(scheduler_catalog, run.run_id)
    assert row.status == JobRunStatus.COMPLETED.value
    assert (row.started_at, row.finished_at) == (NOW, NOW + timedelta(seconds=3))
    assert (row.tenant, row.payload, row.error, row.retry_at) == (
        "acme",
        {"ceremony_id": "c-1"},
        None,
        None,
    )


async def test_the_oldest_pending_attempt_is_claimed_and_none_when_nothing_waits(
    scheduler_catalog,
):
    log = SqlJobRunLog(scheduler_catalog)
    later = JobRunRecordBuilder().due_at(NOW + timedelta(days=1)).build()
    sooner = JobRunRecordBuilder().due_at(NOW).build()
    await log.add_pending(later)
    await log.add_pending(sooner)

    assert await log.claim_pending(JOB_ID, 1, NOW) == sooner.run_id
    assert await log.claim_pending(JOB_ID, 2, NOW) is None


async def test_a_failure_keeps_its_error_and_when_it_is_retried(scheduler_catalog):
    log = SqlJobRunLog(scheduler_catalog)
    run = JobRunRecordBuilder().build()
    await log.add_running(run, NOW)

    await log.fail(run.run_id, NOW, "RuntimeError: boom", NOW + timedelta(minutes=1))

    row = await _row(scheduler_catalog, run.run_id)
    assert (row.status, row.error, row.retry_at) == (
        "failed",
        "RuntimeError: boom",
        NOW + timedelta(minutes=1),
    )


async def test_scheduling_again_discards_only_the_pending_first_attempt(scheduler_catalog):
    log = SqlJobRunLog(scheduler_catalog)
    done = JobRunRecordBuilder().due_at(NOW - timedelta(days=1)).build()
    await log.add_running(done, NOW - timedelta(days=1))
    await log.complete(done.run_id, NOW - timedelta(days=1))
    retry = JobRunRecordBuilder().attempt_number(2).due_at(NOW).build()
    await log.add_pending(retry)
    await log.add_pending(JobRunRecordBuilder().due_at(NOW + timedelta(hours=1)).build())
    replacement = JobRunRecordBuilder().due_at(NOW + timedelta(hours=2)).build()

    await log.replace_pending(replacement)

    async with scheduler_catalog() as session:
        ids = set((await session.execute(text("SELECT id FROM job_run"))).scalars())
    assert ids == {done.run_id, retry.run_id, replacement.run_id}


async def test_adding_the_same_attempt_at_the_same_time_twice_keeps_one(scheduler_catalog):
    log = SqlJobRunLog(scheduler_catalog)
    await log.add_pending(JobRunRecordBuilder().build())

    await log.add_pending(JobRunRecordBuilder().with_id(next_id()).build())

    async with scheduler_catalog() as session:
        assert (await session.execute(text("SELECT count(*) FROM job_run"))).scalar_one() == 1


async def test_the_attempts_left_running_are_found_with_their_arguments(scheduler_catalog):
    log = SqlJobRunLog(scheduler_catalog)
    running = JobRunRecordBuilder().for_tenant("ecomoda").with_payload(n=2, on=True).build()
    await log.add_running(running, NOW)
    await log.add_pending(JobRunRecordBuilder().of_job("tests.other").build())

    assert await log.running() == (running,)
