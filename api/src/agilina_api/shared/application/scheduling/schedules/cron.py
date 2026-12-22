from dataclasses import dataclass

from agilina_api.shared.application.scheduling.errors import InvalidScheduleError

CRONTAB_FIELDS = 5
"""Minute, hour, day of the month, month and day of the week."""


@dataclass(frozen=True)
class Cron:
    """Run every time the crontab ``expression`` matches, read in ``timezone`` (UTC unless a
    story needs the daylight-saving changes of a zone, AD-31).

    Only the shape is checked here; whether every field makes sense is the scheduler's to
    say when the job is registered.
    """

    expression: str
    timezone: str = "UTC"

    def __post_init__(self) -> None:
        if len(self.expression.split()) != CRONTAB_FIELDS:
            raise InvalidScheduleError(
                f"A crontab has {CRONTAB_FIELDS} fields: minute hour day month weekday"
            )
        if not self.timezone.strip():
            raise InvalidScheduleError("The time zone of a crontab cannot be blank")
