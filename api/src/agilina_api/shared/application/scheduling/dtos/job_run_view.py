from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from agilina_api.shared.application.scheduling.job_run_status import JobRunStatus


@dataclass(frozen=True)
class JobRunView:
    """One attempt of a job, as it is consulted. The arguments are left out on purpose."""

    run_id: UUID
    job_id: str
    task: str
    tenant: str | None
    attempt: int
    max_attempts: int
    status: JobRunStatus
    scheduled_for: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None
    retry_at: datetime | None
    """When a failed attempt is tried again; None if it will not be."""

    @property
    def final(self) -> bool:
        """A failure nothing will try again."""
        return self.status is JobRunStatus.FAILED and self.retry_at is None
