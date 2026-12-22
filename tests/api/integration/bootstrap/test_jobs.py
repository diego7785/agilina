"""``make jobs`` reads the log of the catalog."""

from datetime import timedelta

import pytest

from agilina_api.bootstrap.jobs import list_jobs
from agilina_api.shared.application.scheduling import JobRunStatus
from agilina_api.shared.application.scheduling.queries.list_job_runs import ListJobRuns
from agilina_api.shared.infrastructure.scheduler import SqlJobRunLog
from tests.api.builders import NOW, JobRunRecordBuilder

pytestmark = pytest.mark.integration


async def test_the_command_reads_the_attempts_in_the_catalog(platform_databases, scheduler_catalog):
    log = SqlJobRunLog(scheduler_catalog)
    pending = JobRunRecordBuilder().due_at(NOW + timedelta(hours=1)).build()
    await log.add_pending(pending)

    views = await list_jobs(platform_databases.settings, ListJobRuns())

    assert [(view.run_id, view.status) for view in views] == [
        (pending.run_id, JobRunStatus.PENDING)
    ]
