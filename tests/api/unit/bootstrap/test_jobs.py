"""``make jobs``: the state of the scheduler's jobs, for the operator."""

import sys
from datetime import timedelta

import pytest

from agilina_api.bootstrap import jobs
from agilina_api.shared.application.scheduling import JobRunStatus
from agilina_api.shared.application.scheduling.queries.list_job_runs import (
    DEFAULT_LIMIT,
    ListJobRuns,
)
from tests.api.builders import NOW, JobRunViewBuilder


def test_with_no_runs_it_says_so():
    assert jobs.render(()) == "No job runs."


def test_each_attempt_is_a_row_with_its_status_and_a_final_failure_is_marked():
    retry_at = NOW + timedelta(minutes=1)
    table = jobs.render(
        (
            JobRunViewBuilder().for_tenant("acme").pending().build(),
            JobRunViewBuilder().failed("RuntimeError: boom", retry_at).build(),
            JobRunViewBuilder().attempt_number(3).failed("RuntimeError: " + "x" * 200).build(),
        )
    )

    header, pending, retried, final = table.splitlines()
    assert header.split()[:3] == ["SCHEDULED", "FOR", "(UTC)"]
    assert "acme" in pending and "pending" in pending
    assert "1/3" in retried and "failed " in retried and "2026-10-04 12:01:00" in retried
    assert "3/3" in final and "failed (final)" in final
    assert len(final.split("RuntimeError: ")[1]) == jobs.ERROR_WIDTH - len("RuntimeError: ")


@pytest.fixture
def asked(monkeypatch) -> list[ListJobRuns]:
    """``list_jobs`` answers one completed attempt and remembers the query."""
    queries: list[ListJobRuns] = []

    async def list_jobs(settings, query):
        queries.append(query)
        return (JobRunViewBuilder().build(),)

    monkeypatch.setattr(jobs, "list_jobs", list_jobs)
    return queries


def test_by_default_it_shows_the_latest_attempts(asked, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["jobs"])

    assert jobs.main() == 0

    assert asked == [ListJobRuns(status=None, job_id=None, limit=DEFAULT_LIMIT)]
    assert "completed" in capsys.readouterr().out


def test_it_can_be_narrowed_to_a_status_and_a_job(asked, monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        ["jobs", "--status", "failed", "--job", "scheduler.heartbeat", "--limit", "5"],
    )

    jobs.main()

    assert asked == [ListJobRuns(JobRunStatus.FAILED, "scheduler.heartbeat", 5)]


def test_a_limit_below_one_is_refused(asked, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["jobs", "--limit", "0"])

    with pytest.raises(SystemExit):
        jobs.main()

    assert asked == []
