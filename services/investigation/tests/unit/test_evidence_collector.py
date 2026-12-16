import logging
from uuid import UUID, uuid4

import httpx
import pytest

from app.clients.processing import (
    IssueFetchResult,
    ProcessingClient,
    ProcessingClientProtocol,
)
from app.evidence.collector import EvidenceCollector
from app.knowledge.retriever import IncidentIssueSnapshot, IncidentSnapshot
from app.main import create_app, lifespan


def _issue_payload(issue_id: UUID) -> dict[str, object]:
    return {
        "id": str(issue_id),
        "title": "TimeoutError: DB pool exhausted",
        "status": "unresolved",
        "level": "error",
        "exception_type": "TimeoutError",
        "culprit": "app/db.py:acquire",
        "occurrence_count": 42,
        "first_seen": "2026-12-16T08:00:00Z",
        "last_seen": "2026-12-16T09:30:00Z",
        "first_release": "v1.0.0",
        "last_release": "v1.0.2",
        "affected_users_count": 15,
    }


def _make_client(
    handler,
    *,
    token: str = "secret-token",
    retries: int = 1,
) -> tuple[ProcessingClient, httpx.AsyncClient]:
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client = ProcessingClient(
        base_url="http://processing.test",
        service_token=token,
        timeout_seconds=5.0,
        retries=retries,
        client=http_client,
    )
    return client, http_client


async def test_collector_200_returns_collected_draft_and_sends_headers_and_params() -> None:
    workspace_id = uuid4()
    project_id = uuid4()
    issue_id = uuid4()
    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        return httpx.Response(200, json=_issue_payload(issue_id))

    client, http_client = _make_client(handler, token="my-service-token")
    async with http_client:
        collector = EvidenceCollector(processing_client=client)
        drafts = await collector.collect_issue_evidence(
            workspace_id=workspace_id,
            project_id=project_id,
            snapshot=IncidentSnapshot(
                title="DB outage",
                issues=[IncidentIssueSnapshot(issue_id=issue_id)],
            ),
        )

    assert len(seen_requests) == 1
    req = seen_requests[0]
    assert req.url.path == f"/api/v1/internal/issues/{issue_id}"
    assert req.url.params["workspace_id"] == str(workspace_id)
    assert req.url.params["project_id"] == str(project_id)
    assert req.headers["X-Service-Token"] == "my-service-token"

    assert len(drafts) == 1
    draft = drafts[0]
    assert draft.source_type == "issue"
    assert draft.source_record_id == issue_id
    assert draft.source_reference == f"processing:/internal/issues/{issue_id}"
    assert draft.collection_status == "collected"
    assert draft.relevance_score is None
    assert draft.evidence_summary is not None
    assert "TimeoutError: DB pool exhausted" in draft.evidence_summary
    assert "app/db.py:acquire" in draft.evidence_summary
    assert "v1.0.2" in draft.evidence_summary
    assert "42" in draft.evidence_summary
    assert draft.metadata == {
        "issue_id": str(issue_id),
        "status": "unresolved",
        "level": "error",
        "occurrence_count": 42,
        "affected_users_count": 15,
    }


async def test_collector_404_returns_empty_draft_without_retry() -> None:
    issue_id = uuid4()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(404, json={"detail": "The requested resource was not found"})

    client, http_client = _make_client(handler)
    async with http_client:
        collector = EvidenceCollector(processing_client=client)
        drafts = await collector.collect_issue_evidence(
            workspace_id=uuid4(),
            project_id=uuid4(),
            snapshot=IncidentSnapshot(issues=[IncidentIssueSnapshot(issue_id=issue_id)]),
        )

    assert calls == 1
    assert len(drafts) == 1
    assert drafts[0].collection_status == "empty"
    assert drafts[0].evidence_summary is not None
    assert "not found" in drafts[0].evidence_summary.lower()


async def test_client_retries_once_on_500_then_succeeds() -> None:
    issue_id = uuid4()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(500, json={"detail": "Internal error"})
        return httpx.Response(200, json=_issue_payload(issue_id))

    client, http_client = _make_client(handler)
    async with http_client:
        collector = EvidenceCollector(processing_client=client)
        drafts = await collector.collect_issue_evidence(
            workspace_id=uuid4(),
            project_id=uuid4(),
            snapshot=IncidentSnapshot(issues=[IncidentIssueSnapshot(issue_id=issue_id)]),
        )

    assert calls == 2
    assert len(drafts) == 1
    assert drafts[0].collection_status == "collected"


async def test_client_500_twice_returns_unavailable() -> None:
    issue_id = uuid4()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500, json={"detail": "Still down"})

    client, http_client = _make_client(handler)
    async with http_client:
        collector = EvidenceCollector(processing_client=client)
        drafts = await collector.collect_issue_evidence(
            workspace_id=uuid4(),
            project_id=uuid4(),
            snapshot=IncidentSnapshot(issues=[IncidentIssueSnapshot(issue_id=issue_id)]),
        )

    assert calls == 2
    assert len(drafts) == 1
    assert drafts[0].collection_status == "unavailable"
    assert drafts[0].evidence_summary == "Processing returned HTTP 500"


async def test_client_timeout_retries_once_and_returns_unavailable() -> None:
    issue_id = uuid4()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("timed out", request=request)

    client, http_client = _make_client(handler)
    async with http_client:
        collector = EvidenceCollector(processing_client=client)
        drafts = await collector.collect_issue_evidence(
            workspace_id=uuid4(),
            project_id=uuid4(),
            snapshot=IncidentSnapshot(issues=[IncidentIssueSnapshot(issue_id=issue_id)]),
        )

    assert calls == 2
    assert len(drafts) == 1
    assert drafts[0].collection_status == "unavailable"
    assert drafts[0].evidence_summary == "Processing request timed out"


async def test_client_401_not_retried_returns_unavailable_and_logs_without_secret(
    caplog: pytest.LogCaptureFixture,
) -> None:
    issue_id = uuid4()
    secret = "super-sensitive-secret-token"
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(401, json={"detail": "Missing or invalid service token"})

    client, http_client = _make_client(handler, token=secret)
    with caplog.at_level(logging.ERROR):
        async with http_client:
            collector = EvidenceCollector(processing_client=client)
            drafts = await collector.collect_issue_evidence(
                workspace_id=uuid4(),
                project_id=uuid4(),
                snapshot=IncidentSnapshot(issues=[IncidentIssueSnapshot(issue_id=issue_id)]),
            )

    assert calls == 1
    assert len(drafts) == 1
    assert drafts[0].collection_status == "unavailable"
    assert drafts[0].evidence_summary == "Processing authentication failed"
    assert any(record.levelno == logging.ERROR for record in caplog.records)
    assert secret not in caplog.text


@pytest.mark.parametrize("status_code", [400, 403, 422])
async def test_client_other_4xx_never_retried(status_code: int) -> None:
    issue_id = uuid4()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status_code)

    client, http_client = _make_client(handler)
    async with http_client:
        result = await client.get_issue(
            workspace_id=uuid4(),
            project_id=uuid4(),
            issue_id=issue_id,
        )

    assert calls == 1
    assert result.status == "unavailable"


async def test_collector_caps_issues_at_max_issues() -> None:
    issue_ids = [uuid4() for _ in range(7)]
    requested_ids: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        raw_id = request.url.path.rsplit("/", 1)[-1]
        requested_ids.append(raw_id)
        return httpx.Response(200, json=_issue_payload(UUID(raw_id)))

    client, http_client = _make_client(handler)
    async with http_client:
        collector = EvidenceCollector(processing_client=client, max_issues=5)
        drafts = await collector.collect_issue_evidence(
            workspace_id=uuid4(),
            project_id=uuid4(),
            snapshot=IncidentSnapshot(
                issues=[IncidentIssueSnapshot(issue_id=i) for i in issue_ids]
            ),
        )

    assert len(drafts) == 5
    assert requested_ids == [str(i) for i in issue_ids[:5]]


async def test_collector_isolates_failures_across_concurrent_issues() -> None:
    ok_id = uuid4()
    boom_id = uuid4()

    class _MixedClient(ProcessingClientProtocol):
        async def get_issue(
            self,
            *,
            workspace_id: UUID,
            project_id: UUID,
            issue_id: UUID,
        ) -> IssueFetchResult:
            if issue_id == boom_id:
                raise RuntimeError("unexpected client crash")
            return IssueFetchResult(
                status="not_found",
                reason="Issue not found",
            )

    collector = EvidenceCollector(processing_client=_MixedClient(), max_issues=5)
    drafts = await collector.collect_issue_evidence(
        workspace_id=uuid4(),
        project_id=uuid4(),
        snapshot=IncidentSnapshot(
            issues=[
                IncidentIssueSnapshot(issue_id=boom_id),
                IncidentIssueSnapshot(issue_id=ok_id),
            ]
        ),
    )

    assert len(drafts) == 2
    assert drafts[0].source_record_id == boom_id
    assert drafts[0].collection_status == "unavailable"
    assert drafts[0].evidence_summary == "Issue lookup failed: RuntimeError"
    assert drafts[1].source_record_id == ok_id
    assert drafts[1].collection_status == "empty"


async def test_lifespan_fails_when_processing_secret_is_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PROCESSING_INTERNAL_SERVICE_SECRET", raising=False)
    monkeypatch.delenv("INVESTIGATION_PROCESSING_INTERNAL_SERVICE_SECRET", raising=False)
    app = create_app()

    with pytest.raises(RuntimeError, match="PROCESSING_INTERNAL_SERVICE_SECRET"):
        async with lifespan(app):
            pass
