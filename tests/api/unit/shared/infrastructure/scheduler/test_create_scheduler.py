"""The scheduler keeps its jobs in the platform's database and runs late jobs after a
restart."""

from agilina_api.shared.infrastructure.scheduler import JOBS_TABLE, create_scheduler
from agilina_api.shared.infrastructure.settings import get_settings


def test_the_scheduler_is_created_with_a_persistent_store_and_in_utc():
    scheduler = create_scheduler(get_settings())  # nothing connects until it starts

    store = scheduler._jobstores["default"]  # noqa: SLF001 - there is no public accessor
    assert store.jobs_t.name == JOBS_TABLE
    assert str(scheduler.timezone) == "UTC"
    assert scheduler.running is False


def test_a_job_whose_time_passed_while_down_still_runs_once_and_never_twice_at_a_time():
    defaults = create_scheduler(get_settings())._job_defaults  # noqa: SLF001

    assert defaults["misfire_grace_time"] is None
    assert defaults["coalesce"] is True
    assert defaults["max_instances"] == 1
