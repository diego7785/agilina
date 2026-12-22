from dataclasses import dataclass

from agilina_api.shared.application.scheduling.job_run_status import JobRunStatus

DEFAULT_LIMIT = 50


@dataclass(frozen=True)
class ListJobRuns:
    status: JobRunStatus | None = None
    job_id: str | None = None
    limit: int = DEFAULT_LIMIT
