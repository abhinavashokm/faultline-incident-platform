import logging

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import text

from app.dependencies import DbSession

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/healthz", status_code=status.HTTP_200_OK)
async def healthz() -> dict[str, str]:
    """Liveness probe. Confirms the process is running without touching the database."""
    return {"status": "ok"}


@router.get("/readyz", status_code=status.HTTP_200_OK)
async def readyz(session: DbSession) -> dict[str, str]:
    """Readiness probe. Verifies database connectivity."""
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        logger.warning("Readiness probe database check failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service not ready: database unavailable",
        ) from exc

    return {"status": "ok", "database": "ok"}
