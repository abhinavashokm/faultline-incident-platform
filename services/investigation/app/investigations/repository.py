from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.schemas import AnalysisResult, AnalyzedEvidenceItem
from app.core.constants import (
    EVIDENCE_COLLECTION_STATUS_COLLECTED,
    RECOMMENDATION_STATUSES,
)
from app.core.exceptions import ConflictError
from app.investigations.models import Evidence, Investigation, Recommendation


def _to_relevance_decimal(score: float | None) -> Decimal | None:
    if score is None:
        return None
    clamped = max(0.0, min(1.0, score))
    return Decimal(f"{clamped:.4f}")


def _build_evidence_row(
    *,
    workspace_id: UUID,
    project_id: UUID,
    investigation_id: UUID,
    item: AnalyzedEvidenceItem,
) -> Evidence | None:
    if item.kind == "live_evidence" and item.draft is not None:
        draft = item.draft
        return Evidence(
            id=uuid4(),
            workspace_id=workspace_id,
            project_id=project_id,
            investigation_id=investigation_id,
            source_type=draft.source_type,
            source_record_id=draft.source_record_id,
            source_reference=draft.source_reference,
            collection_status=draft.collection_status,
            evidence_summary=draft.evidence_summary,
            relevance_score=draft.relevance_score,
            cited_by_llm=item.cited_by_llm,
            evidence_metadata=draft.metadata,
        )

    if item.kind == "retrieved_chunk" and item.chunk is not None:
        chunk = item.chunk
        return Evidence(
            id=uuid4(),
            workspace_id=workspace_id,
            project_id=project_id,
            investigation_id=investigation_id,
            source_type="knowledge_chunk",
            source_record_id=chunk.chunk_id,
            source_reference=f"knowledge:{chunk.source_type}:{chunk.document_id}",
            collection_status=EVIDENCE_COLLECTION_STATUS_COLLECTED,
            evidence_summary=chunk.content,
            relevance_score=_to_relevance_decimal(chunk.score),
            cited_by_llm=item.cited_by_llm,
            evidence_metadata={
                "document_id": str(chunk.document_id),
                "document_title": chunk.document_title,
                "knowledge_source_type": chunk.source_type,
            },
        )

    return None


def _is_active_subject_conflict(exc: IntegrityError) -> bool:
    message = str(exc)
    if "uq_investigations_active_subject" in message:
        return True
    orig = getattr(exc, "orig", None)
    pgcode = getattr(orig, "pgcode", None) or getattr(orig, "sqlstate", None)
    return pgcode == "23505"


class InvestigationRepository:
    """Database queries and writes for investigations. Never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
    ) -> Investigation | None:
        """Fetch an investigation scoped by workspace_id and project_id."""
        stmt = select(Investigation).where(
            Investigation.workspace_id == workspace_id,
            Investigation.project_id == project_id,
            Investigation.id == investigation_id,
        )
        return await self._session.scalar(stmt)

    async def get_latest_by_subject(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        subject_type: str,
        subject_id: UUID,
    ) -> Investigation | None:
        """Fetch the most recent investigation for a subject scoped by workspace and project."""
        stmt = (
            select(Investigation)
            .where(
                Investigation.workspace_id == workspace_id,
                Investigation.project_id == project_id,
                Investigation.subject_type == subject_type,
                Investigation.subject_id == subject_id,
            )
            .order_by(Investigation.created_at.desc())
            .limit(1)
        )
        return await self._session.scalar(stmt)

    async def list_evidence_for_investigation(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
    ) -> list[Evidence]:
        """List evidence rows for an investigation scoped by workspace and project."""
        stmt = (
            select(Evidence)
            .where(
                Evidence.workspace_id == workspace_id,
                Evidence.project_id == project_id,
                Evidence.investigation_id == investigation_id,
            )
            .order_by(Evidence.collected_at.asc())
        )
        return list((await self._session.scalars(stmt)).all())

    async def list_recommendations_for_investigation(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
    ) -> list[Recommendation]:
        """List recommendation rows for an investigation scoped by workspace and project."""
        stmt = (
            select(Recommendation)
            .where(
                Recommendation.workspace_id == workspace_id,
                Recommendation.project_id == project_id,
                Recommendation.investigation_id == investigation_id,
            )
            .order_by(Recommendation.created_at.asc())
        )
        return list((await self._session.scalars(stmt)).all())

    async def list_pending_ids(
        self,
        *,
        limit: int,
    ) -> list[tuple[UUID, UUID, UUID]]:
        """List (workspace_id, project_id, investigation_id) for oldest pending investigations."""
        if limit <= 0:
            return []
        stmt = (
            select(
                Investigation.workspace_id,
                Investigation.project_id,
                Investigation.id,
            )
            .where(Investigation.status == "pending")
            .order_by(Investigation.created_at.asc())
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(row[0], row[1], row[2]) for row in rows]

    async def fail_stale_running(
        self,
        *,
        stale_before: datetime,
        completed_at: datetime,
        error_message: str,
    ) -> int:
        """Mark stale running investigations as failed and return the number updated."""
        stmt = (
            update(Investigation)
            .where(
                Investigation.status == "running",
                Investigation.started_at.is_not(None),
                Investigation.started_at < stale_before,
            )
            .values(
                status="failed",
                completed_at=completed_at,
                error_message=error_message,
            )
            .returning(Investigation.id)
        )
        updated_ids = list((await self._session.scalars(stmt)).all())
        return len(updated_ids)

    async def create_pending(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        subject_type: str,
        subject_id: UUID,
        subject_snapshot: dict[str, object],
    ) -> Investigation:
        """Insert a pending investigation, enforcing one active investigation per subject."""
        investigation = Investigation(
            id=uuid4(),
            workspace_id=workspace_id,
            project_id=project_id,
            subject_type=subject_type,
            subject_id=subject_id,
            subject_snapshot=subject_snapshot,
            status="pending",
        )
        self._session.add(investigation)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            if _is_active_subject_conflict(exc):
                raise ConflictError(
                    "An active investigation already exists for this subject"
                ) from exc
            raise
        return investigation

    async def claim_pending_for_run(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
        started_at: datetime,
    ) -> Investigation | None:
        """Atomically transition a pending investigation to running."""
        stmt = (
            update(Investigation)
            .where(
                Investigation.workspace_id == workspace_id,
                Investigation.project_id == project_id,
                Investigation.id == investigation_id,
                Investigation.status == "pending",
            )
            .values(status="running", started_at=started_at)
            .returning(Investigation)
        )
        return await self._session.scalar(stmt)

    async def save_result_if_running(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
        result: AnalysisResult,
        completed_at: datetime,
    ) -> Investigation | None:
        """Persist final investigation state, evidence, and recommendations if still running."""
        stmt = (
            update(Investigation)
            .where(
                Investigation.workspace_id == workspace_id,
                Investigation.project_id == project_id,
                Investigation.id == investigation_id,
                Investigation.status == "running",
            )
            .values(
                status=result.status,
                summary=result.summary,
                likely_cause=result.likely_cause,
                confidence_label=result.confidence_label,
                model_name=result.model_name,
                completed_at=completed_at,
                error_message=result.error_message,
            )
            .returning(Investigation)
        )
        updated = await self._session.scalar(stmt)
        if updated is None:
            return None

        rows_to_add: list[Evidence | Recommendation] = []
        for item in result.evidence_items:
            evidence_row = _build_evidence_row(
                workspace_id=workspace_id,
                project_id=project_id,
                investigation_id=investigation_id,
                item=item,
            )
            if evidence_row is not None:
                rows_to_add.append(evidence_row)

        default_rec_status = RECOMMENDATION_STATUSES[0]
        for rec in result.recommendations:
            rows_to_add.append(
                Recommendation(
                    id=uuid4(),
                    workspace_id=workspace_id,
                    project_id=project_id,
                    investigation_id=investigation_id,
                    action_type=rec.action_type,
                    description=rec.description,
                    rationale=rec.rationale,
                    priority=rec.priority,
                    status=default_rec_status,
                )
            )

        if rows_to_add:
            self._session.add_all(rows_to_add)
            await self._session.flush()

        return updated
