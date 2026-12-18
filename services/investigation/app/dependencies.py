from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from faultline_auth import Principal, get_principal, http_bearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.investigations.service import InvestigationService
from app.investigations.worker import InvestigationWorker


def get_investigation_service(request: Request) -> InvestigationService:
    """Return the application-scoped InvestigationService instance."""
    return request.app.state.investigation_service


def get_investigation_worker(request: Request) -> InvestigationWorker:
    """Return the application-scoped InvestigationWorker instance."""
    return request.app.state.investigation_worker


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials, Depends(http_bearer)]
DbSession = Annotated[AsyncSession, Depends(get_session)]
InvestigationServiceDep = Annotated[InvestigationService, Depends(get_investigation_service)]
InvestigationWorkerDep = Annotated[InvestigationWorker, Depends(get_investigation_worker)]

__all__ = [
    "BearerCredentials",
    "CurrentPrincipal",
    "DbSession",
    "InvestigationServiceDep",
    "InvestigationWorkerDep",
    "Principal",
    "get_investigation_service",
    "get_investigation_worker",
    "get_principal",
    "get_session",
    "http_bearer",
]
