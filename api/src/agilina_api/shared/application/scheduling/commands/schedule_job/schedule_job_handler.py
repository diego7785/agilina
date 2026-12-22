import logging
from collections.abc import Callable
from datetime import datetime
from uuid import UUID, uuid4

from agilina_api.shared.application.scheduling.commands.schedule_job.schedule_job import (
    ScheduleJob,
)
from agilina_api.shared.application.scheduling.dtos import JobRunRecord
from agilina_api.shared.application.scheduling.errors import UnknownTaskError
from agilina_api.shared.application.scheduling.ports import JobRunLog, JobScheduler, TaskCatalog

logger = logging.getLogger(__name__)


class ScheduleJobHandler:
    """Registers a job with its time expression and leaves its first attempt pending in the
    log. Scheduling the same ``job_id`` again replaces the job and its pending attempt."""

    def __init__(
        self,
        tasks: TaskCatalog,
        scheduler: JobScheduler,
        log: JobRunLog,
        new_id: Callable[[], UUID] = uuid4,
    ) -> None:
        self._tasks = tasks
        self._scheduler = scheduler
        self._log = log
        self._new_id = new_id

    async def handle(self, command: ScheduleJob) -> datetime:
        """Return when the job first runs."""
        job = command.job
        task = self._tasks.find(job.task)
        if task is None:
            raise UnknownTaskError(f"There is no task named {job.task}")
        first_run = self._scheduler.schedule(job)
        await self._log.replace_pending(
            JobRunRecord(
                run_id=self._new_id(),
                job_id=job.job_id,
                task=job.task,
                tenant=job.tenant,
                attempt=1,
                max_attempts=task.retry_policy.max_attempts,
                scheduled_for=first_run,
                payload=job.payload,
            )
        )
        logger.info("Job %s (%s) scheduled, first run at %s", job.job_id, job.task, first_run)
        return first_run
