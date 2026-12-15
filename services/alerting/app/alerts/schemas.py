from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

from app.core.constants import (
    MAX_ENVIRONMENT_LENGTH,
    MAX_RULE_NAME_LENGTH,
    MAX_RULE_TYPE_LENGTH,
    MAX_SEVERITY_LENGTH,
)


def _serialize_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


UtcDatetime = Annotated[
    datetime,
    PlainSerializer(_serialize_utc, return_type=str | None, when_used="json"),
]


class AlertRuleChannelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    channel_type: str


class AlertRuleBase(BaseModel):
    name: str = Field(..., max_length=MAX_RULE_NAME_LENGTH)
    rule_type: str = Field(..., max_length=MAX_RULE_TYPE_LENGTH)
    conditions: dict[str, Any] = Field(default_factory=dict)
    recovery_conditions: dict[str, Any] | None = None
    severity: str = Field(default="warning", max_length=MAX_SEVERITY_LENGTH)
    environment: str | None = Field(default=None, max_length=MAX_ENVIRONMENT_LENGTH)
    enabled: bool = True
    minimum_event_count: int | None = None
    window_seconds: int | None = None
    cooldown_seconds: int | None = None


class AlertRuleCreate(AlertRuleBase):
    channel_ids: list[UUID] = Field(default_factory=list)


class AlertRuleUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=MAX_RULE_NAME_LENGTH)
    rule_type: str | None = Field(default=None, max_length=MAX_RULE_TYPE_LENGTH)
    conditions: dict[str, Any] | None = None
    recovery_conditions: dict[str, Any] | None = None
    severity: str | None = Field(default=None, max_length=MAX_SEVERITY_LENGTH)
    environment: str | None = Field(default=None, max_length=MAX_ENVIRONMENT_LENGTH)
    enabled: bool | None = None
    minimum_event_count: int | None = None
    window_seconds: int | None = None
    cooldown_seconds: int | None = None
    channel_ids: list[UUID] | None = None


class AlertRuleResponse(AlertRuleBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    created_by: UUID | None = None
    channels: list[AlertRuleChannelResponse] = Field(default_factory=list)
    created_at: UtcDatetime
    updated_at: UtcDatetime | None = None


class AlertRulePaginationMeta(BaseModel):
    limit: int
    has_more: bool
    next_cursor: str | None = None


class AlertRuleListResponse(BaseModel):
    items: list[AlertRuleResponse]
    meta: AlertRulePaginationMeta


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    rule_id: UUID
    state_id: UUID
    title: str
    severity: str
    status: str
    occurrence_count: int
    first_triggered_at: UtcDatetime
    last_triggered_at: UtcDatetime
    acknowledged_by: UUID | None = None
    acknowledged_at: UtcDatetime | None = None
    recovered_at: UtcDatetime | None = None
    details: dict[str, Any] | None = None
    created_at: UtcDatetime
    updated_at: UtcDatetime | None = None
