"""Consulting the state of the jobs (criterion 5)."""

from agilina_api.shared.application.scheduling import JobRunStatus
from agilina_api.shared.application.scheduling.queries.list_job_runs import (
    DEFAULT_LIMIT,
    ListJobRuns,
    ListJobRunsHandler,
)
from tests.api.builders import JobRunViewBuilder
from tests.api.doubles import FakeJobRunQueries


async def test_the_state_shows_pending_completed_and_failed_attempts():
    views = (
        JobRunViewBuilder().pending().build(),
        JobRunViewBuilder().build(),
        JobRunViewBuilder().failed("RuntimeError: boom").build(),
    )
    queries = FakeJobRunQueries(*views)

    assert await ListJobRunsHandler(queries).handle(ListJobRuns()) == views
    assert queries.asked == [(None, None, DEFAULT_LIMIT)]


async def test_the_state_can_be_narrowed_to_a_status_and_a_job():
    queries = FakeJobRunQueries()

    await ListJobRunsHandler(queries).handle(
        ListJobRuns(status=JobRunStatus.FAILED, job_id="scheduler.heartbeat", limit=5)
    )

    assert queries.asked == [(JobRunStatus.FAILED, "scheduler.heartbeat", 5)]
