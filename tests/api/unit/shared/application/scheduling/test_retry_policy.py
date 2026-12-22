"""The retry policy: three attempts by default, a minute and then five minutes apart."""

from datetime import timedelta

from agilina_api.shared.application.scheduling import (
    DEFAULT_RETRY_POLICY,
    NO_RETRIES,
    RetryPolicy,
)


def test_by_default_a_job_is_tried_three_times_a_minute_and_five_minutes_apart():
    assert DEFAULT_RETRY_POLICY.max_attempts == 3
    assert DEFAULT_RETRY_POLICY.delay_after(1) == timedelta(minutes=1)
    assert DEFAULT_RETRY_POLICY.delay_after(2) == timedelta(minutes=5)
    assert DEFAULT_RETRY_POLICY.delay_after(3) is None


def test_a_task_can_declare_its_own_policy():
    quick = RetryPolicy(delays=(timedelta(seconds=5),) * 4)

    assert quick.max_attempts == 5
    assert quick.delay_after(4) == timedelta(seconds=5)
    assert quick.delay_after(5) is None


def test_without_retries_there_is_a_single_attempt():
    assert NO_RETRIES.max_attempts == 1
    assert NO_RETRIES.delay_after(1) is None


def test_an_attempt_number_out_of_range_has_no_next_attempt():
    assert DEFAULT_RETRY_POLICY.delay_after(0) is None
