import json
import uuid
from unittest.mock import AsyncMock

import httpx
import pytest

from app.delivery.models import NotificationChannel
from app.delivery.slack import SlackChannelSender, SlackDeliveryError, format_slack_payload


def _make_slack_channel(
    destination: str = "https://hooks.slack.com/services/T1/B1/S1",
) -> NotificationChannel:
    return NotificationChannel(
        id=uuid.uuid4(),
        workspace_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        name="Slack Alerts",
        channel_type="slack",
        destination=destination,
        enabled=True,
    )


def test_format_slack_payload_alert():
    payload = format_slack_payload(
        {
            "project_id": "proj-1",
            "title": "ZeroDivisionError: division by zero",
            "level": "error",
            "environment": "production",
            "release": "v1.2.3",
            "first_seen": "2026-12-13T10:00:00Z",
            "issue_id": "issue-123",
        }
    )
    assert payload["text"] == "[Faultline] [ERROR] ZeroDivisionError: division by zero"
    assert any(b["type"] == "header" for b in payload["blocks"])
    assert any(
        b["type"] == "section" and "ZeroDivisionError" in b.get("text", {}).get("text", "")
        for b in payload["blocks"]
    )


def test_format_slack_payload_test_event():
    payload = format_slack_payload(
        {
            "event_type": "notification.test",
            "message": "This is a test notification from Faultline.",
        }
    )
    assert "Test Notification" in payload["blocks"][0]["text"]["text"]
    assert "This is a test notification from Faultline." in payload["text"]


@pytest.mark.asyncio
async def test_slack_sender_posts_json_and_handles_errors(monkeypatch: pytest.MonkeyPatch):
    captured: list[httpx.Request] = []

    async def fake_resolve(host: str, port: int, error_cls=Exception) -> str:
        return "34.120.0.1"

    class FakeTransport:
        def __init__(self, status_code: int = 200) -> None:
            self.status_code = status_code

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            captured.append(request)
            return httpx.Response(self.status_code, text="ok" if self.status_code == 200 else "err")

    monkeypatch.setattr("app.delivery.slack._resolve_public_address", fake_resolve)
    monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **kwargs: FakeTransport(200))

    sender = SlackChannelSender()
    await sender.send_payload(
        _make_slack_channel(),
        {"title": "DB timeout", "level": "error", "project_id": "p1"},
    )
    assert len(captured) == 1
    assert captured[0].method == "POST"
    assert captured[0].headers["Host"] == "hooks.slack.com"
    body = json.loads(captured[0].content.decode())
    assert "DB timeout" in body["text"]

    monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **kwargs: FakeTransport(500))
    with pytest.raises(SlackDeliveryError, match="HTTP 500"):
        await sender.send_payload(_make_slack_channel(), {"title": "DB timeout"})


@pytest.mark.asyncio
async def test_slack_sender_rejects_private_ip(monkeypatch: pytest.MonkeyPatch):
    async def fake_getaddrinfo(host, port, type=None):
        return [(None, None, None, None, ("127.0.0.1", port))]

    loop = AsyncMock()
    loop.getaddrinfo = fake_getaddrinfo
    monkeypatch.setattr("asyncio.get_running_loop", lambda: loop)

    sender = SlackChannelSender()
    with pytest.raises(SlackDeliveryError, match="public addresses"):
        await sender.send_payload(_make_slack_channel(), {"title": "SSRF test"})


@pytest.mark.asyncio
async def test_resolve_public_address_handles_nat64(monkeypatch: pytest.MonkeyPatch):
    from app.delivery.webhook import _resolve_public_address

    async def fake_getaddrinfo(host, port, type=None):
        return [
            (None, None, None, None, ("64:ff9b::d7f:6344", port)),
            (None, None, None, None, ("13.126.138.201", port)),
        ]

    loop = AsyncMock()
    loop.getaddrinfo = fake_getaddrinfo
    monkeypatch.setattr("asyncio.get_running_loop", lambda: loop)

    resolved = await _resolve_public_address("hooks.slack.com", 443, error_cls=SlackDeliveryError)
    assert resolved == "13.126.138.201"

    async def fake_nat64_loopback(host, port, type=None):
        return [(None, None, None, None, ("64:ff9b::7f00:1", port))]

    loop.getaddrinfo = fake_nat64_loopback
    with pytest.raises(SlackDeliveryError, match="public addresses"):
        await _resolve_public_address("hooks.slack.com", 443, error_cls=SlackDeliveryError)
