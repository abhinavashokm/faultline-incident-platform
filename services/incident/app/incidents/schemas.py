from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_serializer

from app.core.constants import MAX_INCIDENT_TITLE_LENGTH, MAX_SEVERITY_LENGTH

Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_INCIDENT_TITLE_LENGTH),
]
Severity = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_SEVERITY_LENGTH)
]


class CreateIncidentRequest(BaseModel):
    title: Title
    severity: Severity
    description: str | None = None
    related_issue_ids: list[UUID] = Field(default_factory=list)
    assignee_id: UUID | None = None


class UpdateIncidentDetailsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    severity: Severity
    description: str | None
    related_issue_ids: list[UUID] | None = None


class CreatedIncident(BaseModel):
    id: UUID
    title: str
    severity: str
    status: str

    model_config = ConfigDict(from_attributes=True)


class _IncidentWithStartedAt(CreatedIncident):
    started_at: datetime

    @field_serializer("started_at")
    def serialize_started_at(self, value: datetime) -> str:
        return utc_isoformat(value)


class IncidentListItem(_IncidentWithStartedAt):
    assignee_id: UUID | None = Field(validation_alias="assigned_to")


def utc_isoformat(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.isoformat()


IncidentStatus = Literal["open", "investigating", "mitigated", "resolved"]


class UpdateIncidentStatusRequest(BaseModel):
    status: IncidentStatus
    note: str | None = None


class UpdatedIncidentStatus(BaseModel):
    id: UUID
    status: IncidentStatus
    resolved_at: datetime | None

    @field_serializer("resolved_at")
    def serialize_resolved_at(self, value: datetime | None) -> str | None:
        return utc_isoformat(value) if value is not None else None


class RelatedIssue(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    issue_id: UUID
    issue_title: str | None
    error_type: str | None
    occurrence_count: int | None


class TimelineEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_type: str
    message: str
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return utc_isoformat(value)


class IncidentDetail(_IncidentWithStartedAt):
    description: str | None
    related_issues: list[RelatedIssue]
    timeline: list[TimelineEntry]
    resolved_at: datetime | None

    @field_serializer("resolved_at")
    def serialize_resolved_at(self, value: datetime | None) -> str | None:
        return utc_isoformat(value) if value is not None else None


class IssueSnapshot(BaseModel):
    id: UUID
    title: str
    exception_type: str | None = None
    first_seen: datetime
    last_seen: datetime
    occurrence_count: int
