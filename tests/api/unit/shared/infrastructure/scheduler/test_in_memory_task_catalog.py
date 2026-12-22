"""The catalog of tasks finds a task by its name."""

from agilina_api.shared.application.scheduling.dtos import RegisteredTask
from agilina_api.shared.infrastructure.scheduler import InMemoryTaskCatalog
from tests.api.builders import TASK
from tests.api.doubles import RecordingTask


def test_a_task_is_found_by_its_name_and_an_unknown_one_is_not():
    registered = RegisteredTask(RecordingTask())
    catalog = InMemoryTaskCatalog({TASK: registered})

    assert catalog.find(TASK) is registered
    assert catalog.find("tests.unknown") is None
