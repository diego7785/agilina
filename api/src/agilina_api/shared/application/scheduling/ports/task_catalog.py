from typing import Protocol

from agilina_api.shared.application.scheduling.dtos import RegisteredTask


class TaskCatalog(Protocol):
    """The tasks the scheduler knows how to run, by name (``scheduler.heartbeat``)."""

    def find(self, task: str) -> RegisteredTask | None: ...
