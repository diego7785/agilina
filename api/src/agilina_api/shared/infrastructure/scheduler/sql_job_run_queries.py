from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agilina_api.shared.application.scheduling import JobRunStatus
from agilina_api.shared.application.scheduling.dtos import JobRunView
from agilina_api.shared.application.scheduling.ports import JobRunQueries

_LIST_RUNS = text(
    """
    SELECT id, job_id, task, tenant, attempt, max_attempts, status, scheduled_for,
           started_at, finished_at, error, retry_at
    FROM job_run
    WHERE (CAST(:status AS job_run_status) IS NULL OR status = CAST(:status AS job_run_status))
      AND (CAST(:job_id AS TEXT) IS NULL OR job_id = :job_id)
    ORDER BY scheduled_for DESC, attempt DESC, id
    LIMIT :limit
    """
)


class SqlJobRunQueries(JobRunQueries):
    """Read side of the log of the scheduler: straight SQL on ``job_run``."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def list_runs(
        self, status: JobRunStatus | None, job_id: str | None, limit: int
    ) -> tuple[JobRunView, ...]:
        parameters = {
            "status": None if status is None else status.value,
            "job_id": job_id,
            "limit": limit,
        }
        async with self._session_factory() as session:
            rows = (await session.execute(_LIST_RUNS, parameters)).all()
        return tuple(
            JobRunView(
                run_id=row.id,
                job_id=row.job_id,
                task=row.task,
                tenant=row.tenant,
                attempt=row.attempt,
                max_attempts=row.max_attempts,
                status=JobRunStatus(row.status),
                scheduled_for=row.scheduled_for,
                started_at=row.started_at,
                finished_at=row.finished_at,
                error=row.error,
                retry_at=row.retry_at,
            )
            for row in rows
        )
