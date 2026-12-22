import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from uuid import UUID

from agilina_api.shared.application.scheduling.dtos import JobRunRecord, JobSpec
from agilina_api.shared.application.scheduling.ports import JobRunLog, JobScheduler
from agilina_api.shared.application.scheduling.retry_policy import RetryPolicy
from agilina_api.shared.application.scheduling.schedules import AtInstant

logger = logging.getLogger(__name__)


class FailedRunRecorder:
    """Records a failed attempt and, if its retry policy gives another one, schedules it and
    leaves it pending. Used by the runner and by the recovery after a restart."""

    def __init__(self, scheduler: JobScheduler, log: JobRunLog, new_id: Callable[[], UUID]) -> None:
        self._scheduler = scheduler
        self._log = log
        self._new_id = new_id

    async def record(
        self, run: JobRunRecord, error: str, at: datetime, policy: RetryPolicy
    ) -> datetime | None:
        """Return when the next attempt runs; None if the job is left failed for good."""
        delay = policy.delay_after(run.attempt)
        retry_at = None if delay is None else at + delay
        await self._log.fail(run.run_id, at, error, retry_at)
        if retry_at is None:
            logger.error(
                "Job %s (%s) failed for good on attempt %d: %s",
                run.job_id,
                run.task,
                run.attempt,
                error,
            )
            return None
        next_attempt = run.attempt + 1
        retry = JobSpec(run.job_id, run.task, AtInstant(retry_at), run.tenant, run.payload)
        self._scheduler.schedule(retry, next_attempt)
        await self._log.add_pending(
            replace(run, run_id=self._new_id(), attempt=next_attempt, scheduled_for=retry_at)
        )
        logger.warning(
            "Job %s (%s) failed on attempt %d, attempt %d at %s: %s",
            run.job_id,
            run.task,
            run.attempt,
            next_attempt,
            retry_at.isoformat(),
            error,
        )
        return retry_at
