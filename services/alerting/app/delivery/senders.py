import logging
from typing import Protocol

from app.core.config import settings
from app.core.constants import RETRYABLE_HTTP_STATUS_CODES
from app.delivery.email import EmailSender, mask_email
from app.delivery.email_templates import render_issue_alert_email
from app.delivery.models import Delivery, NotificationChannel

logger = logging.getLogger(__name__)


class DeliveryError(Exception):
    """Base delivery failure with retryability and optional HTTP status code."""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        http_status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.http_status_code = http_status_code


def is_retryable_http_status(status_code: int) -> bool:
    """Return True for transient HTTP status codes (408, 429, 5xx)."""
    return status_code in RETRYABLE_HTTP_STATUS_CODES or 500 <= status_code < 600


class ChannelSender(Protocol):
    """Protocol for channel-specific senders."""

    async def send(self, channel: NotificationChannel, delivery: Delivery) -> None:
        """Send notification to the target channel."""
        ...


class EmailChannelSender:
    """Sender for channel_type == 'email' using EmailSender."""

    def __init__(self, email_sender: EmailSender) -> None:
        self.email_sender = email_sender

    async def send(self, channel: NotificationChannel, delivery: Delivery) -> None:
        payload = delivery.payload
        to_email = channel.destination
        project_id = payload.get("project_id", str(delivery.project_id))
        title = payload.get("title", "Unknown error")
        level = payload.get("level", "error")
        environment = payload.get("environment") or "unknown"
        release = payload.get("release") or "none"
        first_seen = payload.get("first_seen") or "N/A"
        issue_id = payload.get("issue_id", "")

        # Issue link
        base_url = (settings.frontend_base_url or "").rstrip("/")
        issue_link = f"{base_url}/issues/{issue_id}" if base_url and issue_id else ""

        rendered = render_issue_alert_email(
            project_id=str(project_id),
            title=str(title),
            level=str(level),
            environment=str(environment),
            release=str(release),
            first_seen=str(first_seen),
            issue_link=issue_link,
        )

        logger.info(
            "Sending alert email to %s for delivery_id=%s",
            mask_email(to_email),
            delivery.id,
        )
        await self.email_sender.send(
            to_email=to_email,
            subject=rendered.subject,
            text_body=rendered.text_body,
            html_body=rendered.html_body,
        )
