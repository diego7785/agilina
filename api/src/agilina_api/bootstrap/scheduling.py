"""Wiring of the scheduler (AGI-55): its tasks, its use cases and its start-up."""

from dataclasses import dataclass

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.schedulers.base import BaseScheduler
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agilina_api.bootstrap.scheduled_jobs import RUNNER_REFERENCE, install
from agilina_api.shared.application.ports import Clock
from agilina_api.shared.application.scheduling.commands.recover_interrupted_runs import (
    RecoverInterruptedRuns,
    RecoverInterruptedRunsHandler,
)
from agilina_api.shared.application.scheduling.commands.run_scheduled_job import (
    RunScheduledJobHandler,
)
from agilina_api.shared.application.scheduling.commands.schedule_job import (
    ScheduleJob,
    ScheduleJobHandler,
)
from agilina_api.shared.application.scheduling.dtos import JobSpec, RegisteredTask
from agilina_api.shared.application.scheduling.heartbeat_task import (
    HEARTBEAT_JOB_ID,
    HEARTBEAT_TASK,
    HeartbeatTask,
)
from agilina_api.shared.application.scheduling.ports import TaskCatalog
from agilina_api.shared.application.scheduling.queries.list_job_runs import ListJobRunsHandler
from agilina_api.shared.application.scheduling.schedules import Cron
from agilina_api.shared.infrastructure.scheduler import (
    ApSchedulerJobScheduler,
    InMemoryTaskCatalog,
    SqlJobRunLog,
    SqlJobRunQueries,
    create_scheduler,
)
from agilina_api.shared.infrastructure.settings import Settings


@dataclass(frozen=True)
class Scheduling:
    """The use cases of the scheduler, over one scheduler and the log in the catalog."""

    schedule_job: ScheduleJobHandler
    run_scheduled_job: RunScheduledJobHandler
    recover_interrupted_runs: RecoverInterruptedRunsHandler
    list_job_runs: ListJobRunsHandler


def task_catalog(clock: Clock) -> InMemoryTaskCatalog:
    """Every task the scheduler can run. The stories of the call to the daily, the morning
    reminder and the post-processing add theirs here."""
    return InMemoryTaskCatalog({HEARTBEAT_TASK: RegisteredTask(HeartbeatTask(clock))})


def build_scheduling(
    scheduler: BaseScheduler,
    platform_sessions: async_sessionmaker[AsyncSession],
    clock: Clock,
    tasks: TaskCatalog,
) -> Scheduling:
    """Nothing connects until it is used."""
    jobs = ApSchedulerJobScheduler(scheduler, clock, RUNNER_REFERENCE)
    log = SqlJobRunLog(platform_sessions)
    return Scheduling(
        schedule_job=ScheduleJobHandler(tasks, jobs, log),
        run_scheduled_job=RunScheduledJobHandler(tasks, log, jobs, clock),
        recover_interrupted_runs=RecoverInterruptedRunsHandler(tasks, log, jobs, clock),
        list_job_runs=ListJobRunsHandler(SqlJobRunQueries(platform_sessions)),
    )


async def start_scheduler(
    settings: Settings, platform_sessions: async_sessionmaker[AsyncSession], clock: Clock
) -> AsyncIOScheduler:
    """Build the scheduler, recover what a restart interrupted, schedule the test job and
    start it, in that order: the runner is installed and the log is clean before the first
    job can fire."""
    scheduler = create_scheduler(settings)
    scheduling = build_scheduling(scheduler, platform_sessions, clock, task_catalog(clock))
    install(scheduling.run_scheduled_job)
    await scheduling.recover_interrupted_runs.handle(RecoverInterruptedRuns())
    heartbeat = JobSpec(HEARTBEAT_JOB_ID, HEARTBEAT_TASK, Cron(settings.scheduler_heartbeat_cron))
    await scheduling.schedule_job.handle(ScheduleJob(heartbeat))
    scheduler.start()
    return scheduler
