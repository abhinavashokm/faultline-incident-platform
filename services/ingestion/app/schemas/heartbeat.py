from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer


def _serialize_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class SdkHeartbeatRequest(BaseModel):
    """Lightweight SDK liveness heartbeat payload."""

    instance_id: UUID
    environment: str = Field(default="production", min_length=1, max_length=100)
    release: str | None = Field(default=None, max_length=150)
    service: str | None = Field(default=None, max_length=100)
    sdk_version: str | None = Field(default=None, max_length=50)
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
