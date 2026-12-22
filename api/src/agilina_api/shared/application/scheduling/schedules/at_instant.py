from dataclasses import dataclass
from datetime import datetime

from agilina_api.shared.application.scheduling.errors import InvalidScheduleError


@dataclass(frozen=True)
class AtInstant:
    """Run once, at ``instant``. It must carry its zone: a naive time would be read in the
    zone of whichever machine runs it (AD-20)."""

    instant: datetime

    def __post_init__(self) -> None:
        if self.instant.tzinfo is None or self.instant.utcoffset() is None:
            raise InvalidScheduleError("The instant of a job must carry its time zone")
