from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from agilina_api.teams.presentation.http.schemas.mode_changer_response import ModeChangerResponse
from agilina_shared.enums import OperationMode, RoleLabel


class TeamModeResponse(BaseModel):
    team_id: UUID
    mode: OperationMode = Field(description="How Agilina works in the team now.")
    label: RoleLabel = Field(
        description=(
            "The label of the user who asks in this mode: `scrum_master` for an admin in "
            "`support`, `admin` in `autonomous`. The interface shows it in the team's header."
        )
    )
    changed_at: datetime | None = Field(
        description="When the mode last changed, in UTC; `null` if it never has."
    )
    changed_by: ModeChangerResponse | None = Field(
        description="Who made the last change; `null` if the mode never changed."
    )
