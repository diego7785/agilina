"""Show the state of the scheduler's jobs (AGI-55).

    make jobs                      # the latest 50 attempts
    make jobs status=failed        # pending, running, completed or failed
    make jobs job=scheduler.heartbeat limit=10

It only reads the log in the catalog: it starts no scheduler. There is no route for this on
purpose; the state of the jobs is for the operators, who are the developers.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from datetime import datetime

from agilina_api.shared.application.scheduling import JobRunStatus
from agilina_api.shared.application.scheduling.dtos import JobRunView
from agilina_api.shared.application.scheduling.queries.list_job_runs import (
    DEFAULT_LIMIT,
    ListJobRuns,
    ListJobRunsHandler,
)
from agilina_api.shared.infrastructure.database.session import (
    create_engine_for,
    create_session_factory,
)
from agilina_api.shared.infrastructure.scheduler import SqlJobRunQueries
from agilina_api.shared.infrastructure.settings import Settings, get_settings

HEADERS = ("SCHEDULED FOR (UTC)", "JOB", "TASK", "TENANT", "ATTEMPT", "STATUS", "RETRY AT", "ERROR")
ERROR_WIDTH = 60


async def list_jobs(settings: Settings, query: ListJobRuns) -> tuple[JobRunView, ...]:
    engine = create_engine_for(settings.platform_dsn)
    try:
        handler = ListJobRunsHandler(SqlJobRunQueries(create_session_factory(engine)))
        return await handler.handle(query)
    finally:
        await engine.dispose()


def _time(instant: datetime | None) -> str:
    return "-" if instant is None else instant.strftime("%Y-%m-%d %H:%M:%S")


def _row(run: JobRunView) -> tuple[str, ...]:
    return (
        _time(run.scheduled_for),
        run.job_id,
        run.task,
        run.tenant or "-",
        f"{run.attempt}/{run.max_attempts}",
        f"{run.status.value} (final)" if run.final else run.status.value,
        _time(run.retry_at),
        (run.error or "-")[:ERROR_WIDTH],
    )


def render(runs: Sequence[JobRunView]) -> str:
    if not runs:
        return "No job runs."
    rows = [HEADERS, *(_row(run) for run in runs)]
    widths = [max(len(row[column]) for row in rows) for column in range(len(HEADERS))]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Show the state of the scheduler's jobs.")
    parser.add_argument("--status", choices=[status.value for status in JobRunStatus])
    parser.add_argument("--job", help="only the attempts of this job id")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    arguments = parser.parse_args()
    if arguments.limit < 1:
        parser.error("--limit must be at least 1")
    query = ListJobRuns(
        status=None if arguments.status is None else JobRunStatus(arguments.status),
        job_id=arguments.job,
        limit=arguments.limit,
    )
    print(render(asyncio.run(list_jobs(get_settings(), query))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
