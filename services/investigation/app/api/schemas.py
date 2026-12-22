from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.constants import (
    MAX_DOCUMENT_TITLE_LENGTH,
    MAX_RUNBOOK_CONTENT_LENGTH,
    MAX_RUNBOOK_URI_LENGTH,
    MAX_SOLUTION_TEXT_LENGTH,
)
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


class UpsertIncidentSolutionRequest(BaseModel):
    """Request payload to add or update a resolved incident solution in AI knowledge."""

    model_config = ConfigDict(extra="ignore")

    title: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_DOCUMENT_TITLE_LENGTH
        ),
    ]
    description: str | None = None
    issues: list[IncidentIssueSnapshot] = Field(default_factory=list)
    root_cause: str | None = Field(default=None, max_length=MAX_SOLUTION_TEXT_LENGTH)
    solution: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_SOLUTION_TEXT_LENGTH),
    ]


class IncidentSolutionResponse(BaseModel):
    """Persisted resolved incident solution indexed for AI knowledge retrieval."""

    document_id: UUID
    incident_id: UUID
    status: str
    root_cause: str | None
    solution: str
    updated_at: datetime
    created_at: datetime


class CreateRunbookRequest(BaseModel):
    """Request payload to create and index a project runbook."""

    model_config = ConfigDict(extra="ignore")

    title: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_DOCUMENT_TITLE_LENGTH
        ),
    ]
    content: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_RUNBOOK_CONTENT_LENGTH
        ),
    ]
    source_uri: str | None = Field(default=None, max_length=MAX_RUNBOOK_URI_LENGTH)


class UpdateRunbookRequest(BaseModel):
    """Request payload to update and re-index a project runbook."""

    model_config = ConfigDict(extra="ignore")

    title: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_DOCUMENT_TITLE_LENGTH
        ),
    ]
    content: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_RUNBOOK_CONTENT_LENGTH
        ),
    ]


class RunbookSummaryResponse(BaseModel):
    """Summary metadata for a project runbook."""

    document_id: UUID
    project_id: UUID
    title: str
    source_uri: str | None
    status: str
    updated_at: datetime
    created_at: datetime


class RunbookDetailResponse(RunbookSummaryResponse):
    """Full runbook response including markdown content."""

    content: str
