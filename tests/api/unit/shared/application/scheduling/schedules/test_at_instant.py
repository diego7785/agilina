"""A one-off job runs at an instant that carries its zone."""

from datetime import datetime

import pytest

from agilina_api.shared.application.scheduling.errors import InvalidScheduleError
from agilina_api.shared.application.scheduling.schedules import AtInstant
from tests.api.builders import NOW


def test_an_instant_with_its_zone_is_a_valid_schedule():
    assert AtInstant(NOW).instant == NOW


def test_an_instant_without_a_zone_is_refused():
    with pytest.raises(InvalidScheduleError, match="time zone"):
        AtInstant(datetime(2026, 12, 22, 6, 0))
