import re
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    AnyUrl,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    UrlConstraints,
    field_validator,
)

from app.core.constants import (
    MAX_CHANNEL_NAME_LENGTH,
    RESERVED_WEBHOOK_HEADER_PREFIX,
    RESERVED_WEBHOOK_HEADERS,
)

# Standard RFC 5322 simplified email validation pattern
EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


class ChannelCreateFields(BaseModel):
    name: str = Field(..., min_length=1, max_length=MAX_CHANNEL_NAME_LENGTH)
    enabled: bool = Field(default=True)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        trimmed = v.strip()
        if not trimmed:
            raise ValueError("Name cannot be empty or whitespace only")
        if len(trimmed) > MAX_CHANNEL_NAME_LENGTH:
            raise ValueError(f"Name must be at most {MAX_CHANNEL_NAME_LENGTH} characters")
        return trimmed


class NotificationChannelCreate(ChannelCreateFields):
    channel_type: Literal["email"]
    destination: str

    @field_validator("destination")
    @classmethod
    def validate_destination_email(cls, v: str) -> str:
        trimmed = v.strip()
        if not EMAIL_REGEX.match(trimmed):
            raise ValueError("Invalid email address format")
        return trimmed


class WebhookAuthValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: SecretStr

    @field_validator("value")
    @classmethod
    def validate_value(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not raw.strip() or not re.fullmatch(r"[ -~]+", raw):
            raise ValueError("Credential must contain printable ASCII characters")
        return value


class BearerWebhookAuth(WebhookAuthValue):
    type: Literal["bearer"]


class HeaderWebhookAuth(WebhookAuthValue):
    type: Literal["header"]
    name: str

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9-]+", value):
            raise ValueError("Invalid header name")
        if value.lower() in RESERVED_WEBHOOK_HEADERS or value.lower().startswith(
            RESERVED_WEBHOOK_HEADER_PREFIX
        ):
            raise ValueError("Reserved header name")
        return value


class WebhookChannelCreate(ChannelCreateFields):
    model_config = ConfigDict(extra="forbid")

    channel_type: Literal["webhook"]
    destination: Annotated[AnyUrl, UrlConstraints(allowed_schemes=["https"], host_required=True)]
    auth: Annotated[BearerWebhookAuth | HeaderWebhookAuth, Field(discriminator="type")] | None = (
        None
    )

    @field_validator("destination")
    @classmethod
    def validate_url(cls, value: AnyUrl) -> AnyUrl:
        if value.username is not None or value.password is not None or value.fragment is not None:
            raise ValueError("Webhook URL must not contain user credentials or a fragment")
        return value


class SlackChannelCreate(ChannelCreateFields):
    model_config = ConfigDict(extra="forbid")

    channel_type: Literal["slack"]
    destination: Annotated[AnyUrl, UrlConstraints(allowed_schemes=["https"], host_required=True)]

    @field_validator("destination")
    @classmethod
    def validate_slack_webhook_url(cls, value: AnyUrl) -> AnyUrl:
        if value.username is not None or value.password is not None or value.fragment is not None:
            raise ValueError("Slack webhook URL must not contain user credentials or a fragment")
        host = (value.host or "").lower()
        if host != "hooks.slack.com":
            raise ValueError("Slack webhook URL must use hooks.slack.com")
        if not (value.path or "").startswith("/services/"):
            raise ValueError("Slack webhook URL must point to a /services/ webhook path")
        return value


NotificationChannelInput = Annotated[
    NotificationChannelCreate | WebhookChannelCreate | SlackChannelCreate,
    Field(discriminator="channel_type"),
]


class NotificationChannelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    channel_type: str
    destination: str
    enabled: bool
    created_at: datetime


class WebhookChannelCreated(NotificationChannelResponse):
    channel_type: Literal["webhook"]
    signing_secret: str


class DeliveryAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    delivery_id: UUID
    attempt_number: int
    status: str
    http_status_code: int | None = None
    response_summary: str | None = None
    error_message: str | None = None
    started_at: datetime
    finished_at: datetime | None = None


class DeliveryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    alert_id: UUID
    channel_id: UUID
    idempotency_key: str
    status: str
    attempt_count: int
    next_attempt_at: datetime | None = None
    delivered_at: datetime | None = None
    last_error: str | None = None
    payload: dict[str, Any]
    created_at: datetime
    updated_at: datetime | None = None
    channel_name: str | None = None
    channel_type: str | None = None
    attempts: list[DeliveryAttemptResponse] = []
