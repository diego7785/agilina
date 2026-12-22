"""The test job only says it is alive."""

import logging

from agilina_api.shared.application.scheduling.heartbeat_task import HeartbeatTask
from tests.api.builders import NOW
from tests.api.doubles import FakeClock


async def test_the_heartbeat_logs_the_time_it_ran(caplog):
    with caplog.at_level(logging.INFO):
        await HeartbeatTask(FakeClock())(None, {})

    assert f"Scheduler heartbeat at {NOW.isoformat()}" in caplog.text
