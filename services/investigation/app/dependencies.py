from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials
from faultline_auth import Principal, get_principal, http_bearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session

CurrentPrincipal = Annotated[Principal, Depends(get_principal)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials, Depends(http_bearer)]
DbSession = Annotated[AsyncSession, Depends(get_session)]

__all__ = [
    "BearerCredentials",
    "CurrentPrincipal",
    "DbSession",
    "Principal",
    "get_principal",
    "get_session",
    "http_bearer",
]
