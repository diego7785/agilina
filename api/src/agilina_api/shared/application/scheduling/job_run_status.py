from enum import StrEnum


class JobRunStatus(StrEnum):
    """Where one run of a job stands. A failed run may have a later attempt waiting."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
