import logging
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest

from app.clients.processing import IssueFetchResult, ProcessingIssueDetail
from app.core.config import Settings
from app.mcp_server import server
from app.mcp_server.server import create_mcp_server, fetch_issue_details


def _sample_issue(issue_id: UUID) -> ProcessingIssueDetail:
    return ProcessingIssueDetail(
        id=issue_id,
        title="TimeoutError: DB pool exhausted",
        status="unresolved",
        level="error",
        exception_type="TimeoutError",
        culprit="app/db.py:acquire",
        occurrence_count=42,
        first_seen=datetime(2026, 12, 16, 8, 0, tzinfo=UTC),
        last_seen=datetime(2026, 12, 16, 9, 30, tzinfo=UTC),
        first_release="v1.0.0",
        last_release="v1.0.2",
        affected_users_count=15,
    )


async def test_fetch_issue_details_success_passes_configured_scope() -> None:
    workspace_id = uuid4()
    project_id = uuid4()
    issue_id = uuid4()
    mock_client = AsyncMock()
    mock_client.get_issue.return_value = IssueFetchResult(
        status="success",
        issue=_sample_issue(issue_id),
    )

    result = await fetch_issue_details(
        client=mock_client,
        workspace_id=workspace_id,
        project_id=project_id,
        issue_id=issue_id,
    )

    mock_client.get_issue.assert_awaited_once_with(
        workspace_id=workspace_id,
        project_id=project_id,
        issue_id=issue_id,
    )
    assert result["id"] == str(issue_id)
    assert result["title"] == "TimeoutError: DB pool exhausted"
    assert result["status"] == "unresolved"
    assert result["occurrence_count"] == 42


async def test_fetch_issue_details_not_found() -> None:
    mock_client = AsyncMock()
    mock_client.get_issue.return_value = IssueFetchResult(
        status="not_found",
        reason="Issue not found",
    )

    result = await fetch_issue_details(
        client=mock_client,
        workspace_id=uuid4(),
        project_id=uuid4(),
        issue_id=uuid4(),
    )

    assert result == {"error": "Issue not found"}


async def test_fetch_issue_details_timeout() -> None:
    mock_client = AsyncMock()
    mock_client.get_issue.return_value = IssueFetchResult(
        status="unavailable",
        reason="Processing request timed out",
    )

    result = await fetch_issue_details(
        client=mock_client,
        workspace_id=uuid4(),
        project_id=uuid4(),
        issue_id=uuid4(),
    )

    assert result == {"error": "Processing request timed out"}


async def test_fetch_issue_details_unavailable_hides_internal_details_and_token(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_token = "super-secret-service-token"
    mock_client = AsyncMock()
    mock_client.get_issue.return_value = IssueFetchResult(
        status="unavailable",
        reason="Processing authentication failed",
    )

    with caplog.at_level(logging.WARNING):
        result = await fetch_issue_details(
            client=mock_client,
            workspace_id=uuid4(),
            project_id=uuid4(),
            issue_id=uuid4(),
        )

    assert result == {"error": "Processing service unavailable"}
    assert secret_token not in str(result)
    assert secret_token not in caplog.text


async def test_fetch_issue_details_unexpected_exception_returns_safe_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_token = "super-secret-service-token"
    mock_client = AsyncMock()
    mock_client.get_issue.side_effect = RuntimeError(f"boom {secret_token}")

    with caplog.at_level(logging.WARNING):
        result = await fetch_issue_details(
            client=mock_client,
            workspace_id=uuid4(),
            project_id=uuid4(),
            issue_id=uuid4(),
        )

    assert result == {"error": "Processing service unavailable"}
    assert secret_token not in str(result)
    assert secret_token not in caplog.text


async def test_fetch_issue_details_requires_configured_scope() -> None:
    mock_client = AsyncMock()

    result = await fetch_issue_details(
        client=mock_client,
        workspace_id=None,
        project_id=uuid4(),
        issue_id=uuid4(),
    )

    mock_client.get_issue.assert_not_awaited()
    assert result == {"error": "MCP_WORKSPACE_ID and MCP_PROJECT_ID must be configured"}


def test_main_exits_when_mcp_scope_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server.settings, "mcp_workspace_id", None)
    monkeypatch.setattr(server.settings, "mcp_project_id", None)

    with pytest.raises(SystemExit) as exc_info:
        server.main()

    assert exc_info.value.code == 1


async def test_create_mcp_server_registers_single_issue_tool() -> None:
    pytest.importorskip("mcp")

    workspace_id = uuid4()
    project_id = uuid4()
    issue_id = uuid4()
    mock_client = AsyncMock()
    mock_client.get_issue.return_value = IssueFetchResult(
        status="success",
        issue=_sample_issue(issue_id),
    )
    cfg = Settings(
        _env_file=None,
        mcp_workspace_id=workspace_id,
        mcp_project_id=project_id,
    )

    mcp = create_mcp_server(config=cfg, processing_client=mock_client)
    tools = await mcp.list_tools()

    assert [tool.name for tool in tools] == ["get_issue_details"]
    properties = tools[0].inputSchema.get("properties", {})
    assert list(properties.keys()) == ["issue_id"]
