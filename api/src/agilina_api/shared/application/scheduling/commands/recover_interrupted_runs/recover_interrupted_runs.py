from dataclasses import dataclass


@dataclass(frozen=True)
class RecoverInterruptedRuns:
    """Run once at start-up, before the scheduler starts."""
