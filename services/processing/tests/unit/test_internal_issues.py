from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.dialects import postgresql

from app.core.config import Settings, settings
from app.core.db import get_session
from app.errors.repository import ErrorsRepository
from app.main import create_app, lifespan


class _DummySession:
    pass


class _FakeIssuesStore:
    def __init__(self, issues: list[SimpleNamespace]) -> None:
        self._issues = issues

    def find(self, workspace_id: UUID, project_id: UUID, issue_id: UUID) -> SimpleNamespace | None:
        for issue in self._issues:
            if (
                issue.workspace_id == workspace_id
                and issue.project_id == project_id
                and issue.id == issue_id
            ):
                return issue
        return None

    def list_unresolved_summary(
        self,
        workspace_id: UUID,
        project_id: UUID,
        limit: int,
        search: str | None = None,
    ) -> list[dict]:
        matches = [
            issue
            for issue in self._issues
            if issue.workspace_id == workspace_id
            and issue.project_id == project_id
            and issue.status == "unresolved"
            and (search is None or search.lower() in issue.title.lower())
        ]
        matches.sort(key=lambda i: (i.last_seen_at, i.id), reverse=True)
        return [
            {
                "id": issue.id,
                "title": issue.title,
                "exception_type": issue.exception_type,
                "occurrence_count": issue.occurrence_count,
                "last_seen_at": issue.last_seen_at,
            }
            for issue in matches[:limit]
        ]


def _make_issue(
    workspace_id: UUID,
    project_id: UUID,
    issue_id: UUID | None = None,
    *,
    title: str = "TimeoutError: DB pool exhausted",
    status: str = "unresolved",
    exception_type: str | None = "TimeoutError",
    occurrence_count: int = 12,
    last_seen_at: datetime | None = None,
) -> SimpleNamespace:
    now = datetime(2026, 12, 16, 10, 0, 0, tzinfo=UTC)
    seen_at = last_seen_at or now
    return SimpleNamespace(
        id=issue_id or uuid4(),
        workspace_id=workspace_id,
        project_id=project_id,
        title=title,
        status=status,
        level="error",
        exception_type=exception_type,
        culprit="app/db.py:acquire",
        occurrence_count=occurrence_count,
        first_seen_at=now,
        last_seen_at=seen_at,
        first_release="v1.0.0",
        last_release="v1.0.1",
        affected_users_count=4,
        fingerprint="a" * 64,
        fingerprint_version=1,
        resolved_at=None,
        resolved_in_release=None,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def internal_client(monkeypatch: pytest.MonkeyPatch):
    workspace_id = uuid4()
    project_id = uuid4()
    issue = _make_issue(workspace_id, project_id)
    store = _FakeIssuesStore([issue])

    async def _fake_get_issue_detail(
        self: ErrorsRepository,
        workspace_id: UUID,
        project_id: UUID,
        issue_id: UUID,
    ) -> SimpleNamespace | None:
        return store.find(workspace_id, project_id, issue_id)

    monkeypatch.setattr(ErrorsRepository, "get_issue_detail", _fake_get_issue_detail)

    async def _fake_list_unresolved_issues_summary(
        self: ErrorsRepository,
        workspace_id: UUID,
        project_id: UUID,
        limit: int,
        search: str | None = None,
    ) -> list[dict]:
        return store.list_unresolved_summary(workspace_id, project_id, limit, search)

    monkeypatch.setattr(
        ErrorsRepository,
        "list_unresolved_issues_summary",
        _fake_list_unresolved_issues_summary,
    )
    monkeypatch.setattr(settings, "internal_service_secret", "test-internal-secret")

    app = create_app()

    async def _override_session():
        yield _DummySession()

    app.dependency_overrides[get_session] = _override_session
    return app, workspace_id, project_id, issue


def _make_list_app(
    monkeypatch: pytest.MonkeyPatch,
    issues: list[SimpleNamespace],
):
    store = _FakeIssuesStore(issues)
    recorded_calls: list[dict] = []

    async def _fake_list_unresolved_issues_summary(
        self: ErrorsRepository,
        workspace_id: UUID,
        project_id: UUID,
        limit: int,
        search: str | None = None,
    ) -> list[dict]:
        recorded_calls.append(
            {
                "workspace_id": workspace_id,
                "project_id": project_id,
                "limit": limit,
                "search": search,
            }
        )
        return store.list_unresolved_summary(workspace_id, project_id, limit, search)

    monkeypatch.setattr(
        ErrorsRepository,
        "list_unresolved_issues_summary",
        _fake_list_unresolved_issues_summary,
    )
    monkeypatch.setattr(settings, "internal_service_secret", "test-internal-secret")

    app = create_app()

    async def _override_session():
        yield _DummySession()

    app.dependency_overrides[get_session] = _override_session
    return app, recorded_calls


async def test_internal_issue_missing_token_returns_401(internal_client) -> None:
    app, workspace_id, project_id, issue = internal_client
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/internal/issues/{issue.id}",
            params={"workspace_id": str(workspace_id), "project_id": str(project_id)},
        )

    assert resp.status_code == 401
    assert resp.json() == {"detail": "Missing or invalid service token"}


async def test_internal_issue_wrong_token_returns_401(internal_client) -> None:
    app, workspace_id, project_id, issue = internal_client
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/internal/issues/{issue.id}",
            params={"workspace_id": str(workspace_id), "project_id": str(project_id)},
            headers={"X-Service-Token": "wrong-secret"},
        )

    assert resp.status_code == 401
    assert resp.json() == {"detail": "Missing or invalid service token"}


async def test_internal_issue_valid_token_and_matching_ids_returns_200(internal_client) -> None:
    app, workspace_id, project_id, issue = internal_client
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/internal/issues/{issue.id}",
            params={"workspace_id": str(workspace_id), "project_id": str(project_id)},
            headers={"X-Service-Token": "test-internal-secret"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == str(issue.id)
    assert data["title"] == "TimeoutError: DB pool exhausted"
    assert data["exception_type"] == "TimeoutError"
    assert data["culprit"] == "app/db.py:acquire"
    assert data["level"] == "error"
    assert data["status"] == "unresolved"
    assert data["occurrence_count"] == 12
    assert data["affected_users_count"] == 4
    assert data["first_release"] == "v1.0.0"
    assert data["last_release"] == "v1.0.1"
    assert data["first_seen"] == "2026-12-16T10:00:00Z"
    assert data["last_seen"] == "2026-12-16T10:00:00Z"


async def test_internal_issue_wrong_workspace_id_returns_404(internal_client) -> None:
    app, _, project_id, issue = internal_client
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/internal/issues/{issue.id}",
            params={"workspace_id": str(uuid4()), "project_id": str(project_id)},
            headers={"X-Service-Token": "test-internal-secret"},
        )

    assert resp.status_code == 404
    assert resp.json() == {"detail": "The requested resource was not found"}


async def test_internal_issue_wrong_project_id_returns_404(internal_client) -> None:
    app, workspace_id, _, issue = internal_client
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/internal/issues/{issue.id}",
            params={"workspace_id": str(workspace_id), "project_id": str(uuid4())},
            headers={"X-Service-Token": "test-internal-secret"},
        )

    assert resp.status_code == 404
    assert resp.json() == {"detail": "The requested resource was not found"}


async def test_internal_issue_unknown_issue_id_returns_404(internal_client) -> None:
    app, workspace_id, project_id, _ = internal_client
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/internal/issues/{uuid4()}",
            params={"workspace_id": str(workspace_id), "project_id": str(project_id)},
            headers={"X-Service-Token": "test-internal-secret"},
        )

    assert resp.status_code == 404
    assert resp.json() == {"detail": "The requested resource was not found"}


@pytest.mark.parametrize(
    ("issue_id", "workspace_id", "project_id"),
    [
        ("not-a-uuid", str(uuid4()), str(uuid4())),
        (str(uuid4()), "not-a-uuid", str(uuid4())),
        (str(uuid4()), str(uuid4()), "not-a-uuid"),
    ],
)
async def test_internal_issue_invalid_uuids_return_422(
    internal_client,
    issue_id: str,
    workspace_id: str,
    project_id: str,
) -> None:
    app, _, _, _ = internal_client
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/internal/issues/{issue_id}",
            params={"workspace_id": workspace_id, "project_id": project_id},
            headers={"X-Service-Token": "test-internal-secret"},
        )

    assert resp.status_code == 422


def test_internal_service_secret_loads_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERNAL_SERVICE_SECRET", "env-secret-value")
    loaded = Settings(_env_file=None)
    assert loaded.internal_service_secret == "env-secret-value"


async def test_lifespan_fails_when_internal_service_secret_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "internal_service_secret", "   ")
    app = create_app()
    with pytest.raises(RuntimeError, match="INTERNAL_SERVICE_SECRET"):
        async with lifespan(app):
            pass


# ---------------------------------------------------------------------------
# Internal list issues endpoint tests
# ---------------------------------------------------------------------------


async def test_internal_list_issues_missing_token_returns_401(internal_client) -> None:
    app, workspace_id, project_id, _ = internal_client
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/api/v1/internal/issues",
            params={"workspace_id": str(workspace_id), "project_id": str(project_id)},
        )

    assert resp.status_code == 401
    assert resp.json() == {"detail": "Missing or invalid service token"}


async def test_internal_list_issues_wrong_token_returns_401(internal_client) -> None:
    app, workspace_id, project_id, _ = internal_client
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/api/v1/internal/issues",
            params={"workspace_id": str(workspace_id), "project_id": str(project_id)},
            headers={"X-Service-Token": "wrong-secret"},
        )

    assert resp.status_code == 401
    assert resp.json() == {"detail": "Missing or invalid service token"}


async def test_internal_list_issues_returns_exact_summary_fields_only(internal_client) -> None:
    app, workspace_id, project_id, issue = internal_client
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/api/v1/internal/issues",
            params={"workspace_id": str(workspace_id), "project_id": str(project_id)},
            headers={"X-Service-Token": "test-internal-secret"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert set(data[0].keys()) == {
        "id",
        "title",
        "exception_type",
        "occurrence_count",
        "last_seen_at",
    }
    assert data[0] == {
        "id": str(issue.id),
        "title": "TimeoutError: DB pool exhausted",
        "exception_type": "TimeoutError",
        "occurrence_count": 12,
        "last_seen_at": "2026-12-16T10:00:00Z",
    }


async def test_internal_list_issues_tenant_isolation_status_filter_and_ordering(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws_id = uuid4()
    other_ws_id = uuid4()
    proj_id = uuid4()
    other_proj_id = uuid4()
    base = datetime(2026, 12, 16, 10, 0, 0, tzinfo=UTC)

    older = _make_issue(ws_id, proj_id, title="Older error", last_seen_at=base - timedelta(hours=2))
    newer = _make_issue(ws_id, proj_id, title="Newer error", last_seen_at=base + timedelta(hours=1))
    resolved = _make_issue(
        ws_id,
        proj_id,
        title="Resolved error",
        status="resolved",
        last_seen_at=base + timedelta(hours=5),
    )
    ignored = _make_issue(
        ws_id,
        proj_id,
        title="Ignored error",
        status="ignored",
        last_seen_at=base + timedelta(hours=6),
    )
    wrong_ws = _make_issue(
        other_ws_id, proj_id, title="Other ws error", last_seen_at=base + timedelta(hours=7)
    )
    wrong_proj = _make_issue(
        ws_id, other_proj_id, title="Other proj error", last_seen_at=base + timedelta(hours=8)
    )

    app, _ = _make_list_app(monkeypatch, [older, newer, resolved, ignored, wrong_ws, wrong_proj])

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/api/v1/internal/issues",
            params={"workspace_id": str(ws_id), "project_id": str(proj_id)},
            headers={"X-Service-Token": "test-internal-secret"},
        )

    assert resp.status_code == 200
    assert [item["id"] for item in resp.json()] == [str(newer.id), str(older.id)]


async def test_internal_list_issues_search_case_insensitive_and_literal_wildcards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws_id = uuid4()
    proj_id = uuid4()
    pct = _make_issue(ws_id, proj_id, title="Disk usage 100% full")
    underscore = _make_issue(ws_id, proj_id, title="user_profile_missing")
    plain = _make_issue(ws_id, proj_id, title="Disk usage 1000 full")
    other = _make_issue(ws_id, proj_id, title="userXprofileXmissing")

    app, _ = _make_list_app(monkeypatch, [pct, underscore, plain, other])

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp_pct = await client.get(
            "/api/v1/internal/issues",
            params={"workspace_id": str(ws_id), "project_id": str(proj_id), "search": "100%"},
            headers={"X-Service-Token": "test-internal-secret"},
        )
        resp_under = await client.get(
            "/api/v1/internal/issues",
            params={
                "workspace_id": str(ws_id),
                "project_id": str(proj_id),
                "search": "USER_PROFILE",
            },
            headers={"X-Service-Token": "test-internal-secret"},
        )

    assert resp_pct.status_code == 200
    assert [item["id"] for item in resp_pct.json()] == [str(pct.id)]
    assert resp_under.status_code == 200
    assert [item["id"] for item in resp_under.json()] == [str(underscore.id)]


async def test_internal_list_issues_limit_default_and_bounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws_id = uuid4()
    proj_id = uuid4()
    base = datetime(2026, 12, 16, 10, 0, 0, tzinfo=UTC)
    issues = [
        _make_issue(ws_id, proj_id, title=f"Error {i}", last_seen_at=base + timedelta(minutes=i))
        for i in range(25)
    ]

    app, recorded_calls = _make_list_app(monkeypatch, issues)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        default_resp = await client.get(
            "/api/v1/internal/issues",
            params={"workspace_id": str(ws_id), "project_id": str(proj_id)},
            headers={"X-Service-Token": "test-internal-secret"},
        )
        max_resp = await client.get(
            "/api/v1/internal/issues",
            params={"workspace_id": str(ws_id), "project_id": str(proj_id), "limit": 20},
            headers={"X-Service-Token": "test-internal-secret"},
        )
        too_high = await client.get(
            "/api/v1/internal/issues",
            params={"workspace_id": str(ws_id), "project_id": str(proj_id), "limit": 21},
            headers={"X-Service-Token": "test-internal-secret"},
        )
        too_low = await client.get(
            "/api/v1/internal/issues",
            params={"workspace_id": str(ws_id), "project_id": str(proj_id), "limit": 0},
            headers={"X-Service-Token": "test-internal-secret"},
        )

    assert default_resp.status_code == 200
    assert len(default_resp.json()) == 10
    assert recorded_calls[0]["limit"] == 10
    assert max_resp.status_code == 200
    assert len(max_resp.json()) == 20
    assert too_high.status_code == 422
    assert too_low.status_code == 422


async def test_repository_list_unresolved_issues_summary_sql_escapes_wildcards() -> None:
    captured: list = []

    class _FakeResult:
        def mappings(self):
            return self

        def all(self):
            return []

    class _CapturingSession:
        async def execute(self, stmt):
            captured.append(stmt)
            return _FakeResult()

    repo = ErrorsRepository(_CapturingSession())  # type: ignore[arg-type]
    ws_id = uuid4()
    proj_id = uuid4()
    await repo.list_unresolved_issues_summary(
        workspace_id=ws_id,
        project_id=proj_id,
        limit=10,
        search="100%_err",
    )

    assert len(captured) == 1
    compiled = captured[0].compile(dialect=postgresql.dialect())
    sql = str(compiled)
    params = compiled.params

    assert "issues.workspace_id =" in sql
    assert "issues.project_id =" in sql
    assert "issues.status =" in sql
    assert "ORDER BY processing.issues.last_seen_at DESC" in sql
    assert "LIMIT" in sql
    assert "ILIKE" in sql
    assert "ESCAPE" in sql
    assert "unresolved" in params.values()
    assert any(isinstance(v, str) and "/%" in v and "/_" in v for v in params.values())
    selected_cols = {col.name for col in captured[0].selected_columns}
    assert selected_cols == {
        "id",
        "title",
        "exception_type",
        "occurrence_count",
        "last_seen_at",
    }
