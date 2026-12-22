import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from uuid import UUID, uuid4

from agilina_api.shared.application.ports import Clock
from agilina_api.shared.application.scheduling.commands.run_scheduled_job.run_scheduled_job import (
    RunScheduledJob,
)
from agilina_api.shared.application.scheduling.dtos import JobRunRecord, RegisteredTask
from agilina_api.shared.application.scheduling.errors import PermanentJobError
from agilina_api.shared.application.scheduling.failed_run_recorder import FailedRunRecorder
from agilina_api.shared.application.scheduling.ports import JobRunLog, JobScheduler, TaskCatalog
from agilina_api.shared.application.scheduling.retry_policy import NO_RETRIES, RetryPolicy

logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 500


def describe_error(error: BaseException) -> str:
    """What the log keeps of a failure: its type and message, cut short. Never the
    arguments of the job."""
    return f"{type(error).__name__}: {error}"[:MAX_ERROR_LENGTH]


class RunScheduledJobHandler:
    """Runs a due job and writes in the log what happened: running, then completed or failed.

    It is the edge of every task: whatever a task raises is recorded, and retried if its
    policy allows, instead of reaching the scheduler. A ``PermanentJobError`` or a task the
    catalog does not know is not retried. After the first attempt of a recurring job, its
    next run is left pending, so the log shows what is coming.
    """

    def __init__(
        self,
        tasks: TaskCatalog,
        log: JobRunLog,
        scheduler: JobScheduler,
        clock: Clock,
        new_id: Callable[[], UUID] = uuid4,
    ) -> None:
        self._tasks = tasks
        self._log = log
        self._scheduler = scheduler
        self._clock = clock
        self._new_id = new_id
        self._failures = FailedRunRecorder(scheduler, log, new_id)

    async def handle(self, command: RunScheduledJob) -> None:
        task = self._tasks.find(command.task)
        policy = NO_RETRIES if task is None else task.retry_policy
        run = await self._start(command, policy)
        await self._execute(run, task)
        if command.attempt == 1:
            await self._leave_next_run_pending(run)

    async def _start(self, command: RunScheduledJob, policy: RetryPolicy) -> JobRunRecord:
        now = self._clock.now()
        run = JobRunRecord(
            run_id=self._new_id(),
            job_id=command.job_id,
            task=command.task,
            tenant=command.tenant,
            attempt=command.attempt,
            max_attempts=max(policy.max_attempts, command.attempt),
            scheduled_for=now,
            payload=command.payload,
        )
        claimed = await self._log.claim_pending(command.job_id, command.attempt, now)
        if claimed is None:
            await self._log.add_running(run, now)
        else:
            run = replace(run, run_id=claimed)
        logger.info(
            "Job %s (%s) started, attempt %d of %d",
            run.job_id,
            run.task,
            run.attempt,
            run.max_attempts,
        )
        return run

    async def _execute(self, run: JobRunRecord, task: RegisteredTask | None) -> None:
        if task is None:
            error = f"UnknownTaskError: there is no task named {run.task}"
            await self._failures.record(run, error, self._clock.now(), NO_RETRIES)
            return
        try:
            await task.run(run.tenant, run.payload)
        except PermanentJobError as error:
            await self._failures.record(run, describe_error(error), self._clock.now(), NO_RETRIES)
            return
        except Exception as error:  # the edge of every task: a failure is recorded, never lost
            await self._failures.record(
                run, describe_error(error), self._clock.now(), task.retry_policy
            )
            return
        await self._log.complete(run.run_id, self._clock.now())
        logger.info("Job %s (%s) completed on attempt %d", run.job_id, run.task, run.attempt)

    async def _leave_next_run_pending(self, run: JobRunRecord) -> None:
        next_run: datetime | None = self._scheduler.next_run_of(run.job_id)
        if next_run is None:
            return
        await self._log.add_pending(
            replace(run, run_id=self._new_id(), attempt=1, scheduled_for=next_run)
        )
