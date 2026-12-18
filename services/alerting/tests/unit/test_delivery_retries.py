from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet

from app.delivery.delivery_repository import DeliveryRepository
from app.delivery.models import Delivery, DeliveryAttempt, NotificationChannel
from app.delivery.outbox_processor import OutboxDeliveryService
from app.delivery.senders import is_retryable_http_status
from app.delivery.slack import SlackChannelSender, SlackDeliveryError
from app.delivery.webhook import WebhookChannelSender, WebhookDeliveryError


def _make_delivery(
    *,
    channel: NotificationChannel | None = None,
    attempt_count: int = 0,
    status: str = "pending",
) -> Delivery:
    return Delivery(
        id=uuid4(),
        workspace_id=uuid4(),
        project_id=uuid4(),
        alert_id=uuid4(),
        channel_id=channel.id if channel else uuid4(),
        idempotency_key=f"alert:{uuid4()}",
        status=status,
        attempt_count=attempt_count,
        payload={"title": "Test Alert"},
        channel=channel,
    )


def _make_channel(channel_type: str = "webhook") -> NotificationChannel:
    return NotificationChannel(
        id=uuid4(),
        workspace_id=uuid4(),
        project_id=uuid4(),
        name="Ops Channel",
        channel_type=channel_type,
        destination="https://example.com/hook",
        enabled=True,
    )


class _StubSender:
    def __init__(self, exc: Exception | None = None) -> None:
        self.exc = exc

    async def send(self, channel: NotificationChannel, delivery: Delivery) -> None:
        if self.exc is not None:
            raise self.exc


def _make_session_factory() -> tuple[MagicMock, AsyncMock]:
    session = AsyncMock()
    session.add = MagicMock()
    factory = MagicMock()
    factory.return_value.__aenter__.return_value = session
    return factory, session


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (400, False),
        (401, False),
        (403, False),
        (404, False),
        (422, False),
        (408, True),
        (429, True),
        (500, True),
        (502, True),
        (503, True),
    ],
)
def test_is_retryable_http_status(status_code: int, expected: bool) -> None:
    assert is_retryable_http_status(status_code) is expected


@pytest.mark.asyncio
async def test_transient_failure_schedules_retry_with_backoff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel = _make_channel("webhook")
    delivery = _make_delivery(channel=channel, attempt_count=1)
    session_factory, session = _make_session_factory()
    monkeypatch.setattr("app.delivery.outbox_processor.random.uniform", lambda _a, _b: 0.0)

    repo = DeliveryRepository(session)
    repo.get_pending_deliveries = AsyncMock(return_value=[delivery])
    monkeypatch.setattr("app.delivery.outbox_processor.DeliveryRepository", lambda _s: repo)

    service = OutboxDeliveryService(
        session_factory=session_factory,
        senders={
            "webhook": _StubSender(
                WebhookDeliveryError("HTTP 503", retryable=True, http_status_code=503)
            )
        },
        max_attempts=5,
        backoff_base_seconds=30.0,
        backoff_cap_seconds=900.0,
    )

    before = datetime.now(UTC).replace(tzinfo=None)
    count = await service.process_batch()
    assert count == 1
    assert delivery.status == "pending"
    assert delivery.attempt_count == 2
    assert delivery.last_error == "HTTP 503"
    assert delivery.next_attempt_at is not None
    # attempt_count was 1 -> next_attempt_number = 2 -> 30 * 2^(2-1) = 60s
    delta = (delivery.next_attempt_at - before).total_seconds()
    assert 59.0 <= delta <= 62.0

    added_attempt = session.add.call_args.args[0]
    assert isinstance(added_attempt, DeliveryAttempt)
    assert added_attempt.http_status_code == 503
    assert added_attempt.attempt_number == 2
    assert added_attempt.status == "failure"
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_retry_exhaustion_marks_delivery_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    channel = _make_channel("slack")
    delivery = _make_delivery(channel=channel, attempt_count=2)
    delivery.next_attempt_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=5)
    session_factory, session = _make_session_factory()

    repo = DeliveryRepository(session)
    repo.get_pending_deliveries = AsyncMock(return_value=[delivery])
    monkeypatch.setattr("app.delivery.outbox_processor.DeliveryRepository", lambda _s: repo)

    service = OutboxDeliveryService(
        session_factory=session_factory,
        senders={
            "slack": _StubSender(
                SlackDeliveryError("HTTP 500", retryable=True, http_status_code=500)
            )
        },
        max_attempts=3,
        backoff_base_seconds=10.0,
        backoff_cap_seconds=60.0,
    )

    await service.process_batch()
    assert delivery.attempt_count == 3
    assert delivery.status == "failed"
    assert delivery.next_attempt_at is None
    assert delivery.last_error == "HTTP 500"


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["permanent_http_400", "missing_channel", "unsupported_channel"])
async def test_permanent_failures_do_not_retry(case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    if case == "missing_channel":
        delivery = _make_delivery(channel=None, attempt_count=0)
        senders = {}
    elif case == "unsupported_channel":
        channel = _make_channel("pagerduty")
        delivery = _make_delivery(channel=channel, attempt_count=0)
        senders = {}
    else:
        channel = _make_channel("webhook")
        delivery = _make_delivery(channel=channel, attempt_count=0)
        senders = {
            "webhook": _StubSender(
                WebhookDeliveryError("HTTP 400", retryable=False, http_status_code=400)
            )
        }

    session_factory, session = _make_session_factory()
    repo = DeliveryRepository(session)
    repo.get_pending_deliveries = AsyncMock(return_value=[delivery])
    monkeypatch.setattr("app.delivery.outbox_processor.DeliveryRepository", lambda _s: repo)

    service = OutboxDeliveryService(
        session_factory=session_factory,
        senders=senders,
        max_attempts=5,
    )

    await service.process_batch()
    assert delivery.attempt_count == 1
    assert delivery.status == "failed"
    assert delivery.next_attempt_at is None


@pytest.mark.asyncio
async def test_retry_succeeding_clears_error_and_schedule(monkeypatch: pytest.MonkeyPatch) -> None:
    channel = _make_channel("webhook")
    delivery = _make_delivery(channel=channel, attempt_count=2)
    delivery.last_error = "HTTP 503"
    delivery.next_attempt_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=1)
    session_factory, session = _make_session_factory()

    repo = DeliveryRepository(session)
    repo.get_pending_deliveries = AsyncMock(return_value=[delivery])
    monkeypatch.setattr("app.delivery.outbox_processor.DeliveryRepository", lambda _s: repo)

    service = OutboxDeliveryService(
        session_factory=session_factory,
        senders={"webhook": _StubSender(exc=None)},
        max_attempts=5,
    )

    await service.process_batch()
    assert delivery.attempt_count == 3
    assert delivery.status == "delivered"
    assert delivery.delivered_at is not None
    assert delivery.next_attempt_at is None
    assert delivery.last_error is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "expected_retryable"),
    [(400, False), (404, False), (429, True), (502, True)],
)
async def test_webhook_sender_sets_retryable_from_http_status(
    status_code: int, expected_retryable: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = Fernet.generate_key()
    monkeypatch.setattr(
        "app.delivery.webhook.settings.webhook_encryption_key",
        MagicMock(get_secret_value=lambda: key.decode()),
    )
    encrypted = Fernet(key).encrypt(b'{"signing_secret":"whsec_test","auth":null}').decode()
    channel = NotificationChannel(
        id=uuid4(),
        workspace_id=uuid4(),
        project_id=uuid4(),
        name="Hook",
        channel_type="webhook",
        destination="https://hooks.example.com/alert",
        credentials_encrypted=encrypted,
        enabled=True,
    )
    delivery = _make_delivery(channel=channel)

    async def fake_resolve(_host: str, _port: int) -> str:
        return "93.184.216.34"

    class FakeTransport:
        def __init__(self, **_kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args) -> None:
            pass

        async def handle_async_request(self, _request: httpx.Request) -> httpx.Response:
            return httpx.Response(status_code=status_code)

    monkeypatch.setattr("app.delivery.webhook._resolve_public_address", fake_resolve)
    monkeypatch.setattr("app.delivery.webhook.httpx.AsyncHTTPTransport", FakeTransport)

    sender = WebhookChannelSender()
    with pytest.raises(WebhookDeliveryError) as exc_info:
        await sender.send(channel, delivery)

    assert exc_info.value.retryable is expected_retryable
    assert exc_info.value.http_status_code == status_code


@pytest.mark.asyncio
async def test_slack_sender_sets_retryable_from_http_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel = NotificationChannel(
        id=uuid4(),
        workspace_id=uuid4(),
        project_id=uuid4(),
        name="Slack",
        channel_type="slack",
        destination="https://hooks.slack.com/services/T000/B000/XXXX",
        enabled=True,
    )
    delivery = _make_delivery(channel=channel)

    async def fake_resolve(_host: str, _port: int, **_kwargs) -> str:
        return "93.184.216.34"

    class FakeTransport:
        def __init__(self, **_kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args) -> None:
            pass

        async def handle_async_request(self, _request: httpx.Request) -> httpx.Response:
            return httpx.Response(status_code=400)

    monkeypatch.setattr("app.delivery.slack._resolve_public_address", fake_resolve)
    monkeypatch.setattr("app.delivery.slack.httpx.AsyncHTTPTransport", FakeTransport)

    sender = SlackChannelSender()
    with pytest.raises(SlackDeliveryError) as exc_info:
        await sender.send(channel, delivery)

    assert exc_info.value.retryable is False
    assert exc_info.value.http_status_code == 400
