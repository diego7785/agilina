"""The one function every stored job calls (AGI-55, AD-35).

APScheduler 3 stores a job as a textual reference to a function and its pickled keyword
arguments: it cannot keep the graph of objects the runner needs. So the lifespan installs the
runner here, and this function hands it what the scheduler passes. It is the only module
variable of the API, and it lives in the composition root, the one place that chooses
adapters. Its reference, ``RUNNER_REFERENCE``, is written in every stored job: moving or
renaming this function breaks them.
"""

from agilina_api.shared.application.scheduling.commands.run_scheduled_job import (
    RunScheduledJob,
    RunScheduledJobHandler,
)
from agilina_api.shared.application.scheduling.dtos import JobArgument

RUNNER_REFERENCE = "agilina_api.bootstrap.scheduled_jobs:run_scheduled_job"

_runner: RunScheduledJobHandler | None = None


def install(runner: RunScheduledJobHandler) -> None:
    global _runner  # the scheduler can only reach the runner through the module
    _runner = runner


async def run_scheduled_job(
    *,
    job_id: str,
    task: str,
    attempt: int,
    tenant: str | None,
    payload: dict[str, JobArgument],
) -> None:
    if _runner is None:
        raise RuntimeError("A job fired before the lifespan installed the scheduler's runner")
    await _runner.handle(RunScheduledJob(job_id, task, attempt, tenant, payload))
