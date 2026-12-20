"""Read side of the history of a team's mode: straight SQL on ``audit_log``."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agilina_api.teams.application.dtos import ModeChangeRecord
from agilina_api.teams.application.ports.outbound import ModeChangeQueries
from agilina_api.teams.infrastructure.persistence.mode_change_audit import (
    MODE_CHANGED_ACTION,
    to_record,
)
from agilina_api.teams.infrastructure.persistence.orm_models import AuditLogRow


class SqlModeChangeQueries(ModeChangeQueries):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def list_for_team(self, team_id: UUID) -> tuple[ModeChangeRecord, ...]:
        # Served by the ``audit_log_team_idx`` index.
        statement = (
            select(AuditLogRow)
            .where(AuditLogRow.team_id == team_id, AuditLogRow.action == MODE_CHANGED_ACTION)
            .order_by(AuditLogRow.occurred_at.desc(), AuditLogRow.id)
        )
        async with self._session_factory() as session:
            rows = (await session.execute(statement)).scalars().all()
        return tuple(
            to_record(
                change_id=row.id,
                team_id=team_id,
                changed_by=row.actor_user_id,
                metadata=row.metadata_,
                changed_at=row.occurred_at,
            )
            for row in rows
        )
