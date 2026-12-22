from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from agilina_api.shared.application.scheduling.dtos.job_spec import JobPayload
from agilina_api.shared.application.scheduling.retry_policy import (
    DEFAULT_RETRY_POLICY,
    RetryPolicy,
)

TaskFunction = Callable[[str | None, JobPayload], Awaitable[None]]
"""What a task does, given the tenant and the arguments of its job. It must be idempotent:
after a failure or a restart it can run more than once for the same job."""


@dataclass(frozen=True)
class RegisteredTask:
    run: TaskFunction
    retry_policy: RetryPolicy = DEFAULT_RETRY_POLICY
