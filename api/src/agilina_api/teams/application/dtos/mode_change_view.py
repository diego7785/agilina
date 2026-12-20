from dataclasses import dataclass
from datetime import datetime

from agilina_api.teams.application.dtos.mode_changer import ModeChanger
from agilina_shared.enums import OperationMode


@dataclass(frozen=True)
class ModeChangeView:
    """One entry of the history of a team's mode: when, by whom and from which to which."""

    previous_mode: OperationMode
    mode: OperationMode
    changed_at: datetime
    changed_by: ModeChanger | None
