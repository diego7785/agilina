"""Doubles of the scheduler's ports: a scheduler that only remembers, the log in memory,
the read side, the catalog of tasks and tasks that record their calls."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from uuid import UUID

from agilina_api.shared.application.scheduling import JobRunStatus
from agilina_api.shared.application.scheduling.dtos import (
    JobPayload,
    JobRunRecord,
    JobRunView,
    JobSpec,
    RegisteredTask,
)
from agilina_api.shared.application.scheduling.errors import InvalidScheduleError
from agilina_api.shared.application.scheduling.schedules import AtInstant


class FakeJobScheduler:
    """Remembers every ``(job, attempt)`` scheduled. A one-off first runs at its instant and a
    crontab at ``cron_first_run``; ``next_runs`` says what ``next_run_of`` answers."""

    def __init__(self, cron_first_run: datetime | None = None) -> None:
        self.cron_first_run = cron_first_run
        self.scheduled: list[tuple[JobSpec, int]] = []
        self.next_runs: dict[str, datetime] = {}

    def schedule(self, job: JobSpec, attempt: int = 1) -> datetime:
        if isinstance(job.schedule, AtInstant):
            first_run = job.schedule.instant
        elif self.cron_first_run is None:
            raise InvalidScheduleError("This fake was given no first run for a crontab")
        else:
            first_run = self.cron_first_run
        self.scheduled.append((job, attempt))
        return first_run

    def next_run_of(self, job_id: str) -> datetime | None:
        return self.next_runs.get(job_id)


@dataclass
class LoggedRun:
    """A row of the in-memory log."""

    record: JobRunRecord
    status: JobRunStatus = JobRunStatus.PENDING
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    retry_at: datetime | None = None


@dataclass
class InMemoryJobRunLog:
    """The ``job_run`` table in memory, with its same rules (one row per attempt and time)."""

    rows: dict[UUID, LoggedRun] = field(default_factory=dict)

    def _key_taken(self, run: JobRunRecord) -> bool:
        return any(
            (row.record.job_id, row.record.scheduled_for, row.record.attempt)
            == (run.job_id, run.scheduled_for, run.attempt)
            for row in self.rows.values()
        )

    async def replace_pending(self, run: JobRunRecord) -> None:
        self.rows = {
            run_id: row
            for run_id, row in self.rows.items()
            if not (
                row.record.job_id == run.job_id
                and row.record.attempt == 1
                and row.status is JobRunStatus.PENDING
            )
        }
        await self.add_pending(run)

    async def add_pending(self, run: JobRunRecord) -> None:
        if not self._key_taken(run):
            self.rows[run.run_id] = LoggedRun(run)

    async def claim_pending(self, job_id: str, attempt: int, at: datetime) -> UUID | None:
        waiting = sorted(
            (
                row
                for row in self.rows.values()
                if row.record.job_id == job_id
                and row.record.attempt == attempt
                and row.status is JobRunStatus.PENDING
            ),
            key=lambda row: row.record.scheduled_for,
        )
        if not waiting:
            return None
        waiting[0].status, waiting[0].started_at = JobRunStatus.RUNNING, at
        return waiting[0].record.run_id

    async def add_running(self, run: JobRunRecord, at: datetime) -> None:
        self.rows[run.run_id] = LoggedRun(run, JobRunStatus.RUNNING, started_at=at)

    async def complete(self, run_id: UUID, at: datetime) -> None:
        row = self.rows[run_id]
        row.status, row.finished_at = JobRunStatus.COMPLETED, at

    async def fail(self, run_id: UUID, at: datetime, error: str, retry_at: datetime | None) -> None:
        row = self.rows[run_id]
        row.status, row.finished_at, row.error, row.retry_at = (
            JobRunStatus.FAILED,
            at,
            error,
            retry_at,
        )

    async def running(self) -> tuple[JobRunRecord, ...]:
        return tuple(
            replace(row.record) for row in self.rows.values() if row.status is JobRunStatus.RUNNING
        )

    def of_job(self, job_id: str) -> list[LoggedRun]:
        """The attempts of a job, in order of attempt and time."""
        return sorted(
            (row for row in self.rows.values() if row.record.job_id == job_id),
            key=lambda row: (row.record.scheduled_for, row.record.attempt),
        )


class FakeJobRunQueries:
    """Answers with the views it was given and remembers what it was asked."""

    def __init__(self, *views: JobRunView) -> None:
        self.views = views
        self.asked: list[tuple[JobRunStatus | None, str | None, int]] = []

    async def list_runs(
        self, status: JobRunStatus | None, job_id: str | None, limit: int
    ) -> tuple[JobRunView, ...]:
        self.asked.append((status, job_id, limit))
        return self.views


class FakeTaskCatalog:
    def __init__(self, tasks: Mapping[str, RegisteredTask] | None = None) -> None:
        self.tasks = dict(tasks or {})

    def find(self, task: str) -> RegisteredTask | None:
        return self.tasks.get(task)


class RecordingTask:
    """A task that records each call and raises the errors it was given, one per call, before
    it starts succeeding."""

    def __init__(self, *failures: Exception) -> None:
        self.failures = list(failures)
        self.calls: list[tuple[str | None, JobPayload]] = []

    async def __call__(self, tenant: str | None, payload: JobPayload) -> None:
        self.calls.append((tenant, payload))
        if self.failures:
            raise self.failures.pop(0)
