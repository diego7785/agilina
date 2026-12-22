from dataclasses import dataclass
from datetime import timedelta


@dataclass(frozen=True)
class RetryPolicy:
    """How many times a job is tried and how long it waits before each new attempt.

    ``delays[n]`` is the wait before attempt ``n + 2``: with the default, the first attempt
    runs at its time, the second a minute after the first failed and the third five minutes
    after the second failed; then the job is left failed. See docs/planificador.md.
    """

    delays: tuple[timedelta, ...] = (timedelta(minutes=1), timedelta(minutes=5))

    @property
    def max_attempts(self) -> int:
        return len(self.delays) + 1

    def delay_after(self, attempt: int) -> timedelta | None:
        """The wait before the attempt that follows ``attempt``; None when it was the last."""
        if attempt < 1 or attempt > len(self.delays):
            return None
        return self.delays[attempt - 1]


DEFAULT_RETRY_POLICY = RetryPolicy()
NO_RETRIES = RetryPolicy(delays=())
