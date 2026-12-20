from datetime import datetime

from pydantic import BaseModel, Field

from agilina_api.teams.presentation.http.schemas.mode_changer_response import ModeChangerResponse
from agilina_shared.enums import OperationMode


class ModeChangeResponse(BaseModel):
    previous_mode: OperationMode
    mode: OperationMode
    changed_at: datetime = Field(description="In UTC; the web shows it in the browser's zone.")
    changed_by: ModeChangerResponse | None = Field(
        description="Who made the change; `null` if the account was deleted."
    )
