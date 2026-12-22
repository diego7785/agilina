"""The scheduler of background jobs (AGI-55, AD-08, AD-35).

The scheduler library decides when a job runs; Agilina records what happened. A **task** is
something the API knows how to do, by name, with its retry policy (``TaskCatalog``). A **job**
is a task scheduled with a time expression (``AtInstant`` or ``Cron``), a stable id and plain
arguments, the tenant among them (``ScheduleJob``). Each **attempt** of a job is a row of the
log, pending, running, completed or failed (``RunScheduledJob``), and the log is what is
consulted (``ListJobRuns``). See docs/planificador.md.
"""

from agilina_api.shared.application.scheduling.job_run_status import JobRunStatus
from agilina_api.shared.application.scheduling.retry_policy import (
    DEFAULT_RETRY_POLICY,
    NO_RETRIES,
    RetryPolicy,
)

__all__ = ["DEFAULT_RETRY_POLICY", "NO_RETRIES", "JobRunStatus", "RetryPolicy"]
