from uuid import UUID

from fastapi import APIRouter, status

from app.api.schemas import (
    CreateIncidentInvestigationRequest,
    CreateInvestigationResponse,
    EvidenceItemResponse,
    IncidentSolutionResponse,
    InvestigationDetailResponse,
    RecommendationItemResponse,
    UpsertIncidentSolutionRequest,
)
from app.core.exceptions import NotFoundError
from app.dependencies import (
    CurrentPrincipal,
    InvestigationServiceDep,
    InvestigationWorkerDep,
    KnowledgeIndexerDep,
)
from app.knowledge.retriever import IncidentSnapshot

router = APIRouter(
    prefix="/api/v1/projects/{project_id}/incidents/{incident_id}/investigations",
    tags=["investigations"],
)


@router.post(
    "",
    response_model=CreateInvestigationResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_incident_investigation(
    project_id: UUID,
    incident_id: UUID,
    body: CreateIncidentInvestigationRequest,
    principal: CurrentPrincipal,
    service: InvestigationServiceDep,
    worker: InvestigationWorkerDep,
) -> CreateInvestigationResponse:
    """Create a pending incident investigation and wake the async execution worker."""
    snapshot = IncidentSnapshot(
        title=body.title,
        description=body.description,
        issues=body.issues,
    )
    investigation = await service.create_investigation(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        subject_type="incident",
        subject_id=incident_id,
        snapshot=snapshot,
    )
    worker.notify()
    return CreateInvestigationResponse(
        investigation_id=investigation.id,
        status=investigation.status,
    )


@router.get(
    "/latest",
    response_model=InvestigationDetailResponse,
    status_code=status.HTTP_200_OK,
)
async def get_latest_incident_investigation(
    project_id: UUID,
    incident_id: UUID,
    principal: CurrentPrincipal,
    service: InvestigationServiceDep,
) -> InvestigationDetailResponse:
    """Fetch the latest investigation for an incident within the authenticated workspace."""
    details = await service.get_latest_investigation(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        subject_type="incident",
        subject_id=incident_id,
    )
    if details is None:
        raise NotFoundError("The requested resource was not found")

    inv = details.investigation
    return InvestigationDetailResponse(
        investigation_id=inv.id,
        workspace_id=inv.workspace_id,
        project_id=inv.project_id,
        subject_type=inv.subject_type,
        subject_id=inv.subject_id,
        status=inv.status,
        summary=inv.summary,
        likely_cause=inv.likely_cause,
        confidence_label=inv.confidence_label,
        model_name=inv.model_name,
        started_at=inv.started_at,
        completed_at=inv.completed_at,
        error_message=inv.error_message,
        created_at=inv.created_at,
        evidence=[
            EvidenceItemResponse(
                id=ev.id,
                source_type=ev.source_type,
                source_record_id=ev.source_record_id,
                source_reference=ev.source_reference,
                collection_status=ev.collection_status,
                evidence_summary=ev.evidence_summary,
                relevance_score=ev.relevance_score,
                cited_by_llm=ev.cited_by_llm,
                collected_at=ev.collected_at,
                metadata=ev.evidence_metadata,
            )
            for ev in details.evidence
        ],
        recommendations=[
            RecommendationItemResponse(
                id=rec.id,
                action_type=rec.action_type,
                description=rec.description,
                rationale=rec.rationale,
                priority=rec.priority,
                status=rec.status,
                created_at=rec.created_at,
            )
            for rec in details.recommendations
        ],
    )


@router.get(
    "/solution",
    response_model=IncidentSolutionResponse,
    status_code=status.HTTP_200_OK,
)
async def get_incident_solution(
    project_id: UUID,
    incident_id: UUID,
    principal: CurrentPrincipal,
    indexer: KnowledgeIndexerDep,
) -> IncidentSolutionResponse:
    """Fetch the AI knowledge solution saved for a resolved incident."""
    saved = await indexer.get_resolved_incident_solution(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        incident_id=incident_id,
    )
    if saved is None:
        raise NotFoundError("The requested resource was not found")

    return IncidentSolutionResponse(
        document_id=saved.document_id,
        incident_id=saved.incident_id,
        status=saved.status,
        root_cause=saved.root_cause,
        solution=saved.solution,
        updated_at=saved.updated_at,
        created_at=saved.created_at,
    )


@router.put(
    "/solution",
    response_model=IncidentSolutionResponse,
    status_code=status.HTTP_200_OK,
)
async def upsert_incident_solution(
    project_id: UUID,
    incident_id: UUID,
    body: UpsertIncidentSolutionRequest,
    principal: CurrentPrincipal,
    indexer: KnowledgeIndexerDep,
) -> IncidentSolutionResponse:
    """Index or update a resolved incident's solution in the AI knowledge base."""
    saved = await indexer.index_resolved_incident_solution(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        incident_id=incident_id,
        title=body.title,
        description=body.description,
        issues=body.issues,
        root_cause=body.root_cause,
        solution=body.solution,
    )
    return IncidentSolutionResponse(
        document_id=saved.document_id,
        incident_id=saved.incident_id,
        status=saved.status,
        root_cause=saved.root_cause,
        solution=saved.solution,
        updated_at=saved.updated_at,
        created_at=saved.created_at,
    )
