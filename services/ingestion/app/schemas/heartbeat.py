from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.core.constants import (
    DEFAULT_ENVIRONMENT,
    MAX_ENVIRONMENT_LENGTH,
    MAX_RELEASE_LENGTH,
    MAX_SDK_VERSION_LENGTH,
    MAX_SERVICE_LENGTH,
)


def _serialize_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


class SdkHeartbeatRequest(BaseModel):
    """Lightweight SDK liveness heartbeat payload."""

    instance_id: UUID
    environment: str = Field(
        default=DEFAULT_ENVIRONMENT, min_length=1, max_length=MAX_ENVIRONMENT_LENGTH
    )
    release: str | None = Field(default=None, max_length=MAX_RELEASE_LENGTH)
    service: str | None = Field(default=None, max_length=MAX_SERVICE_LENGTH)
    sdk_version: str | None = Field(default=None, max_length=MAX_SDK_VERSION_LENGTH)
    queue_depth: int = Field(default=0, ge=0)

    model_config = ConfigDict(extra="ignore")


class SdkHeartbeatResponse(BaseModel):
    status: Literal["accepted"] = "accepted"


class SdkInstanceInfo(BaseModel):
    instance_id: UUID
    environment: str
    release: str | None = None
    service: str | None = None
    sdk_version: str | None = None
    queue_depth: int = 0
    last_heartbeat_at: datetime

    @field_serializer("last_heartbeat_at")
    def serialize_dt(self, dt: datetime) -> str:
        return _serialize_utc(dt) or ""


class SdkHealthResponse(BaseModel):
    status: Literal["connected", "disconnected"]
    active_instances: int
    last_heartbeat_at: datetime | None = None
    instances: list[SdkInstanceInfo] = Field(default_factory=list)

    @field_serializer("last_heartbeat_at")
    def serialize_dt(self, dt: datetime | None) -> str | None:
        return _serialize_utc(dt)
