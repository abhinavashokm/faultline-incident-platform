from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import (
    INTERNAL_ISSUES_DEFAULT_LIMIT,
    INTERNAL_ISSUES_MAX_LIMIT,
    MAX_ISSUE_SEARCH_LENGTH,
    MIN_PAGE_LIMIT,
)
from app.core.db import get_session
from app.errors.schemas import InternalIssueSummary, IssueDetail
from app.errors.service import ErrorsHttpService
from app.internal.dependencies import verify_internal_service_secret

router = APIRouter(
    prefix="/internal",
    tags=["internal"],
    dependencies=[Depends(verify_internal_service_secret)],
)


@router.get(
    "/issues",
    response_model=list[InternalIssueSummary],
)
async def list_internal_issues(
    workspace_id: Annotated[UUID, Query()],
    project_id: Annotated[UUID, Query()],
    session: Annotated[AsyncSession, Depends(get_session)],
    search: Annotated[str | None, Query(max_length=MAX_ISSUE_SEARCH_LENGTH)] = None,
    limit: Annotated[
        int,
        Query(ge=MIN_PAGE_LIMIT, le=INTERNAL_ISSUES_MAX_LIMIT),
    ] = INTERNAL_ISSUES_DEFAULT_LIMIT,
) -> list[InternalIssueSummary]:
    """Internal endpoint for Investigation service to list unresolved issues."""
    service = ErrorsHttpService(session)
    return await service.list_unresolved_issues_summary(
        workspace_id=workspace_id,
        project_id=project_id,
        limit=limit,
        search=search,
    )


@router.get(
    "/issues/{issue_id}",
    response_model=IssueDetail,
)
async def get_internal_issue_detail(
    issue_id: UUID,
    workspace_id: Annotated[UUID, Query()],
    project_id: Annotated[UUID, Query()],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> IssueDetail:
    """Internal endpoint for Investigation service to fetch an issue's live details."""
    service = ErrorsHttpService(session)
    return await service.get_issue_detail(
        workspace_id=workspace_id,
        project_id=project_id,
        issue_id=issue_id,
    )
