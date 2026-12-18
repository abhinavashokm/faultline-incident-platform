from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.knowledge.retriever import IncidentIssueSnapshot


class CreateIncidentInvestigationRequest(BaseModel):
    """Request payload to start an asynchronous incident investigation."""

    model_config = ConfigDict(extra="ignore")

    title: str | None = None
    description: str | None = None
    issues: list[IncidentIssueSnapshot] = Field(default_factory=list)


class CreateInvestigationResponse(BaseModel):
    """Accepted response returned when an investigation is queued."""

    investigation_id: UUID
    status: str


class EvidenceItemResponse(BaseModel):
    """Persisted evidence item returned with an investigation."""

    id: UUID
    source_type: str
    source_record_id: UUID | None
    source_reference: str | None
    collection_status: str
    evidence_summary: str | None
    relevance_score: Decimal | None
    cited_by_llm: bool
    collected_at: datetime
    metadata: dict[str, object] | None


class RecommendationItemResponse(BaseModel):
    """Persisted recommendation returned with an investigation."""

    id: UUID
    action_type: str
    description: str
    rationale: str | None
    priority: str | None
    status: str
    created_at: datetime


class InvestigationDetailResponse(BaseModel):
    """Full investigation details including evidence and recommendations."""

    investigation_id: UUID
    workspace_id: UUID
    project_id: UUID
    subject_type: str
    subject_id: UUID
    status: str
    summary: str | None
    likely_cause: str | None
    confidence_label: str | None
    model_name: str | None
    started_at: datetime | None
    completed_at: datetime | None
    error_message: str | None
    created_at: datetime
    evidence: list[EvidenceItemResponse]
    recommendations: list[RecommendationItemResponse]
