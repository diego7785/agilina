from datetime import datetime
from typing import Protocol
from uuid import UUID

from agilina_api.shared.application.scheduling.dtos import JobRunRecord


class JobRunLog(Protocol):
    """Write side of the log of the scheduler: one row per attempt of a job. Every method is
    its own transaction: each change of state is kept even if the next one never comes."""

    async def replace_pending(self, run: JobRunRecord) -> None:
        """Leave ``run`` as the pending first attempt of its job, discarding the first attempt
        that was pending before (the job was scheduled again)."""
        ...

    async def add_pending(self, run: JobRunRecord) -> None:
        """Add ``run`` as pending; nothing changes if that attempt at that time is there."""
        ...

    async def claim_pending(self, job_id: str, attempt: int, at: datetime) -> UUID | None:
        """Mark as running the oldest pending ``attempt`` of the job and return its id; None
        if there is none."""
        ...

    async def add_running(self, run: JobRunRecord, at: datetime) -> None:
        """Add ``run`` already running: it fired with no pending row waiting for it."""
        ...

    async def complete(self, run_id: UUID, at: datetime) -> None: ...

    async def fail(
        self, run_id: UUID, at: datetime, error: str, retry_at: datetime | None
    ) -> None: ...

    async def running(self) -> tuple[JobRunRecord, ...]:
        """The attempts left running: at start-up, the ones a restart interrupted."""
        ...
