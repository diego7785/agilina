from collections.abc import Mapping
from dataclasses import dataclass, field

from agilina_api.shared.application.scheduling.schedules import Schedule

JobArgument = str | int | float | bool | None
JobPayload = Mapping[str, JobArgument]
"""The arguments of a job are plain values only: the store keeps them serialized, and a
domain object stored that way breaks as soon as its class changes."""


@dataclass(frozen=True)
class JobSpec:
    """A task to run with its time expression.

    ``job_id`` is stable and chosen by whoever schedules it (``ceremonies.call:<id>``):
    scheduling the same id again replaces the job, so scheduling is idempotent. ``tenant``
    is the slug of the tenant the job is for, or None for a job of the platform.
    """

    job_id: str
    task: str
    schedule: Schedule
    tenant: str | None = None
    payload: JobPayload = field(default_factory=dict)
