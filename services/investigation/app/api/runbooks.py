from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.schemas import (
    CreateRunbookRequest,
    RunbookDetailResponse,
    RunbookSummaryResponse,
    UpdateRunbookRequest,
)
from app.core.exceptions import NotFoundError
from app.dependencies import CurrentPrincipal, KnowledgeIndexerDep

router = APIRouter(
    prefix="/api/v1/projects/{project_id}/runbooks",
    tags=["runbooks"],
)


@router.get(
    "",
    response_model=list[RunbookSummaryResponse],
    status_code=status.HTTP_200_OK,
)
async def list_runbooks(
    project_id: UUID,
    principal: CurrentPrincipal,
    indexer: KnowledgeIndexerDep,
) -> list[RunbookSummaryResponse]:
    """List runbooks indexed for a project within the authenticated workspace."""
    items = await indexer.list_runbooks(
        workspace_id=principal.workspace_id,
        project_id=project_id,
    )
    return [
        RunbookSummaryResponse(
            document_id=item.document_id,
            project_id=item.project_id,
            title=item.title,
            source_uri=item.source_uri,
            status=item.status,
            updated_at=item.updated_at,
            created_at=item.created_at,
        )
        for item in items
    ]


@router.post(
    "",
    response_model=RunbookDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_runbook(
    project_id: UUID,
    body: CreateRunbookRequest,
    principal: CurrentPrincipal,
    indexer: KnowledgeIndexerDep,
) -> RunbookDetailResponse:
    """Create and index a runbook for a project within the authenticated workspace."""
    saved = await indexer.create_runbook(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        title=body.title,
        content=body.content,
        source_uri=body.source_uri,
    )
    return RunbookDetailResponse(
        document_id=saved.document_id,
        project_id=saved.project_id,
        title=saved.title,
        source_uri=saved.source_uri,
        status=saved.status,
        content=saved.content,
        updated_at=saved.updated_at,
        created_at=saved.created_at,
    )


@router.get(
    "/{document_id}",
    response_model=RunbookDetailResponse,
    status_code=status.HTTP_200_OK,
)
async def get_runbook(
    project_id: UUID,
    document_id: UUID,
    principal: CurrentPrincipal,
    indexer: KnowledgeIndexerDep,
) -> RunbookDetailResponse:
    """Fetch a runbook and its content within the authenticated workspace."""
    saved = await indexer.get_runbook(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        document_id=document_id,
    )
    if saved is None:
        raise NotFoundError("The requested resource was not found")

    return RunbookDetailResponse(
        document_id=saved.document_id,
        project_id=saved.project_id,
        title=saved.title,
        source_uri=saved.source_uri,
        status=saved.status,
        content=saved.content,
        updated_at=saved.updated_at,
        created_at=saved.created_at,
    )


@router.put(
    "/{document_id}",
    response_model=RunbookDetailResponse,
    status_code=status.HTTP_200_OK,
)
async def update_runbook(
    project_id: UUID,
    document_id: UUID,
    body: UpdateRunbookRequest,
    principal: CurrentPrincipal,
    indexer: KnowledgeIndexerDep,
) -> RunbookDetailResponse:
    """Update and re-index a runbook within the authenticated workspace."""
    saved = await indexer.update_runbook(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        document_id=document_id,
        title=body.title,
        content=body.content,
    )
    if saved is None:
        raise NotFoundError("The requested resource was not found")

    return RunbookDetailResponse(
        document_id=saved.document_id,
        project_id=saved.project_id,
        title=saved.title,
        source_uri=saved.source_uri,
        status=saved.status,
        content=saved.content,
        updated_at=saved.updated_at,
        created_at=saved.created_at,
    )


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_runbook(
    project_id: UUID,
    document_id: UUID,
    principal: CurrentPrincipal,
    indexer: KnowledgeIndexerDep,
) -> Response:
    """Delete a runbook and its embedded chunks within the authenticated workspace."""
    deleted = await indexer.delete_runbook(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        document_id=document_id,
    )
    if not deleted:
        raise NotFoundError("The requested resource was not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
