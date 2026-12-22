from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from agilina_api.shared.application.scheduling.dtos.job_spec import JobPayload


@dataclass(frozen=True)
class JobRunRecord:
    """One attempt of a job, as the log of the scheduler writes it."""

    run_id: UUID
    job_id: str
    task: str
    tenant: str | None
    attempt: int
    max_attempts: int
    scheduled_for: datetime
    payload: JobPayload
