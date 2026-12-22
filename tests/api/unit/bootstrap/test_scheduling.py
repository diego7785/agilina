"""The wiring of the scheduler is built without connecting to anything."""

from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from agilina_api.bootstrap.scheduling import build_scheduling, task_catalog
from agilina_api.shared.application.scheduling import DEFAULT_RETRY_POLICY
from agilina_api.shared.application.scheduling.heartbeat_task import (
    HEARTBEAT_TASK,
    HeartbeatTask,
)
from agilina_api.shared.infrastructure.database.session import (
    create_engine_for,
    create_session_factory,
)
from agilina_api.shared.infrastructure.settings import get_settings
from tests.api.doubles import FakeClock


def test_the_catalog_has_the_test_job_with_the_default_policy():
    heartbeat = task_catalog(FakeClock()).find(HEARTBEAT_TASK)

    assert heartbeat is not None
    assert isinstance(heartbeat.run, HeartbeatTask)
    assert heartbeat.retry_policy == DEFAULT_RETRY_POLICY


async def test_the_use_cases_are_built_without_connecting():
    scheduler = AsyncIOScheduler(jobstores={"default": MemoryJobStore()})
    engine = create_engine_for(get_settings().platform_dsn)  # nothing connects until used

    scheduling = build_scheduling(
        scheduler, create_session_factory(engine), FakeClock(), task_catalog(FakeClock())
    )

    assert scheduling.schedule_job and scheduling.run_scheduled_job
    assert scheduling.recover_interrupted_runs and scheduling.list_job_runs
    await engine.dispose()
