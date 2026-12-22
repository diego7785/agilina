from dataclasses import dataclass

from agilina_api.shared.application.scheduling.dtos import JobSpec


@dataclass(frozen=True)
class ScheduleJob:
    job: JobSpec
