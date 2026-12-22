from datetime import datetime
from typing import Protocol

from agilina_api.shared.application.scheduling.dtos import JobSpec


class JobScheduler(Protocol):
    """The clock of the jobs: it keeps what is scheduled and calls the runner on time."""

    def schedule(self, job: JobSpec, attempt: int = 1) -> datetime:
        """Store ``job`` (replacing one with the same id and attempt) and return when it first
        runs. Raises ``InvalidScheduleError`` if its time expression cannot be used."""
        ...

    def next_run_of(self, job_id: str) -> datetime | None:
        """When the job runs next; None if it is not scheduled any more (a one-off that ran)."""
        ...
