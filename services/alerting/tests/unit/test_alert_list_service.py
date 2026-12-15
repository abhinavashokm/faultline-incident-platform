from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.alerts.models import Alert
from app.alerts.repository import AlertRepository
from app.alerts.service import AlertService


@pytest.mark.asyncio
async def test_alert_service_list_alerts_maps_models() -> None:
    workspace_id = uuid4()
    project_id = uuid4()
    rule_id = uuid4()
    state_id = uuid4()
    alert_id = uuid4()
    now = datetime.now(UTC).replace(tzinfo=None)

    alert = Alert(
        id=alert_id,
        workspace_id=workspace_id,
        project_id=project_id,
        rule_id=rule_id,
        state_id=state_id,
        title="New issue: ZeroDivisionError",
        severity="critical",
        status="firing",
        occurrence_count=1,
        first_triggered_at=now,
        last_triggered_at=now,
        details={"issue_id": str(uuid4()), "environment": "production"},
        created_at=now,
    )

    session = AsyncMock()
    service = AlertService(session)
    service.repository.list_by_project = AsyncMock(return_value=[alert])  # type: ignore[method-assign]

    result = await service.list_alerts(workspace_id, project_id, limit=25)

    service.repository.list_by_project.assert_awaited_once_with(workspace_id, project_id, 25)
    assert len(result) == 1
    assert result[0].id == alert_id
    assert result[0].project_id == project_id
    assert result[0].title == "New issue: ZeroDivisionError"
    assert result[0].severity == "critical"
    assert result[0].status == "firing"


@pytest.mark.asyncio
async def test_alert_repository_list_by_project_queries_workspace_and_project() -> None:
    workspace_id = uuid4()
    project_id = uuid4()
    scalars_mock = SimpleNamespace(all=lambda: [])
    execute_result = SimpleNamespace(scalars=lambda: scalars_mock)
    session = AsyncMock()
    session.execute = AsyncMock(return_value=execute_result)

    repo = AlertRepository(session)
    alerts = await repo.list_by_project(workspace_id, project_id, limit=10)

    assert alerts == []
    session.execute.assert_awaited_once()
    query = session.execute.await_args.args[0]
    compiled = str(query)
    assert "alerts.workspace_id" in compiled
    assert "alerts.project_id" in compiled
    assert "ORDER BY" in compiled
