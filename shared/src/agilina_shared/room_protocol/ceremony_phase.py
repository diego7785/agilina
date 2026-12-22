from enum import StrEnum


class CeremonyPhase(StrEnum):
    """Where the ceremony is, as the room shows it."""

    WAITING = "waiting"
    IN_PROGRESS = "in_progress"
    CLOSED = "closed"
    DEGRADED = "degraded"
