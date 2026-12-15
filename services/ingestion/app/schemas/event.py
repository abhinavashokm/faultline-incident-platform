import json
import re
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import settings
from app.core.constants import (
    MAX_ENVIRONMENT_LENGTH,
    MAX_ERROR_MESSAGE_LENGTH,
    MAX_EXCEPTION_TYPE_LENGTH,
    MAX_HTTP_METHOD_LENGTH,
    MAX_RELEASE_LENGTH,
    MAX_ROUTE_TEMPLATE_LENGTH,
    MAX_SERVICE_LENGTH,
    MAX_STACK_FRAME_FILE_LENGTH,
    MAX_STACK_FRAME_FUNCTION_LENGTH,
    MAX_STATUS_CODE_INT16,
    MAX_USER_HASH_LENGTH,
    MIN_STATUS_CODE_INT16,
)

# Sensitive keys pattern: case-insensitive check
SENSITIVE_KEY_PATTERN = re.compile(
    r"(auth|cookie|password|passwd|token|secret|api[_-]?key|card|cvv|ssn)",
    re.IGNORECASE,
)

# Credit card number pattern (13 to 19 digits with optional spaces or dashes)
CARD_NUMBER_PATTERN = re.compile(r"\b(?:\d[ -]*?){13,19}\b")

# Environment format: lowercase alphanumeric, hyphens, and underscores
ENV_PATTERN = re.compile(r"^[a-z0-9_-]+$")


def redact_sensitive_data(obj: Any, key_name: str | None = None) -> Any:
    """Recursively scrub sensitive keys and credit card numbers from a dictionary/list."""
    if key_name and SENSITIVE_KEY_PATTERN.search(key_name):
        return "[REDACTED]"

    if isinstance(obj, dict):
        return {k: redact_sensitive_data(v, key_name=str(k)) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [redact_sensitive_data(item, key_name=key_name) for item in obj]
    elif isinstance(obj, str):
        if CARD_NUMBER_PATTERN.search(obj):
            return CARD_NUMBER_PATTERN.sub("[REDACTED]", obj)
        return obj
    return obj


class StackFrame(BaseModel):
    file: str = Field(..., max_length=MAX_STACK_FRAME_FILE_LENGTH)
    function: str = Field(..., max_length=MAX_STACK_FRAME_FUNCTION_LENGTH)
    line: int | None = Field(default=None, ge=0)
    in_app: bool = Field(default=False)

    model_config = ConfigDict(extra="ignore")


class ErrorEventIngestRequest(BaseModel):
    """Client request schema for error event ingestion.
    Note: workspace_id and project_id are NOT part of this schema; they are server-derived.
    """

    event_id: UUID
    occurred_at: datetime
    exception_type: str = Field(..., max_length=MAX_EXCEPTION_TYPE_LENGTH)
    message: str = Field(default="")
    stack_frames: list[StackFrame] = Field(default_factory=list)
    event_type: Literal["error", "message"] = "error"
    level: Literal["error", "warning", "fatal"] = "error"
    service: str | None = Field(default=None, max_length=MAX_SERVICE_LENGTH)
    route_template: str | None = Field(default=None, max_length=MAX_ROUTE_TEMPLATE_LENGTH)
    http_method: str | None = Field(default=None)
    status_code: int | None = Field(
        default=None, ge=MIN_STATUS_CODE_INT16, le=MAX_STATUS_CODE_INT16
    )
    environment: str | None = Field(default=None, max_length=MAX_ENVIRONMENT_LENGTH)
    release: str | None = Field(default=None, max_length=MAX_RELEASE_LENGTH)
    user_hash: str | None = Field(default=None, max_length=MAX_USER_HASH_LENGTH)
    context: dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(extra="ignore")

    @field_validator("occurred_at")
    @classmethod
    def require_timezone_and_normalize_utc(cls, v: datetime) -> datetime:
        """Require a timezone-aware timestamp and normalize it to UTC."""
        if v.tzinfo is None or v.utcoffset() is None:
            raise ValueError("occurred_at must be timezone-aware (e.g. Z or +05:30)")
        return v.astimezone(UTC)

    @field_validator("message")
    @classmethod
    def truncate_message(cls, v: str) -> str:
        """Truncate message to 2000 characters."""
        if len(v) > MAX_ERROR_MESSAGE_LENGTH:
            return v[:MAX_ERROR_MESSAGE_LENGTH]
        return v

    @field_validator("http_method")
    @classmethod
    def normalize_http_method(cls, v: str | None) -> str | None:
        """Uppercase and validate http_method length <= MAX_HTTP_METHOD_LENGTH."""
        if v is None:
            return None
        v = v.strip().upper()
        if len(v) > MAX_HTTP_METHOD_LENGTH:
            raise ValueError(f"http_method must be at most {MAX_HTTP_METHOD_LENGTH} characters")
        return v

    @field_validator("environment")
    @classmethod
    def normalize_environment(cls, v: str | None) -> str | None:
        """Lowercase and validate environment pattern ^[a-z0-9_-]+$."""
        if v is None:
            return None
        v = v.strip().lower()
        if len(v) > MAX_ENVIRONMENT_LENGTH:
            raise ValueError(f"environment must be at most {MAX_ENVIRONMENT_LENGTH} characters")
        if not ENV_PATTERN.match(v):
            raise ValueError("environment must match ^[a-z0-9_-]+$")
        return v

    @field_validator("user_hash")
    @classmethod
    def validate_user_hash(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if len(v) > MAX_USER_HASH_LENGTH:
            raise ValueError(f"user_hash must be at most {MAX_USER_HASH_LENGTH} characters")
        return v

    @field_validator("stack_frames")
    @classmethod
    def cap_stack_frames(cls, v: list[StackFrame]) -> list[StackFrame]:
        """Cap stack_frames count to max_stack_frames."""
        if len(v) > settings.max_stack_frames:
            # Preserve the most recent frames (innermost call site)
            return v[-settings.max_stack_frames :]
        return v

    @field_validator("context")
    @classmethod
    def validate_and_redact_context(cls, v: dict[str, Any]) -> dict[str, Any]:
        """Scrub sensitive keys and verify serialized size is within bounds."""
        redacted = redact_sensitive_data(v)
        try:
            serialized = json.dumps(redacted)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"context is not JSON serializable: {exc}") from exc

        if len(serialized.encode("utf-8")) > settings.max_context_bytes:
            raise ValueError(
                f"context exceeds maximum allowed size of {settings.max_context_bytes} bytes"
            )
        return redacted


class NormalizedErrorEvent(BaseModel):
    """Normalized payload that is packaged inside EventEnvelope for Kafka."""

    event_id: UUID
    occurred_at: datetime
    exception_type: str
    message: str
    stack_frames: list[StackFrame] = Field(default_factory=list)
    event_type: Literal["error", "message"]
    level: Literal["error", "warning", "fatal"]
    service: str | None = None
    route_template: str | None = None
    http_method: str | None = None
    status_code: int | None = None
    environment: str | None = None
    release: str | None = None
    user_hash: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(extra="ignore")


class IngestResponse(BaseModel):
    event_id: UUID
    status: Literal["accepted"] = "accepted"
