"""Background job scheduler.

Agilina needs fixed-time triggers (reminder before the daily, morning
reminder, retention cleanup) and the deferred Slack reply, which requires
answering in under three seconds and doing the work afterwards. That is a
scheduler, not a broker: the guarantee needed is surviving a restart, not
distributing load (AD-08, AD-35).

APScheduler 3 keeps what is scheduled in its store, in the platform's database, so a restart
does not lose jobs; the ``job_run`` table of the same database keeps what happened to each
attempt. It runs inside the API process with a declared single replica; if the deployment
grew, the persisted store allows adding per-job locking.
"""

from agilina_api.shared.infrastructure.scheduler.apscheduler_job_scheduler import (
    ApSchedulerJobScheduler,
)
from agilina_api.shared.infrastructure.scheduler.create_scheduler import (
    JOB_DEFAULTS,
    JOBS_TABLE,
    create_scheduler,
)
from agilina_api.shared.infrastructure.scheduler.in_memory_task_catalog import (
    InMemoryTaskCatalog,
)
from agilina_api.shared.infrastructure.scheduler.sql_job_run_log import SqlJobRunLog
from agilina_api.shared.infrastructure.scheduler.sql_job_run_queries import SqlJobRunQueries

__all__ = [
    "JOBS_TABLE",
    "JOB_DEFAULTS",
    "ApSchedulerJobScheduler",
    "InMemoryTaskCatalog",
    "SqlJobRunLog",
    "SqlJobRunQueries",
    "create_scheduler",
]
