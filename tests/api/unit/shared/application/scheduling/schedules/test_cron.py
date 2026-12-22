"""A recurring job runs every time its crontab of five fields matches."""

import pytest

from agilina_api.shared.application.scheduling.errors import InvalidScheduleError
from agilina_api.shared.application.scheduling.schedules import Cron


def test_a_crontab_is_read_in_utc_unless_a_zone_is_given():
    assert Cron("0 6 * * *").timezone == "UTC"
    assert Cron("0 9 * * 1-5", "America/Bogota").timezone == "America/Bogota"


@pytest.mark.parametrize("expression", ["", "0 6 * *", "0 6 * * * *", "@daily"])
def test_a_crontab_that_is_not_five_fields_is_refused(expression: str):
    with pytest.raises(InvalidScheduleError, match="5 fields"):
        Cron(expression)


def test_a_blank_zone_is_refused():
    with pytest.raises(InvalidScheduleError, match="time zone"):
        Cron("0 6 * * *", " ")
