import logging
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import httpx
import pytest

from app.clients.processing import (
    IssueFetchResult,
    IssueListResult,
    ProcessingClient,
    ProcessingIssueDetail,
    ProcessingIssueSummary,
)
from app.core.config import Settings
from app.mcp_server import server
from app.mcp_server.server import (
    create_mcp_server,
    fetch_issue_details,
    fetch_issues_list,
)


def _sample_issue_summary(
    issue_id: UUID,
    *,
    title: str = "TimeoutError: DB pool exhausted",
) -> ProcessingIssueSummary:
    return ProcessingIssueSummary(
        id=issue_id,
        title=title,
        exception_type="TimeoutError",
        occurrence_count=42,
        last_seen_at=datetime(2026, 12, 16, 9, 30, tzinfo=UTC),
    )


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


async def test_create_mcp_server_registers_issue_tools() -> None:
    pytest.importorskip("mcp")

    workspace_id = uuid4()
    project_id = uuid4()
    issue_id = uuid4()
    mock_client = AsyncMock()
    mock_client.get_issue.return_value = IssueFetchResult(
        status="success",
        issue=_sample_issue(issue_id),
    )
    mock_client.list_issues.return_value = IssueListResult(
        status="success",
        issues=[_sample_issue_summary(issue_id)],
    )
    cfg = Settings(
        _env_file=None,
        mcp_workspace_id=workspace_id,
        mcp_project_id=project_id,
    )

    mcp = create_mcp_server(config=cfg, processing_client=mock_client)
    tools = await mcp.list_tools()
    by_name = {tool.name: tool for tool in tools}

    assert set(by_name.keys()) == {"list_issues", "get_issue_details"}
    get_props = by_name["get_issue_details"].inputSchema.get("properties", {})
    assert list(get_props.keys()) == ["issue_id"]

    list_tool = by_name["list_issues"]
    list_props = list_tool.inputSchema.get("properties", {})
    assert set(list_props.keys()) == {"search", "limit"}
    assert "workspace_id" not in list_props
    assert "project_id" not in list_props
    assert "get_issue_details" in (list_tool.description or "")


# ---------------------------------------------------------------------------
# list_issues MCP tool & fetch_issues_list tests
# ---------------------------------------------------------------------------


async def test_fetch_issues_list_success_passes_configured_scope() -> None:
    workspace_id = uuid4()
    project_id = uuid4()
    issue_id = uuid4()
    mock_client = AsyncMock()
    mock_client.list_issues.return_value = IssueListResult(
        status="success",
        issues=[_sample_issue_summary(issue_id)],
    )

    result = await fetch_issues_list(
        client=mock_client,
        workspace_id=workspace_id,
        project_id=project_id,
        search="  timeout  ",
        limit=5,
    )

    mock_client.list_issues.assert_awaited_once_with(
        workspace_id=workspace_id,
        project_id=project_id,
        search="timeout",
        limit=5,
    )
    assert result["issues"] == [
        {
            "id": str(issue_id),
            "title": "TimeoutError: DB pool exhausted",
            "exception_type": "TimeoutError",
            "occurrence_count": 42,
            "last_seen_at": "2026-12-16T09:30:00Z",
        }
    ]


async def test_fetch_issues_list_whitespace_search_becomes_none() -> None:
    mock_client = AsyncMock()
    mock_client.list_issues.return_value = IssueListResult(status="success", issues=[])
    ws_id = uuid4()
    proj_id = uuid4()

    result = await fetch_issues_list(
        client=mock_client,
        workspace_id=ws_id,
        project_id=proj_id,
        search="   ",
    )

    mock_client.list_issues.assert_awaited_once_with(
        workspace_id=ws_id,
        project_id=proj_id,
        search=None,
        limit=10,
    )
    assert result == {"issues": []}


async def test_fetch_issues_list_requires_configured_scope() -> None:
    mock_client = AsyncMock()

    result = await fetch_issues_list(
        client=mock_client,
        workspace_id=None,
        project_id=uuid4(),
    )

    mock_client.list_issues.assert_not_awaited()
    assert result == {"error": "MCP_WORKSPACE_ID and MCP_PROJECT_ID must be configured"}


@pytest.mark.parametrize("bad_limit", [0, -1, 21, 100])
async def test_fetch_issues_list_rejects_out_of_range_limit(bad_limit: int) -> None:
    mock_client = AsyncMock()

    result = await fetch_issues_list(
        client=mock_client,
        workspace_id=uuid4(),
        project_id=uuid4(),
        limit=bad_limit,
    )

    mock_client.list_issues.assert_not_awaited()
    assert result == {"error": "limit must be between 1 and 20"}


async def test_fetch_issues_list_timeout() -> None:
    mock_client = AsyncMock()
    mock_client.list_issues.return_value = IssueListResult(
        status="unavailable",
        reason="Processing request timed out",
    )

    result = await fetch_issues_list(
        client=mock_client,
        workspace_id=uuid4(),
        project_id=uuid4(),
    )

    assert result == {"error": "Processing request timed out"}


async def test_fetch_issues_list_unavailable_hides_internal_details_and_token(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_token = "super-secret-service-token"
    mock_client = AsyncMock()
    mock_client.list_issues.return_value = IssueListResult(
        status="unavailable",
        reason="Processing authentication failed",
    )

    with caplog.at_level(logging.WARNING):
        result = await fetch_issues_list(
            client=mock_client,
            workspace_id=uuid4(),
            project_id=uuid4(),
        )

    assert result == {"error": "Processing service unavailable"}
    assert secret_token not in str(result)
    assert secret_token not in caplog.text


async def test_fetch_issues_list_unexpected_exception_returns_safe_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_token = "super-secret-service-token"
    mock_client = AsyncMock()
    mock_client.list_issues.side_effect = RuntimeError(f"boom {secret_token}")

    with caplog.at_level(logging.WARNING):
        result = await fetch_issues_list(
            client=mock_client,
            workspace_id=uuid4(),
            project_id=uuid4(),
        )

    assert result == {"error": "Processing service unavailable"}
    assert secret_token not in str(result)
    assert secret_token not in caplog.text


# ---------------------------------------------------------------------------
# ProcessingClient.list_issues tests
# ---------------------------------------------------------------------------


async def test_processing_client_list_issues_success_and_query_params() -> None:
    ws_id = uuid4()
    proj_id = uuid4()
    issue_id = uuid4()
    captured_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        return httpx.Response(
            200,
            json=[
                {
                    "id": str(issue_id),
                    "title": "100%_disk",
                    "exception_type": "OSError",
                    "occurrence_count": 7,
                    "last_seen_at": "2026-12-16T09:30:00Z",
                }
            ],
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = ProcessingClient(
            base_url="http://processing:8002",
            service_token="svc-secret",
            retries=1,
            client=http_client,
        )
        result = await client.list_issues(
            workspace_id=ws_id,
            project_id=proj_id,
            search="100%_disk",
            limit=15,
        )

    assert result.status == "success"
    assert result.issues is not None
    assert len(result.issues) == 1
    assert result.issues[0].id == issue_id
    req = captured_requests[0]
    assert req.url.path == "/api/v1/internal/issues"
    assert req.headers["X-Service-Token"] == "svc-secret"
    assert req.url.params["workspace_id"] == str(ws_id)
    assert req.url.params["project_id"] == str(proj_id)
    assert req.url.params["search"] == "100%_disk"
    assert req.url.params["limit"] == "15"


async def test_processing_client_list_issues_omits_blank_search() -> None:
    captured_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        return httpx.Response(200, json=[])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = ProcessingClient(
            base_url="http://processing:8002",
            service_token="svc-secret",
            client=http_client,
        )
        result = await client.list_issues(
            workspace_id=uuid4(),
            project_id=uuid4(),
            search="   ",
        )

    assert result.status == "success"
    assert result.issues == []
    assert "search" not in captured_requests[0].url.params


async def test_processing_client_list_issues_handles_401_and_retries_500() -> None:
    attempts = 0

    def handler_401(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"detail": "Missing or invalid service token"})

    def handler_500_then_ok(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(500)
        return httpx.Response(200, json=[])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_401)) as http_client:
        client = ProcessingClient(
            base_url="http://processing:8002",
            service_token="bad-secret",
            retries=1,
            client=http_client,
        )
        res_401 = await client.list_issues(workspace_id=uuid4(), project_id=uuid4())

    assert res_401.status == "unavailable"
    assert res_401.reason == "Processing authentication failed"

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_500_then_ok)) as http_client:
        client = ProcessingClient(
            base_url="http://processing:8002",
            service_token="svc-secret",
            retries=1,
            client=http_client,
        )
        res_retry = await client.list_issues(workspace_id=uuid4(), project_id=uuid4())

    assert res_retry.status == "success"
    assert res_retry.issues == []
    assert attempts == 2


async def test_processing_client_list_issues_timeout_and_invalid_payload() -> None:
    def handler_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    def handler_bad_payload(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"not": "a list"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_timeout)) as http_client:
        client = ProcessingClient(
            base_url="http://processing:8002",
            service_token="svc-secret",
            retries=1,
            client=http_client,
        )
        res_timeout = await client.list_issues(workspace_id=uuid4(), project_id=uuid4())

    assert res_timeout.status == "unavailable"
    assert res_timeout.reason == "Processing request timed out"

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_bad_payload)) as http_client:
        client = ProcessingClient(
            base_url="http://processing:8002",
            service_token="svc-secret",
            retries=0,
            client=http_client,
        )
        res_bad = await client.list_issues(workspace_id=uuid4(), project_id=uuid4())

    assert res_bad.status == "unavailable"
    assert res_bad.reason == "Invalid response payload from Processing"
