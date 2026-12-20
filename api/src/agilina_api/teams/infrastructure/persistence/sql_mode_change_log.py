from sqlalchemy.ext.asyncio import AsyncSession

from agilina_api.teams.application.dtos import ModeChangeRecord
from agilina_api.teams.application.ports.outbound import ModeChangeLog
from agilina_api.teams.infrastructure.persistence.mode_change_audit import to_audit_row


class SqlModeChangeLog(ModeChangeLog):
    """``ModeChangeLog`` inside a unit of work: it writes in the transaction's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(self, change: ModeChangeRecord) -> None:
        self._session.add(to_audit_row(change))
        await self._session.flush()
