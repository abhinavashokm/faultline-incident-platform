import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from faultline_auth import Principal, get_principal
from app.adapters.heartbeat_store import HeartbeatStore
from app.adapters.key_resolver import (
    InvalidKeyError,
    KeyResolverUnavailableError,
    ProjectKeyResolver,
)
from app.dependencies import get_heartbeat_store, get_key_resolver, get_project_key
from app.schemas.heartbeat import (
    SdkHealthResponse,
    SdkHeartbeatRequest,
    SdkHeartbeatResponse,
)
from app.services.ingestion import (
    AuthenticationError,
    RateLimitExceededError,
    ServiceUnavailableError,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/ingest/heartbeat",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=SdkHeartbeatResponse,
)
async def ingest_heartbeat(
    payload: SdkHeartbeatRequest,
    project_api_key: Annotated[str | None, Depends(get_project_key)],
    key_resolver: Annotated[ProjectKeyResolver, Depends(get_key_resolver)],
    heartbeat_store: Annotated[HeartbeatStore, Depends(get_heartbeat_store)],
) -> SdkHeartbeatResponse:
    """Authenticate an SDK heartbeat with a project API key and record it in Redis."""
    if not project_api_key:
        raise AuthenticationError("Missing project key")

    try:
        resolved = await key_resolver.resolve(project_api_key)
    except InvalidKeyError as exc:
        raise AuthenticationError("Invalid or revoked project key") from exc
    except KeyResolverUnavailableError as exc:
        raise ServiceUnavailableError("Authentication backend temporarily unavailable") from exc

    allowed, retry_after = await heartbeat_store.is_allowed(resolved.project_id)
    if not allowed:
        raise RateLimitExceededError(retry_after=retry_after)

    try:
        await heartbeat_store.record_heartbeat(
            workspace_id=resolved.workspace_id,
            project_id=resolved.project_id,
            payload=payload,
        )
    except Exception as exc:
        logger.warning("Failed to record SDK heartbeat in Redis: %s", exc)
        raise ServiceUnavailableError("Heartbeat store temporarily unavailable") from exc

    return SdkHeartbeatResponse(status="accepted")


@router.get(
    "/projects/{project_id}/sdk-health",
    response_model=SdkHealthResponse,
)
async def get_sdk_health(
    project_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    heartbeat_store: Annotated[HeartbeatStore, Depends(get_heartbeat_store)],
) -> SdkHealthResponse:
    """Return active SDK instance health for a project in the authenticated workspace."""
    try:
        return await heartbeat_store.get_sdk_health(
            workspace_id=principal.workspace_id,
            project_id=project_id,
        )
    except Exception as exc:
        logger.warning("Failed to read SDK health from Redis: %s", exc)
        raise ServiceUnavailableError("Heartbeat store temporarily unavailable") from exc
