from contextlib import asynccontextmanager
from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.analysis.schemas import (
    AnalysisResult,
    AnalyzedEvidenceItem,
    RecommendationOutput,
)
from app.core.exceptions import ConflictError, NotFoundError
from app.evidence.collector import EvidenceDraft
from app.investigations.models import Evidence, Investigation, Recommendation
from app.investigations.repository import (
    InvestigationRepository,
    _is_active_subject_conflict,
)
from app.investigations.service import InvestigationService
from app.knowledge.retriever import IncidentIssueSnapshot, IncidentSnapshot, RetrievedChunk


class _FakeTransactionState:
    def __init__(self) -> None:
        self.in_transaction = False


class _FakeSession:
    def __init__(self, tx_state: _FakeTransactionState) -> None:
        self._tx_state = tx_state

    @asynccontextmanager
    async def begin(self):
        assert not self._tx_state.in_transaction
        self._tx_state.in_transaction = True
        try:
            yield
        finally:
            self._tx_state.in_transaction = False


class _FakeSessionFactory:
    def __init__(self, tx_state: _FakeTransactionState) -> None:
        self._tx_state = tx_state

    @asynccontextmanager
    async def __call__(self):
        yield _FakeSession(self._tx_state)


class _InMemoryInvestigationStore:
    def __init__(self) -> None:
        self.investigations: dict[UUID, Investigation] = {}
        self.evidence: list[Evidence] = []
        self.recommendations: list[Recommendation] = []


class _FakeInvestigationRepository(InvestigationRepository):
    def __init__(self, store: _InMemoryInvestigationStore) -> None:
        self._store = store

    async def get_by_id(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
    ) -> Investigation | None:
        inv = self._store.investigations.get(investigation_id)
        if inv is None or inv.workspace_id != workspace_id or inv.project_id != project_id:
            return None
        return inv

    async def create_pending(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        subject_type: str,
        subject_id: UUID,
        subject_snapshot: dict[str, object],
    ) -> Investigation:
        for existing in self._store.investigations.values():
            if (
                existing.workspace_id == workspace_id
                and existing.subject_type == subject_type
                and existing.subject_id == subject_id
                and existing.status in ("pending", "running")
            ):
                raise ConflictError("An active investigation already exists for this subject")

        inv = Investigation(
            id=uuid4(),
            workspace_id=workspace_id,
            project_id=project_id,
            subject_type=subject_type,
            subject_id=subject_id,
            subject_snapshot=subject_snapshot,
            status="pending",
        )
        self._store.investigations[inv.id] = inv
        return inv

    async def claim_pending_for_run(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
        started_at: datetime,
    ) -> Investigation | None:
        inv = await self.get_by_id(
            workspace_id=workspace_id,
            project_id=project_id,
            investigation_id=investigation_id,
        )
        if inv is None or inv.status != "pending":
            return None
        inv.status = "running"
        inv.started_at = started_at
        return inv

    async def save_result_if_running(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
        result: AnalysisResult,
        completed_at: datetime,
    ) -> Investigation | None:
        inv = await self.get_by_id(
            workspace_id=workspace_id,
            project_id=project_id,
            investigation_id=investigation_id,
        )
        if inv is None or inv.status != "running":
            return None

        inv.status = result.status
        inv.summary = result.summary
        inv.likely_cause = result.likely_cause
        inv.confidence_label = result.confidence_label
        inv.model_name = result.model_name
        inv.completed_at = completed_at
        inv.error_message = result.error_message

        # Reuse the real helper via super() or build rows identically.
        from app.investigations.repository import _build_evidence_row

        for item in result.evidence_items:
            row = _build_evidence_row(
                workspace_id=workspace_id,
                project_id=project_id,
                investigation_id=investigation_id,
                item=item,
            )
            if row is not None:
                self._store.evidence.append(row)

        for rec in result.recommendations:
            self._store.recommendations.append(
                Recommendation(
                    id=uuid4(),
                    workspace_id=workspace_id,
                    project_id=project_id,
                    investigation_id=investigation_id,
                    action_type=rec.action_type,
                    description=rec.description,
                    rationale=rec.rationale,
                    priority=rec.priority,
                    status="proposed",
                )
            )
        return inv


class _FakeRetriever:
    def __init__(
        self,
        tx_state: _FakeTransactionState,
        chunks: list[RetrievedChunk] | Exception,
    ) -> None:
        self._tx_state = tx_state
        self._chunks = chunks

    async def retrieve(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        snapshot: IncidentSnapshot,
    ) -> list[RetrievedChunk]:
        assert not self._tx_state.in_transaction
        if isinstance(self._chunks, Exception):
            raise self._chunks
        return list(self._chunks)


class _FakeEvidenceCollector:
    def __init__(
        self,
        tx_state: _FakeTransactionState,
        drafts: list[EvidenceDraft] | Exception,
    ) -> None:
        self._tx_state = tx_state
        self._drafts = drafts

    async def collect_issue_evidence(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        snapshot: IncidentSnapshot,
    ) -> list[EvidenceDraft]:
        assert not self._tx_state.in_transaction
        if isinstance(self._drafts, Exception):
            raise self._drafts
        return list(self._drafts)


class _FakeAnalysisService:
    def __init__(
        self,
        tx_state: _FakeTransactionState,
        outcome: AnalysisResult | Exception,
        *,
        on_analyze=None,
    ) -> None:
        self._tx_state = tx_state
        self._outcome = outcome
        self._on_analyze = on_analyze

    async def analyze(
        self,
        *,
        snapshot: IncidentSnapshot,
        evidence_drafts: list[EvidenceDraft],
        retrieved_chunks: list[RetrievedChunk],
    ) -> AnalysisResult:
        assert not self._tx_state.in_transaction
        if self._on_analyze is not None:
            self._on_analyze()
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome


def _sample_snapshot() -> IncidentSnapshot:
    return IncidentSnapshot(
        title="DB pool exhausted",
        description="Checkout 500s due to TimeoutError",
        issues=[
            IncidentIssueSnapshot(
                issue_id=uuid4(),
                issue_title="TimeoutError",
                error_type="TimeoutError",
            )
        ],
    )


def _make_service(
    *,
    store: _InMemoryInvestigationStore,
    tx_state: _FakeTransactionState,
    chunks: list[RetrievedChunk] | Exception | None = None,
    drafts: list[EvidenceDraft] | Exception | None = None,
    analysis_outcome: AnalysisResult | Exception | None = None,
    on_analyze=None,
) -> InvestigationService:
    return InvestigationService(
        session_factory=_FakeSessionFactory(tx_state),  # type: ignore[arg-type]
        retriever=_FakeRetriever(tx_state, [] if chunks is None else chunks),
        evidence_collector=_FakeEvidenceCollector(tx_state, [] if drafts is None else drafts),
        analysis_service=_FakeAnalysisService(
            tx_state,
            analysis_outcome
            or AnalysisResult(
                status="inconclusive",
                summary="No evidence",
                confidence_label="low",
            ),
            on_analyze=on_analyze,
        ),
        repository_factory=lambda _session: _FakeInvestigationRepository(store),
    )


async def test_completed_investigation_persists_all_evidence_citations_and_recommendations() -> (
    None
):
    store = _InMemoryInvestigationStore()
    tx_state = _FakeTransactionState()
    workspace_id = uuid4()
    project_id = uuid4()
    subject_id = uuid4()

    collected_draft = EvidenceDraft(
        source_type="issue",
        source_record_id=uuid4(),
        source_reference="processing:/internal/issues/1",
        collection_status="collected",
        evidence_summary="TimeoutError in acquire()",
        relevance_score=None,
        metadata={"occurrence_count": 42},
    )
    unavailable_draft = EvidenceDraft(
        source_type="issue",
        source_record_id=uuid4(),
        source_reference="processing:/internal/issues/2",
        collection_status="unavailable",
        evidence_summary="Processing request timed out",
        relevance_score=None,
        metadata=None,
    )
    chunk = RetrievedChunk(
        chunk_id=uuid4(),
        document_id=uuid4(),
        document_title="DB Pool Runbook",
        source_type="runbook",
        content="Inspect pg_stat_activity.",
        score=0.81234,
    )

    analysis_result = AnalysisResult(
        status="completed",
        summary="Pool exhausted due to unclosed sessions.",
        likely_cause="Recent release leaked DB connections.",
        confidence_label="high",
        model_name="gpt-4o-mini",
        cited_evidence=("E1", "E2"),
        recommendations=(
            RecommendationOutput(
                action_type="rollback",
                description="Roll back release v2.18.0",
                rationale="Restores connection cleanup",
                priority="high",
            ),
        ),
        evidence_items=(
            AnalyzedEvidenceItem(
                evidence_id="E1",
                kind="live_evidence",
                draft=collected_draft,
                cited_by_llm=True,
            ),
            AnalyzedEvidenceItem(
                evidence_id="E2",
                kind="retrieved_chunk",
                chunk=chunk,
                cited_by_llm=False,
            ),
            AnalyzedEvidenceItem(
                evidence_id=None,
                kind="live_evidence",
                draft=unavailable_draft,
                cited_by_llm=False,
            ),
        ),
    )

    service = _make_service(
        store=store,
        tx_state=tx_state,
        chunks=[chunk],
        drafts=[collected_draft, unavailable_draft],
        analysis_outcome=analysis_result,
    )

    created = await service.create_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        subject_type="incident",
        subject_id=subject_id,
        snapshot=_sample_snapshot(),
    )
    assert created.status == "pending"
    assert created.subject_snapshot["title"] == "DB pool exhausted"

    saved = await service.run_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        investigation_id=created.id,
    )

    assert saved.status == "completed"
    assert saved.summary == "Pool exhausted due to unclosed sessions."
    assert saved.likely_cause == "Recent release leaked DB connections."
    assert saved.confidence_label == "high"
    assert saved.model_name == "gpt-4o-mini"
    assert saved.started_at is not None
    assert saved.completed_at is not None
    assert saved.error_message is None

    assert len(store.evidence) == 3
    live_ev, chunk_ev, unavail_ev = store.evidence
    assert live_ev.source_type == "issue"
    assert live_ev.collection_status == "collected"
    assert live_ev.cited_by_llm is True

    assert chunk_ev.source_type == "knowledge_chunk"
    assert chunk_ev.source_record_id == chunk.chunk_id
    assert chunk_ev.relevance_score == Decimal("0.8123")
    assert chunk_ev.cited_by_llm is False

    assert unavail_ev.collection_status == "unavailable"
    assert unavail_ev.cited_by_llm is False

    assert len(store.recommendations) == 1
    assert store.recommendations[0].action_type == "rollback"
    assert store.recommendations[0].priority == "high"
    assert store.recommendations[0].status == "proposed"


@pytest.mark.parametrize("final_status", ["inconclusive", "failed"])
async def test_inconclusive_and_failed_statuses_persist_correctly(final_status: str) -> None:
    store = _InMemoryInvestigationStore()
    tx_state = _FakeTransactionState()
    workspace_id = uuid4()
    project_id = uuid4()
    unavailable_draft = EvidenceDraft(
        source_type="issue",
        source_record_id=uuid4(),
        source_reference="processing:/internal/issues/1",
        collection_status="empty",
        evidence_summary="Issue not found",
        relevance_score=None,
        metadata=None,
    )

    outcome = AnalysisResult(
        status=final_status,  # type: ignore[arg-type]
        summary="Insufficient evidence" if final_status == "inconclusive" else None,
        confidence_label="low" if final_status == "inconclusive" else None,
        model_name=None if final_status == "inconclusive" else "gpt-4o-mini",
        evidence_items=(
            AnalyzedEvidenceItem(
                evidence_id=None,
                kind="live_evidence",
                draft=unavailable_draft,
                cited_by_llm=False,
            ),
        ),
        error_message="LLM timed out" if final_status == "failed" else None,
    )

    service = _make_service(
        store=store,
        tx_state=tx_state,
        drafts=[unavailable_draft],
        analysis_outcome=outcome,
    )
    created = await service.create_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        subject_type="issue",
        subject_id=uuid4(),
        snapshot=_sample_snapshot(),
    )
    saved = await service.run_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        investigation_id=created.id,
    )

    assert saved.status == final_status
    assert saved.completed_at is not None
    assert len(store.evidence) == 1
    assert store.evidence[0].collection_status == "empty"
    assert len(store.recommendations) == 0


async def test_duplicate_active_investigation_raises_conflict_and_allows_after_completion() -> None:
    store = _InMemoryInvestigationStore()
    tx_state = _FakeTransactionState()
    workspace_id = uuid4()
    project_id = uuid4()
    subject_id = uuid4()

    service = _make_service(store=store, tx_state=tx_state)
    first = await service.create_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        subject_type="incident",
        subject_id=subject_id,
        snapshot=_sample_snapshot(),
    )

    with pytest.raises(ConflictError, match="active investigation"):
        await service.create_investigation(
            workspace_id=workspace_id,
            project_id=project_id,
            subject_type="incident",
            subject_id=subject_id,
            snapshot=_sample_snapshot(),
        )

    await service.run_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        investigation_id=first.id,
    )

    second = await service.create_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        subject_type="incident",
        subject_id=subject_id,
        snapshot=_sample_snapshot(),
    )
    assert second.id != first.id


async def test_running_twice_raises_conflict_and_wrong_scope_raises_not_found() -> None:
    store = _InMemoryInvestigationStore()
    tx_state = _FakeTransactionState()
    workspace_id = uuid4()
    project_id = uuid4()

    service = _make_service(store=store, tx_state=tx_state)
    created = await service.create_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        subject_type="incident",
        subject_id=uuid4(),
        snapshot=_sample_snapshot(),
    )

    with pytest.raises(NotFoundError):
        await service.run_investigation(
            workspace_id=uuid4(),
            project_id=project_id,
            investigation_id=created.id,
        )

    await service.run_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        investigation_id=created.id,
    )

    with pytest.raises(ConflictError, match="cannot be run"):
        await service.run_investigation(
            workspace_id=workspace_id,
            project_id=project_id,
            investigation_id=created.id,
        )


async def test_unexpected_error_marks_investigation_failed_with_safe_message() -> None:
    store = _InMemoryInvestigationStore()
    tx_state = _FakeTransactionState()
    workspace_id = uuid4()
    project_id = uuid4()

    service = _make_service(
        store=store,
        tx_state=tx_state,
        chunks=RuntimeError("sensitive-db-secret-details"),
    )
    created = await service.create_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        subject_type="incident",
        subject_id=uuid4(),
        snapshot=_sample_snapshot(),
    )

    saved = await service.run_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        investigation_id=created.id,
    )

    assert saved.status == "failed"
    assert saved.completed_at is not None
    assert saved.error_message == "Investigation failed unexpectedly: RuntimeError"
    assert "sensitive-db-secret-details" not in saved.error_message


async def test_does_not_save_result_if_row_is_no_longer_running() -> None:
    store = _InMemoryInvestigationStore()
    tx_state = _FakeTransactionState()
    workspace_id = uuid4()
    project_id = uuid4()

    def _mutate_status_externally() -> None:
        for inv in store.investigations.values():
            inv.status = "failed"

    service = _make_service(
        store=store,
        tx_state=tx_state,
        chunks=[
            RetrievedChunk(
                chunk_id=uuid4(),
                document_id=uuid4(),
                document_title="Runbook",
                source_type="runbook",
                content="Content",
                score=0.8,
            )
        ],
        analysis_outcome=AnalysisResult(
            status="completed",
            summary="Done",
            likely_cause="Cause",
            confidence_label="medium",
            recommendations=(
                RecommendationOutput(
                    action_type="other",
                    description="Check logs",
                    priority="low",
                ),
            ),
        ),
        on_analyze=_mutate_status_externally,
    )

    created = await service.create_investigation(
        workspace_id=workspace_id,
        project_id=project_id,
        subject_type="incident",
        subject_id=uuid4(),
        snapshot=_sample_snapshot(),
    )

    with pytest.raises(ConflictError, match="no longer running"):
        await service.run_investigation(
            workspace_id=workspace_id,
            project_id=project_id,
            investigation_id=created.id,
        )

    assert store.evidence == []
    assert store.recommendations == []


def test_is_active_subject_conflict_detects_unique_index_and_pgcode() -> None:
    class _Orig:
        pgcode = "23505"

    err_by_name = IntegrityError(
        "INSERT",
        {},
        Exception(
            'duplicate key value violates unique constraint "uq_investigations_active_subject"'
        ),
    )
    err_by_code = IntegrityError("INSERT", {}, _Orig())

    assert _is_active_subject_conflict(err_by_name) is True
    assert _is_active_subject_conflict(err_by_code) is True
