import uuid
from datetime import UTC, datetime

import pytest
from faultline_auth import Principal
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.models import Alert, AlertRule, AlertState
from app.delivery.models import Delivery, DeliveryAttempt, NotificationChannel


async def _seed_delivery(
    db_session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    status: str = "failed",
    attempt_count: int = 3,
    last_error: str | None = "HTTP 503",
) -> tuple[Alert, NotificationChannel, Delivery]:
    rule = AlertRule(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        project_id=project_id,
        name=f"Rule {uuid.uuid4().hex[:6]}",
        rule_type="new_issue",
        severity="critical",
        enabled=True,
        conditions={},
        created_by=uuid.uuid4(),
    )
    state = AlertState(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        project_id=project_id,
        rule_id=rule.id,
        deduplication_key=f"issue-{uuid.uuid4().hex[:6]}",
        status="firing",
    )
    now = datetime.now(UTC).replace(tzinfo=None)
    alert = Alert(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        project_id=project_id,
        rule_id=rule.id,
        state_id=state.id,
        title="Unhandled RuntimeError",
        severity="critical",
        status="firing",
        occurrence_count=1,
        first_triggered_at=now,
        last_triggered_at=now,
    )
    channel = NotificationChannel(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        project_id=project_id,
        name="Ops Slack",
        channel_type="slack",
        destination="https://hooks.slack.com/services/T000/B000/XXXX",
        enabled=True,
    )
    delivery = Delivery(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        project_id=project_id,
        alert_id=alert.id,
        channel_id=channel.id,
        idempotency_key=f"alert:{alert.id}:{channel.id}",
        status=status,
        attempt_count=attempt_count,
        last_error=last_error,
        delivered_at=datetime.now(UTC).replace(tzinfo=None) if status == "delivered" else None,
        payload={"title": alert.title, "project_id": str(project_id)},
    )
    attempt = DeliveryAttempt(
        id=uuid.uuid4(),
        delivery_id=delivery.id,
        attempt_number=1,
        status="failure" if status != "delivered" else "success",
        http_status_code=503 if status != "delivered" else 200,
        error_message=last_error,
    )
    db_session.add_all([rule, state, alert, channel, delivery, attempt])
    await db_session.commit()
    return alert, channel, delivery


@pytest.mark.asyncio
async def test_list_and_retry_delivery_happy_path(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project_id: uuid.UUID,
    auth_principal: Principal,
) -> None:
    alert, channel, delivery = await _seed_delivery(
        db_session,
        workspace_id=auth_principal.workspace_id,
        project_id=test_project_id,
        status="failed",
        attempt_count=5,
        last_error="Slack webhook returned HTTP 503",
    )

    list_resp = await client.get(
        f"/api/v1/projects/{test_project_id}/notification-deliveries",
        params={"alert_id": str(alert.id)},
    )
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 1
    assert items[0]["id"] == str(delivery.id)
    assert items[0]["status"] == "failed"
    assert items[0]["channel_name"] == channel.name
    assert items[0]["channel_type"] == "slack"
    assert len(items[0]["attempts"]) == 1

    retry_resp = await client.post(
        f"/api/v1/projects/{test_project_id}/notification-deliveries/{delivery.id}/retry"
    )
    assert retry_resp.status_code == 200
    retried = retry_resp.json()
    assert retried["id"] == str(delivery.id)
    assert retried["status"] == "pending"
    assert retried["next_attempt_at"] is not None


@pytest.mark.asyncio
async def test_retry_delivered_notification_returns_409(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project_id: uuid.UUID,
    auth_principal: Principal,
) -> None:
    _alert, _channel, delivery = await _seed_delivery(
        db_session,
        workspace_id=auth_principal.workspace_id,
        project_id=test_project_id,
        status="delivered",
        attempt_count=1,
        last_error=None,
    )

    resp = await client.post(
        f"/api/v1/projects/{test_project_id}/notification-deliveries/{delivery.id}/retry"
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_retry_delivery_enforces_workspace_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project_id: uuid.UUID,
) -> None:
    other_workspace_id = uuid.uuid4()
    _alert, _channel, delivery = await _seed_delivery(
        db_session,
        workspace_id=other_workspace_id,
        project_id=test_project_id,
        status="failed",
    )

    resp = await client.post(
        f"/api/v1/projects/{test_project_id}/notification-deliveries/{delivery.id}/retry"
    )
    assert resp.status_code == 404
