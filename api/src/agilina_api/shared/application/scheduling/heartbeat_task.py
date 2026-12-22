import logging

from agilina_api.shared.application.ports import Clock
from agilina_api.shared.application.scheduling.dtos import JobPayload

logger = logging.getLogger(__name__)

HEARTBEAT_TASK = "scheduler.heartbeat"
HEARTBEAT_JOB_ID = "scheduler.heartbeat"


class HeartbeatTask:
    """The test job of the scheduler (AGI-55): at a fixed time it says it is alive. Its runs
    in the log show that the scheduler fires on time, keeps its jobs across restarts and
    records each one; it touches nothing."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    async def __call__(self, tenant: str | None, payload: JobPayload) -> None:
        logger.info("Scheduler heartbeat at %s", self._clock.now().isoformat())
