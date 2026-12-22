from agilina_api.shared.application.scheduling.dtos import JobRunView
from agilina_api.shared.application.scheduling.ports import JobRunQueries
from agilina_api.shared.application.scheduling.queries.list_job_runs.list_job_runs import (
    ListJobRuns,
)


class ListJobRunsHandler:
    """The state of the jobs: every attempt, pending, running, completed or failed, the
    latest scheduled first. It is a function of the service, not a route (AGI-55); the
    operator reads it with ``make jobs``."""

    def __init__(self, queries: JobRunQueries) -> None:
        self._queries = queries

    async def handle(self, query: ListJobRuns) -> tuple[JobRunView, ...]:
        return await self._queries.list_runs(query.status, query.job_id, query.limit)
