import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.schemas import AnalysisResult
from app.core.constants import INVESTIGATION_STATUS_FAILED, SUBJECT_TYPES
from app.core.exceptions import ConflictError, NotFoundError
from app.evidence.collector import EvidenceDraft
from app.investigations.models import Evidence, Investigation, Recommendation
from app.investigations.repository import InvestigationRepository
from app.knowledge.retriever import IncidentSnapshot, RetrievedChunk

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class InvestigationDetails:
    """Investigation record paired with its persisted evidence and recommendations."""

    investigation: Investigation
    evidence: tuple[Evidence, ...]
    recommendations: tuple[Recommendation, ...]


class KnowledgeRetrieverProtocol(Protocol):
    async def retrieve(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        snapshot: IncidentSnapshot,
    ) -> list[RetrievedChunk]: ...


class EvidenceCollectorProtocol(Protocol):
    async def collect_issue_evidence(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        snapshot: IncidentSnapshot,
    ) -> list[EvidenceDraft]: ...


class AnalysisServiceProtocol(Protocol):
    async def analyze(
        self,
        *,
        snapshot: IncidentSnapshot,
        evidence_drafts: list[EvidenceDraft],
        retrieved_chunks: list[RetrievedChunk],
    ) -> AnalysisResult: ...


class InvestigationService:
    """Orchestrates investigation creation and execution without holding DB locks across I/O."""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        retriever: KnowledgeRetrieverProtocol,
        evidence_collector: EvidenceCollectorProtocol,
        analysis_service: AnalysisServiceProtocol,
        repository_factory: Callable[
            [AsyncSession], InvestigationRepository
        ] = InvestigationRepository,
    ) -> None:
        self._session_factory = session_factory
        self._retriever = retriever
        self._evidence_collector = evidence_collector
        self._analysis_service = analysis_service
        self._repository_factory = repository_factory

    async def create_investigation(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        subject_type: str,
        subject_id: UUID,
        snapshot: IncidentSnapshot,
    ) -> Investigation:
        """Create a pending investigation with its subject snapshot."""
        if subject_type not in SUBJECT_TYPES:
            raise ValueError(f"Unsupported subject_type: {subject_type}")

        snapshot_payload = snapshot.model_dump(mode="json")
        async with self._session_factory() as session:
            async with session.begin():
                repo = self._repository_factory(session)
                return await repo.create_pending(
                    workspace_id=workspace_id,
                    project_id=project_id,
                    subject_type=subject_type,
                    subject_id=subject_id,
                    subject_snapshot=snapshot_payload,
                )

    async def get_latest_investigation(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        subject_type: str,
        subject_id: UUID,
    ) -> InvestigationDetails | None:
        """Fetch the latest investigation for a subject along with evidence and recommendations."""
        if subject_type not in SUBJECT_TYPES:
            raise ValueError(f"Unsupported subject_type: {subject_type}")

        async with self._session_factory() as session:
            repo = self._repository_factory(session)
            investigation = await repo.get_latest_by_subject(
                workspace_id=workspace_id,
                project_id=project_id,
                subject_type=subject_type,
                subject_id=subject_id,
            )
            if investigation is None:
                return None

            evidence = await repo.list_evidence_for_investigation(
                workspace_id=workspace_id,
                project_id=project_id,
                investigation_id=investigation.id,
            )
            recommendations = await repo.list_recommendations_for_investigation(
                workspace_id=workspace_id,
                project_id=project_id,
                investigation_id=investigation.id,
            )
            return InvestigationDetails(
                investigation=investigation,
                evidence=tuple(evidence),
                recommendations=tuple(recommendations),
            )

    async def list_pending_targets(
        self,
        *,
        limit: int,
    ) -> list[tuple[UUID, UUID, UUID]]:
        """List (workspace_id, project_id, investigation_id) for pending investigations."""
        async with self._session_factory() as session:
            repo = self._repository_factory(session)
            return await repo.list_pending_ids(limit=limit)

    async def recover_stale_running(
        self,
        *,
        stale_after_seconds: float,
    ) -> int:
        """Mark investigations stuck in running past stale_after_seconds as failed."""
        if stale_after_seconds <= 0:
            raise ValueError("stale_after_seconds must be positive")
        now = datetime.now(UTC)
        stale_before = now - timedelta(seconds=stale_after_seconds)
        async with self._session_factory() as session:
            async with session.begin():
                repo = self._repository_factory(session)
                return await repo.fail_stale_running(
                    stale_before=stale_before,
                    completed_at=now,
                    error_message="Investigation timed out or was interrupted while running",
                )

    async def run_investigation(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
    ) -> Investigation:
        """Claim a pending investigation, gather evidence, analyze, and persist results."""
        started_at = datetime.now(UTC)
        async with self._session_factory() as session:
            async with session.begin():
                repo = self._repository_factory(session)
                claimed = await repo.claim_pending_for_run(
                    workspace_id=workspace_id,
                    project_id=project_id,
                    investigation_id=investigation_id,
                    started_at=started_at,
                )
                if claimed is None:
                    existing = await repo.get_by_id(
                        workspace_id=workspace_id,
                        project_id=project_id,
                        investigation_id=investigation_id,
                    )
                    if existing is None:
                        raise NotFoundError(f"Investigation {investigation_id} was not found")
                    raise ConflictError(
                        f"Investigation {investigation_id} cannot be run "
                        f"from status {existing.status!r}"
                    )

        # No database transaction is held during HTTP, embedding, or LLM calls.
        try:
            snapshot = IncidentSnapshot.model_validate(claimed.subject_snapshot)
            retrieved_chunks = await self._retriever.retrieve(
                workspace_id=workspace_id,
                project_id=project_id,
                snapshot=snapshot,
            )
            evidence_drafts = await self._evidence_collector.collect_issue_evidence(
                workspace_id=workspace_id,
                project_id=project_id,
                snapshot=snapshot,
            )
            analysis_result = await self._analysis_service.analyze(
                snapshot=snapshot,
                evidence_drafts=evidence_drafts,
                retrieved_chunks=retrieved_chunks,
            )
        except Exception as exc:
            logger.exception(
                "Unexpected failure during investigation run (investigation_id=%s)",
                investigation_id,
            )
            analysis_result = AnalysisResult(
                status=INVESTIGATION_STATUS_FAILED,
                error_message=f"Investigation failed unexpectedly: {type(exc).__name__}",
            )

        completed_at = datetime.now(UTC)
        async with self._session_factory() as session:
            async with session.begin():
                repo = self._repository_factory(session)
                saved = await repo.save_result_if_running(
                    workspace_id=workspace_id,
                    project_id=project_id,
                    investigation_id=investigation_id,
                    result=analysis_result,
                    completed_at=completed_at,
                )
                if saved is None:
                    raise ConflictError(
                        f"Investigation {investigation_id} is no longer running; result not saved"
                    )
                return saved
