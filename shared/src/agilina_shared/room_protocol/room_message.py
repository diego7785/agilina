from pydantic import BaseModel, ConfigDict


class RoomMessage(BaseModel):
    """Base of what the agent sends: the system writes it, so an unknown field is a bug and
    fails right away, as in the worker ↔ API contract."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    def to_json(self) -> str:
        """The payload as it travels: compact, and without the fields that do not apply."""
        return self.model_dump_json(exclude_none=True)
