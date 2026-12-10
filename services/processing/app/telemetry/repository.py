from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors.models import Issue
from app.perf.models import MetricBucket


class TelemetryRepository:
    """Read-only queries for project telemetry recency."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_last_error_at(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
    ) -> datetime | None:
        stmt = select(func.max(Issue.last_seen_at)).where(
            Issue.workspace_id == workspace_id,
            Issue.project_id == project_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_last_perf_at(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
    ) -> datetime | None:
        stmt = select(func.max(MetricBucket.updated_at)).where(
            MetricBucket.workspace_id == workspace_id,
            MetricBucket.project_id == project_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()
