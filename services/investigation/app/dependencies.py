from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from faultline_auth import Principal, get_principal, http_bearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.investigations.service import InvestigationService
from app.investigations.worker import InvestigationWorker
from app.knowledge.service import KnowledgeIndexerService


def get_investigation_service(request: Request) -> InvestigationService:
    """Return the application-scoped InvestigationService instance."""
    return request.app.state.investigation_service


def get_investigation_worker(request: Request) -> InvestigationWorker:
    """Return the application-scoped InvestigationWorker instance."""
    return request.app.state.investigation_worker


def get_knowledge_indexer(request: Request) -> KnowledgeIndexerService:
    """Return the application-scoped KnowledgeIndexerService instance."""
    return request.app.state.knowledge_indexer


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials, Depends(http_bearer)]
DbSession = Annotated[AsyncSession, Depends(get_session)]
InvestigationServiceDep = Annotated[InvestigationService, Depends(get_investigation_service)]
InvestigationWorkerDep = Annotated[InvestigationWorker, Depends(get_investigation_worker)]
KnowledgeIndexerDep = Annotated[KnowledgeIndexerService, Depends(get_knowledge_indexer)]

__all__ = [
    "BearerCredentials",
    "CurrentPrincipal",
    "DbSession",
    "InvestigationServiceDep",
    "InvestigationWorkerDep",
    "KnowledgeIndexerDep",
    "Principal",
    "get_investigation_service",
    "get_investigation_worker",
    "get_knowledge_indexer",
    "get_principal",
    "get_session",
    "http_bearer",
]
