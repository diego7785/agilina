from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class ModeChanger:
    """Who changed the mode: the id the change stored and the name identity knows."""

    user_id: UUID
    full_name: str | None
    """``None`` when that account no longer exists."""
