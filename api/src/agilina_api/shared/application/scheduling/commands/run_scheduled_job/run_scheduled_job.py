from dataclasses import dataclass, field

from agilina_api.shared.application.scheduling.dtos import JobPayload


@dataclass(frozen=True)
class RunScheduledJob:
    """What the scheduler hands the runner when a job is due."""

    job_id: str
    task: str
    attempt: int = 1
    tenant: str | None = None
    payload: JobPayload = field(default_factory=dict)
