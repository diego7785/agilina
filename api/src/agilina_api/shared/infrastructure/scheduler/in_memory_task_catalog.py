from collections.abc import Mapping

from agilina_api.shared.application.scheduling.dtos import RegisteredTask
from agilina_api.shared.application.scheduling.ports import TaskCatalog


class InMemoryTaskCatalog(TaskCatalog):
    """The tasks are code, not data: the catalog is built once, in ``bootstrap``."""

    def __init__(self, tasks: Mapping[str, RegisteredTask]) -> None:
        self._tasks = dict(tasks)

    def find(self, task: str) -> RegisteredTask | None:
        return self._tasks.get(task)
