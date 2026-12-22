import logging
from collections.abc import Callable
from uuid import UUID, uuid4

from agilina_api.shared.application.ports import Clock
from agilina_api.shared.application.scheduling.commands.recover_interrupted_runs.recover_interrupted_runs import (  # noqa: E501
    RecoverInterruptedRuns,
)
from agilina_api.shared.application.scheduling.failed_run_recorder import FailedRunRecorder
from agilina_api.shared.application.scheduling.ports import JobRunLog, JobScheduler, TaskCatalog
from agilina_api.shared.application.scheduling.retry_policy import NO_RETRIES

logger = logging.getLogger(__name__)

INTERRUPTED = "Interrupted by a restart of the service"


class RecoverInterruptedRunsHandler:
    """An attempt still running when the service starts was cut short by the restart: the
    scheduler already took a one-off job out of its store when it fired it, so without this
    the job would be lost. Each one is recorded as failed and retried by its policy.

    It must run before the scheduler starts: with a single replica (AD-08) nothing else can
    be running then, so every running attempt it finds is an interrupted one.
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
        self._clock = clock
        self._failures = FailedRunRecorder(scheduler, log, new_id)

    async def handle(self, command: RecoverInterruptedRuns) -> int:
        """Return how many attempts were interrupted."""
        interrupted = await self._log.running()
        now = self._clock.now()
        for run in interrupted:
            task = self._tasks.find(run.task)
            policy = NO_RETRIES if task is None else task.retry_policy
            await self._failures.record(run, INTERRUPTED, now, policy)
        if interrupted:
            logger.warning("%d job attempts were interrupted by a restart", len(interrupted))
        return len(interrupted)
