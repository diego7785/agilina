"""``JobScheduler`` on APScheduler: triggers, ids and arguments of the stored jobs."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from agilina_api.bootstrap.scheduled_jobs import RUNNER_REFERENCE, run_scheduled_job
from agilina_api.shared.application.scheduling.errors import InvalidScheduleError
from agilina_api.shared.infrastructure.scheduler import ApSchedulerJobScheduler
from tests.api.builders import JOB_ID, NOW, TASK, JobSpecBuilder
from tests.api.doubles import FakeClock


@pytest.fixture
async def scheduler() -> AsyncIterator[AsyncIOScheduler]:
    """Started but paused: jobs are stored with their next run, and none fires."""
    started = AsyncIOScheduler(jobstores={"default": MemoryJobStore()}, timezone="UTC")
    started.start(paused=True)
    yield started
    started.shutdown(wait=False)


@pytest.fixture
def jobs(scheduler: AsyncIOScheduler) -> ApSchedulerJobScheduler:
    return ApSchedulerJobScheduler(scheduler, FakeClock(), RUNNER_REFERENCE)


def test_a_one_off_job_is_stored_to_call_the_runner_with_plain_arguments(scheduler, jobs):
    job = JobSpecBuilder().for_tenant("acme").with_payload(ceremony_id="c-1").build()

    first_run = jobs.schedule(job)

    stored = scheduler.get_job(JOB_ID)
    assert first_run == stored.next_run_time == job.schedule.instant
    assert stored.func is run_scheduled_job
    assert stored.name == TASK
    assert stored.kwargs == {
        "job_id": JOB_ID,
        "task": TASK,
        "attempt": 1,
        "tenant": "acme",
        "payload": {"ceremony_id": "c-1"},
    }
    assert jobs.next_run_of(JOB_ID) == first_run


def test_a_crontab_first_runs_at_its_next_match_after_now(jobs):
    assert jobs.schedule(JobSpecBuilder().every("0 6 * * *").build()) == datetime(
        2026, 10, 5, 6, 0, tzinfo=UTC
    )


def test_a_crontab_is_read_in_its_zone(jobs):
    first_run = jobs.schedule(JobSpecBuilder().every("0 9 * * *", "America/Bogota").build())

    assert first_run == datetime(2026, 10, 4, 14, 0, tzinfo=UTC)  # 9:00 in Bogotá, UTC-5


def test_a_later_attempt_is_a_job_of_its_own_and_leaves_the_schedule_alone(scheduler, jobs):
    jobs.schedule(JobSpecBuilder().every("0 6 * * *").build())
    retry_at = NOW + timedelta(minutes=1)

    jobs.schedule(JobSpecBuilder().at(retry_at).build(), attempt=2)

    retry = scheduler.get_job(f"{JOB_ID}#attempt-2")
    assert retry.next_run_time == retry_at
    assert retry.kwargs["attempt"] == 2 and retry.kwargs["job_id"] == JOB_ID
    assert jobs.next_run_of(JOB_ID) == datetime(2026, 10, 5, 6, 0, tzinfo=UTC)


def test_scheduling_the_same_id_again_replaces_the_job(scheduler, jobs):
    jobs.schedule(JobSpecBuilder().build())
    later = NOW + timedelta(hours=5)

    jobs.schedule(JobSpecBuilder().at(later).build())

    assert [job.next_run_time for job in scheduler.get_jobs()] == [later]


def test_a_job_that_is_not_scheduled_has_no_next_run(jobs):
    assert jobs.next_run_of("tests.nothing") is None


@pytest.mark.parametrize(
    ("expression", "timezone"),
    [("61 * * * *", "UTC"), ("0 6 * * mon-xyz", "UTC"), ("0 6 * * *", "Mars/Olympus_Mons")],
)
def test_a_crontab_or_a_zone_the_scheduler_cannot_read_is_refused(jobs, expression, timezone):
    with pytest.raises(InvalidScheduleError, match="Invalid crontab or time zone"):
        jobs.schedule(JobSpecBuilder().every(expression, timezone).build())


def test_a_crontab_that_never_fires_is_refused(jobs, scheduler):
    with pytest.raises(InvalidScheduleError, match="never fires"):
        jobs.schedule(JobSpecBuilder().every("0 0 30 2 *").build())  # the 30th of February

    assert scheduler.get_jobs() == []
