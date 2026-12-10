from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from faultline_auth import Principal, get_principal
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.telemetry.schemas import TelemetryStatusResponse
from app.telemetry.service import TelemetryService

router = APIRouter(tags=["telemetry"])


@router.get(
    "/projects/{project_id}/telemetry/status",
    response_model=TelemetryStatusResponse,
)
async def get_telemetry_status(
    project_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TelemetryStatusResponse:
    service = TelemetryService(session)
    return await service.get_telemetry_status(
        workspace_id=principal.workspace_id,
        project_id=project_id,
    )
