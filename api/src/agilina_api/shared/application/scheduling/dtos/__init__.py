"""Data of the scheduler: what is scheduled, what each attempt was and what a task is."""

from agilina_api.shared.application.scheduling.dtos.job_run_record import JobRunRecord
from agilina_api.shared.application.scheduling.dtos.job_run_view import JobRunView
from agilina_api.shared.application.scheduling.dtos.job_spec import (
    JobArgument,
    JobPayload,
    JobSpec,
)
from agilina_api.shared.application.scheduling.dtos.registered_task import (
    RegisteredTask,
    TaskFunction,
)

__all__ = [
    "JobArgument",
    "JobPayload",
    "JobRunRecord",
    "JobRunView",
    "JobSpec",
    "RegisteredTask",
    "TaskFunction",
]
