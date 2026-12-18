from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient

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


def _make_issue(
    workspace_id: UUID, project_id: UUID, issue_id: UUID | None = None
) -> SimpleNamespace:
    now = datetime(2026, 12, 16, 10, 0, 0, tzinfo=UTC)
    return SimpleNamespace(
        id=issue_id or uuid4(),
        workspace_id=workspace_id,
        project_id=project_id,
        title="TimeoutError: DB pool exhausted",
        status="unresolved",
        level="error",
        exception_type="TimeoutError",
        culprit="app/db.py:acquire",
        occurrence_count=12,
        first_seen_at=now,
        last_seen_at=now,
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
    monkeypatch.setattr(settings, "internal_service_secret", "test-internal-secret")

    app = create_app()

    async def _override_session():
        yield _DummySession()

    app.dependency_overrides[get_session] = _override_session
    return app, workspace_id, project_id, issue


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
