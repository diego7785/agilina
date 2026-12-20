from pydantic import BaseModel, ConfigDict, Field

from agilina_shared.enums import OperationMode


class ChangeTeamModeRequest(BaseModel):
    """Only the new mode: the team comes from the path."""

    # An unknown field (``team_id``…) is refused, not silently ignored.
    model_config = ConfigDict(extra="forbid")

    mode: OperationMode = Field(description="The mode the team moves to.")
