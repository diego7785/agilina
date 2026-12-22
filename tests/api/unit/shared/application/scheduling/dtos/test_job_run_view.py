"""A failure is final when nothing will try it again."""

from datetime import timedelta

from tests.api.builders import NOW, JobRunViewBuilder


def test_a_failure_with_a_retry_waiting_is_not_final():
    view = JobRunViewBuilder().failed("RuntimeError: boom", NOW + timedelta(minutes=1)).build()

    assert view.final is False


def test_a_failure_without_a_retry_is_final():
    assert JobRunViewBuilder().failed("RuntimeError: boom").build().final is True


def test_a_completed_attempt_is_not_a_final_failure():
    assert JobRunViewBuilder().build().final is False
