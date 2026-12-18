import asyncio
import json
import logging
from typing import Any

import httpx
from pydantic import AnyUrl

from app.core.config import settings
from app.core.constants import DEFAULT_HTTPS_PORT
from app.delivery.models import Delivery, NotificationChannel
from app.delivery.schemas import SlackChannelCreate
from app.delivery.senders import DeliveryError, is_retryable_http_status
from app.delivery.webhook import _resolve_public_address

logger = logging.getLogger(__name__)


class SlackDeliveryError(DeliveryError):
    """A Slack delivery failure safe to record or return to the caller."""


def format_slack_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Format a Faultline alert or test payload into Slack Block Kit JSON."""
    if payload.get("event_type") == "notification.test":
        message = str(payload.get("message") or "This is a test notification from Faultline.")
        return {
            "text": f"[Faultline] {message}",
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*[Faultline] Test Notification*\n{message}",
                    },
                }
            ],
        }

    project_id = str(payload.get("project_id") or "unknown")
    title = str(payload.get("title") or "Unknown error")
    level = str(payload.get("level") or "error")
    environment = str(payload.get("environment") or "unknown")
    release = str(payload.get("release") or "none")
    first_seen = str(payload.get("first_seen") or "N/A")
    issue_id = str(payload.get("issue_id") or "")

    base_url = (settings.frontend_base_url or "").rstrip("/")
    issue_link = f"{base_url}/issues/{issue_id}" if base_url and issue_id else ""

    blocks: list[dict[str, Any]] = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": "Faultline Alert: New Issue Detected",
            },
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*{title}*",
            },
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Project:*\n{project_id}"},
                {"type": "mrkdwn", "text": f"*Level:*\n{level}"},
                {"type": "mrkdwn", "text": f"*Environment:*\n{environment}"},
                {"type": "mrkdwn", "text": f"*Release:*\n{release}"},
                {"type": "mrkdwn", "text": f"*First Seen (UTC):*\n{first_seen}"},
            ],
        },
    ]

    if issue_link:
        blocks.append(
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "View in Faultline"},
                        "url": issue_link,
                    }
                ],
            }
        )

    return {
        "text": f"[Faultline] [{level.upper()}] {title}",
        "blocks": blocks,
    }


class SlackChannelSender:
    """Sender for channel_type == 'slack' using Slack Incoming Webhooks."""

    async def send(self, channel: NotificationChannel, delivery: Delivery) -> None:
        await self.send_payload(channel, delivery.payload)

    async def send_payload(self, channel: NotificationChannel, payload: dict[str, Any]) -> None:
        try:
            validated = SlackChannelCreate(
                name=channel.name,
                channel_type="slack",
                destination=AnyUrl(channel.destination),
            )
        except (ValueError, TypeError):
            raise SlackDeliveryError(
                "Slack channel configuration is invalid", retryable=False
            ) from None

        slack_payload = format_slack_payload(payload)
        body = json.dumps(slack_payload, separators=(",", ":"), ensure_ascii=False).encode()
        url = httpx.URL(str(validated.destination))
        headers = {
            "Host": url.netloc.decode("ascii"),
            "Content-Type": "application/json",
        }

        try:
            async with asyncio.timeout(settings.webhook_timeout_seconds):
                address = await _resolve_public_address(
                    url.raw_host.decode("ascii"),
                    url.port or DEFAULT_HTTPS_PORT,
                    error_cls=SlackDeliveryError,
                )
                request = httpx.Request(
                    "POST",
                    url.copy_with(host=address),
                    content=body,
                    headers=headers,
                    extensions={"sni_hostname": url.raw_host.decode("ascii")},
                )
                async with httpx.AsyncHTTPTransport(trust_env=False) as transport:
                    response = await transport.handle_async_request(request)
                    try:
                        if not response.is_success:
                            raise SlackDeliveryError(
                                f"Slack webhook returned HTTP {response.status_code}",
                                retryable=is_retryable_http_status(response.status_code),
                                http_status_code=response.status_code,
                            )
                    finally:
                        await response.aclose()
        except SlackDeliveryError:
            raise
        except (TimeoutError, httpx.TimeoutException):
            raise SlackDeliveryError("Slack webhook request timed out") from None
        except (OSError, httpx.RequestError, ValueError):
            raise SlackDeliveryError("Could not connect to Slack webhook") from None
