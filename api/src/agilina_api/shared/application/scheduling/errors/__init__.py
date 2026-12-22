"""Errors of the scheduler."""

from agilina_api.shared.application.scheduling.errors.invalid_schedule_error import (
    InvalidScheduleError,
)
from agilina_api.shared.application.scheduling.errors.permanent_job_error import (
    PermanentJobError,
)
from agilina_api.shared.application.scheduling.errors.unknown_task_error import UnknownTaskError

__all__ = ["InvalidScheduleError", "PermanentJobError", "UnknownTaskError"]
