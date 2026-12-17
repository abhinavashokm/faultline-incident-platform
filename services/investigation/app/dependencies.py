from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from faultline_auth import Principal, get_principal, http_bearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.investigations.service import InvestigationService


def get_investigation_service(request: Request) -> InvestigationService:
    """Return the application-scoped InvestigationService instance."""
    return request.app.state.investigation_service


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials, Depends(http_bearer)]
DbSession = Annotated[AsyncSession, Depends(get_session)]
InvestigationServiceDep = Annotated[InvestigationService, Depends(get_investigation_service)]

__all__ = [
    "BearerCredentials",
    "CurrentPrincipal",
    "DbSession",
    "InvestigationServiceDep",
    "Principal",
    "get_investigation_service",
    "get_principal",
    "get_session",
    "http_bearer",
]
