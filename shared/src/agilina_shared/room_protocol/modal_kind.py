from enum import StrEnum


class ModalKind(StrEnum):
    """The questions the agent asks one person on screen instead of out loud."""

    STILL_TALKING = "still_talking"
    """After a silence: «Ya terminé» or «Sigo hablando»."""
    START_DAILY_PROMPT = "start_daily_prompt"
    """Five minutes after the scheduled time, to the Admin or Scrum Master (AGI-71)."""
    CLOSE_CONFIRMATION = "close_confirmation"
    """Closing with turns still pending (AGI-78)."""
