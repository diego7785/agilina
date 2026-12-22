"""When a job runs: once at an instant, or every time a crontab matches."""

from agilina_api.shared.application.scheduling.schedules.at_instant import AtInstant
from agilina_api.shared.application.scheduling.schedules.cron import Cron

Schedule = AtInstant | Cron

__all__ = ["AtInstant", "Cron", "Schedule"]
