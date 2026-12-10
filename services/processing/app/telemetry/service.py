from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.telemetry.repository import TelemetryRepository
from app.telemetry.schemas import TelemetryStatusResponse


def _normalize_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class TelemetryService:
    """Computes latest telemetry timestamps for a project."""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = TelemetryRepository(session)

    async def get_telemetry_status(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
    ) -> TelemetryStatusResponse:
        last_error_at = _normalize_utc(
            await self._repo.get_last_error_at(
                workspace_id=workspace_id,
                project_id=project_id,
            )
        )
        last_perf_at = _normalize_utc(
            await self._repo.get_last_perf_at(
                workspace_id=workspace_id,
                project_id=project_id,
            )
        )

        candidates = [dt for dt in (last_error_at, last_perf_at) if dt is not None]
        last_telemetry_at = max(candidates) if candidates else None

        return TelemetryStatusResponse(
            last_telemetry_at=last_telemetry_at,
            last_error_at=last_error_at,
            last_perf_at=last_perf_at,
        )
