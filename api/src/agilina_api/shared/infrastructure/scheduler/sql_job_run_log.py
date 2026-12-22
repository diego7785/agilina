from datetime import datetime
from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agilina_api.shared.application.scheduling.dtos import JobRunRecord
from agilina_api.shared.application.scheduling.ports import JobRunLog

_INSERT_PENDING = text(
    """
    INSERT INTO job_run
        (id, job_id, task, tenant, attempt, max_attempts, scheduled_for, payload)
    VALUES
        (:id, :job_id, :task, :tenant, :attempt, :max_attempts, :scheduled_for, :payload)
    ON CONFLICT (job_id, scheduled_for, attempt) DO NOTHING
    """
).bindparams(bindparam("payload", type_=JSONB))

_INSERT_RUNNING = text(
    """
    INSERT INTO job_run
        (id, job_id, task, tenant, attempt, max_attempts, scheduled_for, payload,
         status, started_at)
    VALUES
        (:id, :job_id, :task, :tenant, :attempt, :max_attempts, :scheduled_for, :payload,
         'running', :at)
    """
).bindparams(bindparam("payload", type_=JSONB))

_DISCARD_PENDING_FIRST_ATTEMPT = text(
    "DELETE FROM job_run WHERE job_id = :job_id AND attempt = 1 AND status = 'pending'"
)

_CLAIM_PENDING = text(
    """
    UPDATE job_run SET status = 'running', started_at = :at
    WHERE id = (
        SELECT id FROM job_run
        WHERE job_id = :job_id AND attempt = :attempt AND status = 'pending'
        ORDER BY scheduled_for
        LIMIT 1
        FOR UPDATE SKIP LOCKED
    )
    RETURNING id
    """
)

_COMPLETE = text("UPDATE job_run SET status = 'completed', finished_at = :at WHERE id = :id")

_FAIL = text(
    """
    UPDATE job_run SET status = 'failed', finished_at = :at, error = :error, retry_at = :retry_at
    WHERE id = :id
    """
)

_RUNNING = text(
    """
    SELECT id, job_id, task, tenant, attempt, max_attempts, scheduled_for, payload
    FROM job_run WHERE status = 'running' ORDER BY started_at, id
    """
)


def _parameters(run: JobRunRecord) -> dict[str, object]:
    return {
        "id": run.run_id,
        "job_id": run.job_id,
        "task": run.task,
        "tenant": run.tenant,
        "attempt": run.attempt,
        "max_attempts": run.max_attempts,
        "scheduled_for": run.scheduled_for,
        "payload": dict(run.payload),
    }


class SqlJobRunLog(JobRunLog):
    """The log of the scheduler in the ``job_run`` table of the catalog, in straight SQL.
    Each method commits on its own."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def replace_pending(self, run: JobRunRecord) -> None:
        async with self._session_factory.begin() as session:
            await session.execute(_DISCARD_PENDING_FIRST_ATTEMPT, {"job_id": run.job_id})
            await session.execute(_INSERT_PENDING, _parameters(run))

    async def add_pending(self, run: JobRunRecord) -> None:
        async with self._session_factory.begin() as session:
            await session.execute(_INSERT_PENDING, _parameters(run))

    async def claim_pending(self, job_id: str, attempt: int, at: datetime) -> UUID | None:
        async with self._session_factory.begin() as session:
            claimed = await session.execute(
                _CLAIM_PENDING, {"job_id": job_id, "attempt": attempt, "at": at}
            )
            run_id: UUID | None = claimed.scalar_one_or_none()
            return run_id

    async def add_running(self, run: JobRunRecord, at: datetime) -> None:
        async with self._session_factory.begin() as session:
            await session.execute(_INSERT_RUNNING, {**_parameters(run), "at": at})

    async def complete(self, run_id: UUID, at: datetime) -> None:
        async with self._session_factory.begin() as session:
            await session.execute(_COMPLETE, {"id": run_id, "at": at})

    async def fail(self, run_id: UUID, at: datetime, error: str, retry_at: datetime | None) -> None:
        async with self._session_factory.begin() as session:
            await session.execute(
                _FAIL, {"id": run_id, "at": at, "error": error, "retry_at": retry_at}
            )

    async def running(self) -> tuple[JobRunRecord, ...]:
        async with self._session_factory() as session:
            rows = (await session.execute(_RUNNING)).all()
        return tuple(
            JobRunRecord(
                run_id=row.id,
                job_id=row.job_id,
                task=row.task,
                tenant=row.tenant,
                attempt=row.attempt,
                max_attempts=row.max_attempts,
                scheduled_for=row.scheduled_for,
                payload=row.payload,
            )
            for row in rows
        )
