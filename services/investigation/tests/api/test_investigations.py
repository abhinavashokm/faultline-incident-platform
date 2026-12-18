from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

from faultline_auth import Principal, get_principal
from httpx import ASGITransport, AsyncClient

from app.core.exceptions import ConflictError, EmbeddingError
from app.dependencies import (
    get_investigation_service,
    get_investigation_worker,
    get_knowledge_indexer,
)
from app.investigations.models import Evidence, Investigation, Recommendation
from app.investigations.service import InvestigationDetails, InvestigationService
from app.investigations.worker import InvestigationWorker
from app.knowledge.service import KnowledgeIndexerService, ResolvedIncidentSolution
from app.main import create_app


def _make_principal(workspace_id: UUID | None = None) -> Principal:
    return Principal(
        user_id=uuid4(),
        workspace_id=workspace_id or uuid4(),
        role="admin",
    )


async def test_create_incident_investigation_returns_202_and_schedules_run() -> None:
    app = create_app()
    principal = _make_principal()
    project_id = uuid4()
    incident_id = uuid4()
    investigation_id = uuid4()

    created = Investigation(
        id=investigation_id,
        workspace_id=principal.workspace_id,
        project_id=project_id,
        subject_type="incident",
        subject_id=incident_id,
        subject_snapshot={"title": "DB pool exhausted", "description": None, "issues": []},
        status="pending",
    )
    mock_service = MagicMock(spec=InvestigationService)
    mock_service.create_investigation = AsyncMock(return_value=created)
    mock_worker = MagicMock(spec=InvestigationWorker)

    app.dependency_overrides[get_principal] = lambda: principal
    app.dependency_overrides[get_investigation_service] = lambda: mock_service
    app.dependency_overrides[get_investigation_worker] = lambda: MagicMock(spec=InvestigationWorker)
    app.dependency_overrides[get_investigation_worker] = lambda: mock_worker

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            f"/api/v1/projects/{project_id}/incidents/{incident_id}/investigations",
            json={"title": "DB pool exhausted", "include_logs": True},
        )

    assert response.status_code == 202
    assert response.json() == {
        "investigation_id": str(investigation_id),
        "status": "pending",
    }
    mock_service.create_investigation.assert_awaited_once()
    call_kwargs = mock_service.create_investigation.call_args.kwargs
    assert call_kwargs["workspace_id"] == principal.workspace_id
    assert call_kwargs["project_id"] == project_id
    assert call_kwargs["subject_type"] == "incident"
    assert call_kwargs["subject_id"] == incident_id
    assert call_kwargs["snapshot"].title == "DB pool exhausted"

    mock_worker.notify.assert_called_once_with()


async def test_create_incident_investigation_returns_409_on_conflict() -> None:
    app = create_app()
    principal = _make_principal()
    mock_service = MagicMock(spec=InvestigationService)
    mock_service.create_investigation = AsyncMock(
        side_effect=ConflictError("An active investigation already exists for this subject")
    )

    app.dependency_overrides[get_principal] = lambda: principal
    app.dependency_overrides[get_investigation_service] = lambda: mock_service
    app.dependency_overrides[get_investigation_worker] = lambda: MagicMock(spec=InvestigationWorker)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            f"/api/v1/projects/{uuid4()}/incidents/{uuid4()}/investigations",
            json={"title": "DB pool exhausted"},
        )

    assert response.status_code == 409
    assert "active investigation" in response.json()["detail"]


async def test_get_latest_incident_investigation_returns_200() -> None:
    app = create_app()
    principal = _make_principal()
    project_id = uuid4()
    incident_id = uuid4()
    investigation_id = uuid4()
    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=UTC)

    inv = Investigation(
        id=investigation_id,
        workspace_id=principal.workspace_id,
        project_id=project_id,
        subject_type="incident",
        subject_id=incident_id,
        subject_snapshot={"title": "DB pool exhausted", "description": None, "issues": []},
        status="completed",
        summary="Pool exhausted",
        likely_cause="Unclosed DB sessions",
        confidence_label="high",
        model_name="gpt-4o-mini",
        started_at=now,
        completed_at=now,
        error_message=None,
        created_at=now,
    )
    ev = Evidence(
        id=uuid4(),
        workspace_id=principal.workspace_id,
        project_id=project_id,
        investigation_id=investigation_id,
        source_type="knowledge_chunk",
        source_record_id=uuid4(),
        source_reference="knowledge:runbook:1",
        collection_status="collected",
        evidence_summary="Inspect pg_stat_activity",
        relevance_score=Decimal("0.8500"),
        cited_by_llm=True,
        collected_at=now,
        evidence_metadata={"document_title": "DB Pool Runbook"},
    )
    rec = Recommendation(
        id=uuid4(),
        workspace_id=principal.workspace_id,
        project_id=project_id,
        investigation_id=investigation_id,
        action_type="rollback",
        description="Roll back v2.18.0",
        rationale="Restores connection cleanup",
        priority="high",
        status="proposed",
        created_at=now,
    )

    mock_service = MagicMock(spec=InvestigationService)
    mock_service.get_latest_investigation = AsyncMock(
        return_value=InvestigationDetails(
            investigation=inv,
            evidence=(ev,),
            recommendations=(rec,),
        )
    )

    app.dependency_overrides[get_principal] = lambda: principal
    app.dependency_overrides[get_investigation_service] = lambda: mock_service
    app.dependency_overrides[get_investigation_worker] = lambda: MagicMock(spec=InvestigationWorker)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            f"/api/v1/projects/{project_id}/incidents/{incident_id}/investigations/latest"
        )

    assert response.status_code == 200
    body = response.json()
    assert body["investigation_id"] == str(investigation_id)
    assert body["status"] == "completed"
    assert body["confidence_label"] == "high"
    assert len(body["evidence"]) == 1
    assert body["evidence"][0]["cited_by_llm"] is True
    assert body["evidence"][0]["relevance_score"] == "0.8500"
    assert len(body["recommendations"]) == 1
    assert body["recommendations"][0]["action_type"] == "rollback"


async def test_get_latest_incident_investigation_returns_404_when_missing() -> None:
    app = create_app()
    principal = _make_principal()
    mock_service = MagicMock(spec=InvestigationService)
    mock_service.get_latest_investigation = AsyncMock(return_value=None)

    app.dependency_overrides[get_principal] = lambda: principal
    app.dependency_overrides[get_investigation_service] = lambda: mock_service
    app.dependency_overrides[get_investigation_worker] = lambda: MagicMock(spec=InvestigationWorker)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            f"/api/v1/projects/{uuid4()}/incidents/{uuid4()}/investigations/latest"
        )

    assert response.status_code == 404


async def test_investigations_endpoints_require_auth() -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        post_resp = await client.post(
            f"/api/v1/projects/{uuid4()}/incidents/{uuid4()}/investigations",
            json={"title": "Test"},
        )
        get_resp = await client.get(
            f"/api/v1/projects/{uuid4()}/incidents/{uuid4()}/investigations/latest"
        )
        get_sol_resp = await client.get(
            f"/api/v1/projects/{uuid4()}/incidents/{uuid4()}/investigations/solution"
        )
        put_sol_resp = await client.put(
            f"/api/v1/projects/{uuid4()}/incidents/{uuid4()}/investigations/solution",
            json={"title": "Test", "solution": "Restarted pod"},
        )

    assert post_resp.status_code in (401, 403)
    assert get_resp.status_code in (401, 403)
    assert get_sol_resp.status_code in (401, 403)
    assert put_sol_resp.status_code in (401, 403)


async def test_upsert_and_get_incident_solution_returns_200() -> None:
    app = create_app()
    principal = _make_principal()
    project_id = uuid4()
    incident_id = uuid4()
    document_id = uuid4()
    now = datetime(2026, 4, 1, 12, 0, tzinfo=UTC)

    saved = ResolvedIncidentSolution(
        document_id=document_id,
        incident_id=incident_id,
        status="ready",
        root_cause="Missing fallback",
        solution="Restored default USD currency fallback",
        updated_at=now,
        created_at=now,
    )
    mock_indexer = MagicMock(spec=KnowledgeIndexerService)
    mock_indexer.index_resolved_incident_solution = AsyncMock(return_value=saved)
    mock_indexer.get_resolved_incident_solution = AsyncMock(return_value=saved)

    app.dependency_overrides[get_principal] = lambda: principal
    app.dependency_overrides[get_knowledge_indexer] = lambda: mock_indexer

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        put_resp = await client.put(
            f"/api/v1/projects/{project_id}/incidents/{incident_id}/investigations/solution",
            json={
                "title": "Checkout 500s",
                "description": "500 errors after deploy",
                "issues": [],
                "root_cause": "Missing fallback",
                "solution": "Restored default USD currency fallback",
            },
        )
        get_resp = await client.get(
            f"/api/v1/projects/{project_id}/incidents/{incident_id}/investigations/solution"
        )

    assert put_resp.status_code == 200
    assert put_resp.json()["document_id"] == str(document_id)
    assert put_resp.json()["status"] == "ready"
    assert put_resp.json()["solution"] == "Restored default USD currency fallback"
    assert get_resp.status_code == 200
    assert get_resp.json() == put_resp.json()


async def test_get_incident_solution_returns_404_when_missing() -> None:
    app = create_app()
    principal = _make_principal()
    mock_indexer = MagicMock(spec=KnowledgeIndexerService)
    mock_indexer.get_resolved_incident_solution = AsyncMock(return_value=None)

    app.dependency_overrides[get_principal] = lambda: principal
    app.dependency_overrides[get_knowledge_indexer] = lambda: mock_indexer

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/projects/{uuid4()}/incidents/{uuid4()}/investigations/solution"
        )

    assert resp.status_code == 404


async def test_upsert_incident_solution_returns_503_on_embedding_error() -> None:
    app = create_app()
    principal = _make_principal()
    mock_indexer = MagicMock(spec=KnowledgeIndexerService)
    mock_indexer.index_resolved_incident_solution = AsyncMock(
        side_effect=EmbeddingError("OpenAI embedding API unavailable")
    )

    app.dependency_overrides[get_principal] = lambda: principal
    app.dependency_overrides[get_knowledge_indexer] = lambda: mock_indexer

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.put(
            f"/api/v1/projects/{uuid4()}/incidents/{uuid4()}/investigations/solution",
            json={"title": "Checkout 500s", "solution": "Rolled back release"},
        )

    assert resp.status_code == 503
    assert "unavailable" in resp.json()["detail"]
