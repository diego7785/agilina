from typing import Protocol

from agilina_api.shared.application.scheduling.dtos import JobRunView
from agilina_api.shared.application.scheduling.job_run_status import JobRunStatus


class JobRunQueries(Protocol):
    """Read side of the log of the scheduler (CQRS)."""

    async def list_runs(
        self, status: JobRunStatus | None, job_id: str | None, limit: int
    ) -> tuple[JobRunView, ...]:
        """The attempts, the latest scheduled first, filtered by status and job if given."""
        ...
