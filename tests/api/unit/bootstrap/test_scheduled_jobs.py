"""The function every stored job calls hands the job to the runner the lifespan installed."""

import pytest

from agilina_api.bootstrap import scheduled_jobs
from agilina_api.shared.application.scheduling.commands.run_scheduled_job import (
    RunScheduledJobHandler,
)
from agilina_api.shared.application.scheduling.dtos import RegisteredTask
from tests.api.builders import JOB_ID, TASK, next_id
from tests.api.doubles import (
    FakeClock,
    FakeJobScheduler,
    FakeTaskCatalog,
    InMemoryJobRunLog,
    RecordingTask,
)


@pytest.fixture(autouse=True)
def no_runner(monkeypatch):
    """Each test starts with no runner installed, and leaves none behind."""
    monkeypatch.setattr(scheduled_jobs, "_runner", None)


async def test_a_fired_job_is_handed_to_the_installed_runner():
    task = RecordingTask()
    tasks = FakeTaskCatalog({TASK: RegisteredTask(task)})
    log = InMemoryJobRunLog()
    scheduled_jobs.install(
        RunScheduledJobHandler(tasks, log, FakeJobScheduler(), FakeClock(), new_id=next_id)
    )

    await scheduled_jobs.run_scheduled_job(
        job_id=JOB_ID, task=TASK, attempt=1, tenant="acme", payload={"ceremony_id": "c-1"}
    )

    assert task.calls == [("acme", {"ceremony_id": "c-1"})]
    assert len(log.of_job(JOB_ID)) == 1


async def test_a_job_that_fires_before_the_runner_is_installed_fails_loudly():
    with pytest.raises(RuntimeError, match="installed"):
        await scheduled_jobs.run_scheduled_job(
            job_id=JOB_ID, task=TASK, attempt=1, tenant=None, payload={}
        )


def test_the_reference_stored_in_every_job_points_to_this_function():
    module, function = scheduled_jobs.RUNNER_REFERENCE.split(":")

    assert module == scheduled_jobs.__name__
    assert getattr(scheduled_jobs, function) is scheduled_jobs.run_scheduled_job
