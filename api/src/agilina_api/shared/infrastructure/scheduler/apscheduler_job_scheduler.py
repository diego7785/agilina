from datetime import UTC, datetime
from typing import Any, cast

from apscheduler.schedulers.base import BaseScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from agilina_api.shared.application.ports import Clock
from agilina_api.shared.application.scheduling.dtos import JobSpec
from agilina_api.shared.application.scheduling.errors import InvalidScheduleError
from agilina_api.shared.application.scheduling.ports import JobScheduler
from agilina_api.shared.application.scheduling.schedules import AtInstant, Schedule


class ApSchedulerJobScheduler(JobScheduler):
    """``JobScheduler`` on APScheduler 3.

    Every job points to one same function, ``runner`` (a textual reference such as
    ``package.module:function``), with plain keyword arguments: the store keeps a reference
    and pickled arguments, never an object of the API. Moving that function to another
    module breaks the jobs already stored. An attempt after the first is a one-off job of its
    own, ``<job_id>#attempt-<n>``, so retrying never touches the schedule of the job.
    """

    def __init__(self, scheduler: BaseScheduler, clock: Clock, runner: str) -> None:
        self._scheduler = scheduler
        self._clock = clock
        self._runner = runner

    def schedule(self, job: JobSpec, attempt: int = 1) -> datetime:
        trigger = self._trigger_of(job.schedule)
        first_run = cast(datetime | None, trigger.get_next_fire_time(None, self._clock.now()))
        if first_run is None:
            raise InvalidScheduleError(f"The schedule of job {job.job_id} never fires")
        self._scheduler.add_job(
            self._runner,
            trigger=trigger,
            id=job.job_id if attempt == 1 else f"{job.job_id}#attempt-{attempt}",
            name=job.task,
            kwargs={
                "job_id": job.job_id,
                "task": job.task,
                "attempt": attempt,
                "tenant": job.tenant,
                "payload": dict(job.payload),
            },
            replace_existing=True,
            next_run_time=first_run,  # the one the log records: the store and the log agree
        )
        return first_run

    def next_run_of(self, job_id: str) -> datetime | None:
        job = self._scheduler.get_job(job_id)
        return None if job is None else cast(datetime | None, job.next_run_time)

    @staticmethod
    def _trigger_of(schedule: Schedule) -> Any:  # APScheduler is untyped
        if isinstance(schedule, AtInstant):
            return DateTrigger(run_date=schedule.instant, timezone=UTC)
        try:
            return CronTrigger.from_crontab(schedule.expression, timezone=schedule.timezone)
        except (ValueError, KeyError) as error:  # a bad field, or a zone that does not exist
            raise InvalidScheduleError(f"Invalid crontab or time zone: {error}") from error
