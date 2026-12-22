from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi import status
from faultline_auth import Principal
from httpx import ASGITransport, AsyncClient

from app.core.exceptions import EmbeddingError
from app.dependencies import get_knowledge_indexer, get_principal
from app.knowledge.service import KnowledgeIndexerService, RunbookDetail, RunbookSummary
from app.main import create_app


def _make_principal() -> Principal:
    return Principal(
        user_id=uuid4(),
        workspace_id=uuid4(),
        role="admin",
    )


def _make_runbook_detail(
    *,
    project_id=None,
    document_id=None,
    title: str = "DB Pool Exhausted",
    source_uri: str | None = "runbooks/db-pool.md",
    content: str = "# DB Pool\nCheck active connections.",
) -> RunbookDetail:
    now = datetime(2026, 4, 1, 12, 0, tzinfo=UTC)
    return RunbookDetail(
        document_id=document_id or uuid4(),
        project_id=project_id or uuid4(),
        title=title,
        source_uri=source_uri,
        status="ready",
        content=content,
        updated_at=now,
        created_at=now,
    )


async def test_runbooks_endpoints_require_auth() -> None:
    app = create_app()
    project_id = uuid4()
    document_id = uuid4()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        list_resp = await client.get(f"/api/v1/projects/{project_id}/runbooks")
        post_resp = await client.post(
            f"/api/v1/projects/{project_id}/runbooks",
            json={"title": "Test", "content": "Steps"},
        )
        get_resp = await client.get(f"/api/v1/projects/{project_id}/runbooks/{document_id}")
        put_resp = await client.put(
            f"/api/v1/projects/{project_id}/runbooks/{document_id}",
            json={"title": "Test", "content": "Steps"},
        )
        del_resp = await client.delete(f"/api/v1/projects/{project_id}/runbooks/{document_id}")

    for resp in (list_resp, post_resp, get_resp, put_resp, del_resp):
        assert resp.status_code in (401, 403)


async def test_list_create_get_update_delete_runbooks() -> None:
    app = create_app()
    principal = _make_principal()
    project_id = uuid4()
    saved = _make_runbook_detail(project_id=project_id)
    summary = RunbookSummary(
        document_id=saved.document_id,
        project_id=saved.project_id,
        title=saved.title,
        source_uri=saved.source_uri,
        status=saved.status,
        updated_at=saved.updated_at,
        created_at=saved.created_at,
    )

    mock_indexer = MagicMock(spec=KnowledgeIndexerService)
    mock_indexer.list_runbooks = AsyncMock(return_value=[summary])
    mock_indexer.create_runbook = AsyncMock(return_value=saved)
    mock_indexer.get_runbook = AsyncMock(return_value=saved)
    mock_indexer.update_runbook = AsyncMock(return_value=saved)
    mock_indexer.delete_runbook = AsyncMock(return_value=True)

    app.dependency_overrides[get_principal] = lambda: principal
    app.dependency_overrides[get_knowledge_indexer] = lambda: mock_indexer

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        list_resp = await client.get(f"/api/v1/projects/{project_id}/runbooks")
        create_resp = await client.post(
            f"/api/v1/projects/{project_id}/runbooks",
            json={
                "title": saved.title,
                "content": saved.content,
                "source_uri": saved.source_uri,
            },
        )
        get_resp = await client.get(f"/api/v1/projects/{project_id}/runbooks/{saved.document_id}")
        update_resp = await client.put(
            f"/api/v1/projects/{project_id}/runbooks/{saved.document_id}",
            json={"title": saved.title, "content": saved.content},
        )
        delete_resp = await client.delete(
            f"/api/v1/projects/{project_id}/runbooks/{saved.document_id}"
        )

    assert list_resp.status_code == status.HTTP_200_OK
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["document_id"] == str(saved.document_id)

    assert create_resp.status_code == status.HTTP_201_CREATED
    assert create_resp.json()["content"] == saved.content

    assert get_resp.status_code == status.HTTP_200_OK
    assert get_resp.json()["title"] == saved.title

    assert update_resp.status_code == status.HTTP_200_OK
    assert update_resp.json()["document_id"] == str(saved.document_id)

    assert delete_resp.status_code == status.HTTP_204_NO_CONTENT

    mock_indexer.list_runbooks.assert_awaited_once_with(
        workspace_id=principal.workspace_id,
        project_id=project_id,
    )
    mock_indexer.delete_runbook.assert_awaited_once_with(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        document_id=saved.document_id,
    )


async def test_runbook_missing_returns_404() -> None:
    app = create_app()
    principal = _make_principal()
    mock_indexer = MagicMock(spec=KnowledgeIndexerService)
    mock_indexer.get_runbook = AsyncMock(return_value=None)
    mock_indexer.update_runbook = AsyncMock(return_value=None)
    mock_indexer.delete_runbook = AsyncMock(return_value=False)

    app.dependency_overrides[get_principal] = lambda: principal
    app.dependency_overrides[get_knowledge_indexer] = lambda: mock_indexer

    project_id = uuid4()
    document_id = uuid4()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        get_resp = await client.get(f"/api/v1/projects/{project_id}/runbooks/{document_id}")
        put_resp = await client.put(
            f"/api/v1/projects/{project_id}/runbooks/{document_id}",
            json={"title": "Missing", "content": "No content"},
        )
        del_resp = await client.delete(f"/api/v1/projects/{project_id}/runbooks/{document_id}")

    assert get_resp.status_code == status.HTTP_404_NOT_FOUND
    assert put_resp.status_code == status.HTTP_404_NOT_FOUND
    assert del_resp.status_code == status.HTTP_404_NOT_FOUND


async def test_create_runbook_returns_503_on_embedding_error() -> None:
    app = create_app()
    principal = _make_principal()
    mock_indexer = MagicMock(spec=KnowledgeIndexerService)
    mock_indexer.create_runbook = AsyncMock(side_effect=EmbeddingError("Embedding API unavailable"))

    app.dependency_overrides[get_principal] = lambda: principal
    app.dependency_overrides[get_knowledge_indexer] = lambda: mock_indexer

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/projects/{uuid4()}/runbooks",
            json={"title": "Redis Down", "content": "Check sentinel quorum"},
        )

    assert resp.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert "unavailable" in resp.json()["detail"]
