"""Builders of the scheduler's data: a job to schedule, an attempt in the log, its view."""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Self
from uuid import UUID

from agilina_api.shared.application.scheduling import JobRunStatus
from agilina_api.shared.application.scheduling.dtos import (
    JobPayload,
    JobRunRecord,
    JobRunView,
    JobSpec,
)
from agilina_api.shared.application.scheduling.schedules import AtInstant, Cron, Schedule
from tests.api.builders.defaults import NOW
from tests.api.builders.identifiers import next_id

TASK = "tests.reminder"
JOB_ID = "tests.reminder:1"
IN_AN_HOUR = NOW + timedelta(hours=1)


@dataclass(frozen=True)
class JobSpecBuilder:
    """The test task, once, an hour after ``NOW``, for no tenant and without arguments."""

    job_id: str = JOB_ID
    task: str = TASK
    schedule: Schedule = AtInstant(IN_AN_HOUR)
    tenant: str | None = None
    payload: JobPayload = field(default_factory=dict)

    def with_id(self, job_id: str) -> Self:
        return replace(self, job_id=job_id)

    def of_task(self, task: str) -> Self:
        return replace(self, task=task)

    def at(self, instant: datetime) -> Self:
        return replace(self, schedule=AtInstant(instant))

    def every(self, expression: str, timezone: str = "UTC") -> Self:
        return replace(self, schedule=Cron(expression, timezone))

    def for_tenant(self, tenant: str) -> Self:
        return replace(self, tenant=tenant)

    def with_payload(self, **payload: str | int | float | bool | None) -> Self:
        return replace(self, payload=payload)

    def build(self) -> JobSpec:
        return JobSpec(self.job_id, self.task, self.schedule, self.tenant, self.payload)


@dataclass(frozen=True)
class JobRunRecordBuilder:
    """The first of three attempts of the test job, due an hour after ``NOW``."""

    run_id: UUID | None = None
    job_id: str = JOB_ID
    task: str = TASK
    tenant: str | None = None
    attempt: int = 1
    max_attempts: int = 3
    scheduled_for: datetime = IN_AN_HOUR
    payload: JobPayload = field(default_factory=dict)

    def with_id(self, run_id: UUID) -> Self:
        return replace(self, run_id=run_id)

    def of_job(self, job_id: str) -> Self:
        return replace(self, job_id=job_id)

    def of_task(self, task: str) -> Self:
        return replace(self, task=task)

    def for_tenant(self, tenant: str) -> Self:
        return replace(self, tenant=tenant)

    def attempt_number(self, attempt: int) -> Self:
        return replace(self, attempt=attempt)

    def of_at_most(self, max_attempts: int) -> Self:
        return replace(self, max_attempts=max_attempts)

    def due_at(self, scheduled_for: datetime) -> Self:
        return replace(self, scheduled_for=scheduled_for)

    def with_payload(self, **payload: str | int | float | bool | None) -> Self:
        return replace(self, payload=payload)

    def build(self) -> JobRunRecord:
        return JobRunRecord(
            run_id=self.run_id or next_id(),
            job_id=self.job_id,
            task=self.task,
            tenant=self.tenant,
            attempt=self.attempt,
            max_attempts=self.max_attempts,
            scheduled_for=self.scheduled_for,
            payload=self.payload,
        )


@dataclass(frozen=True)
class JobRunViewBuilder:
    """A completed first attempt of the test job."""

    job_id: str = JOB_ID
    task: str = TASK
    tenant: str | None = None
    attempt: int = 1
    max_attempts: int = 3
    status: JobRunStatus = JobRunStatus.COMPLETED
    scheduled_for: datetime = NOW
    error: str | None = None
    retry_at: datetime | None = None

    def for_tenant(self, tenant: str) -> Self:
        return replace(self, tenant=tenant)

    def pending(self) -> Self:
        return replace(self, status=JobRunStatus.PENDING)

    def failed(self, error: str, retry_at: datetime | None = None) -> Self:
        return replace(self, status=JobRunStatus.FAILED, error=error, retry_at=retry_at)

    def attempt_number(self, attempt: int) -> Self:
        return replace(self, attempt=attempt)

    def build(self) -> JobRunView:
        started = None if self.status is JobRunStatus.PENDING else self.scheduled_for
        finished = started if self.status in {JobRunStatus.COMPLETED, JobRunStatus.FAILED} else None
        return JobRunView(
            run_id=next_id(),
            job_id=self.job_id,
            task=self.task,
            tenant=self.tenant,
            attempt=self.attempt,
            max_attempts=self.max_attempts,
            status=self.status,
            scheduled_for=self.scheduled_for,
            started_at=started,
            finished_at=finished,
            error=self.error,
            retry_at=self.retry_at,
        )
