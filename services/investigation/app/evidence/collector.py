import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from app.clients.processing import ProcessingClientProtocol, ProcessingIssueDetail
from app.core.constants import (
    DEFAULT_EVIDENCE_CONCURRENCY_LIMIT,
    DEFAULT_EVIDENCE_MAX_ISSUES,
    EVIDENCE_COLLECTION_STATUS_COLLECTED,
    EVIDENCE_COLLECTION_STATUS_EMPTY,
    EVIDENCE_COLLECTION_STATUS_UNAVAILABLE,
    EVIDENCE_SOURCE_TYPE_ISSUE,
    MAX_EVIDENCE_SUMMARY_CHARS,
    MAX_EVIDENCE_TEXT_FIELD_CHARS,
)
from app.knowledge.retriever import IncidentSnapshot

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class EvidenceDraft:
    """In-memory evidence draft matching the investigation.evidence columns."""

    source_type: str
    source_record_id: UUID | None
    source_reference: str | None
    collection_status: str
    evidence_summary: str | None
    relevance_score: Decimal | None
    metadata: dict[str, object] | None


def _truncate_text(value: str | None, max_chars: int = MAX_EVIDENCE_TEXT_FIELD_CHARS) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    return cleaned[:max_chars]


def _format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def build_issue_evidence_summary(issue: ProcessingIssueDetail) -> str:
    """Build a plain-text summary from live issue fields without formatting tricks."""
    parts: list[str] = []
    for text_value in (
        _truncate_text(issue.title),
        _truncate_text(issue.exception_type),
        _truncate_text(issue.culprit),
        _truncate_text(issue.level),
        _truncate_text(issue.status),
    ):
        if text_value is not None:
            parts.append(text_value)

    parts.append(str(issue.occurrence_count))
    parts.append(str(issue.affected_users_count))

    for release_value in (
        _truncate_text(issue.first_release),
        _truncate_text(issue.last_release),
    ):
        if release_value is not None:
            parts.append(release_value)

    parts.append(_format_utc(issue.first_seen))
    parts.append(_format_utc(issue.last_seen))

    return "\n".join(parts)[:MAX_EVIDENCE_SUMMARY_CHARS]


class EvidenceCollector:
    """Collects live issue evidence from Processing for an incident snapshot."""

    def __init__(
        self,
        *,
        processing_client: ProcessingClientProtocol,
        max_issues: int = DEFAULT_EVIDENCE_MAX_ISSUES,
        concurrency_limit: int = DEFAULT_EVIDENCE_CONCURRENCY_LIMIT,
    ) -> None:
        if max_issues < 0:
            raise ValueError("max_issues must be non-negative")
        if concurrency_limit <= 0:
            raise ValueError("concurrency_limit must be positive")

        self._processing_client = processing_client
        self._max_issues = max_issues
        self._concurrency_limit = concurrency_limit

    async def collect_issue_evidence(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        snapshot: IncidentSnapshot,
    ) -> list[EvidenceDraft]:
        """Fetch live details for up to max_issues linked issues concurrently."""
        if self._max_issues == 0 or not snapshot.issues:
            return []

        selected_issues = snapshot.issues[: self._max_issues]
        semaphore = asyncio.Semaphore(self._concurrency_limit)

        async def _collect_one(issue_id: UUID) -> EvidenceDraft:
            source_ref = f"processing:/internal/issues/{issue_id}"
            async with semaphore:
                try:
                    result = await self._processing_client.get_issue(
                        workspace_id=workspace_id,
                        project_id=project_id,
                        issue_id=issue_id,
                    )
                except Exception as exc:
                    logger.warning(
                        "Unexpected error collecting issue evidence (issue_id=%s, error=%s)",
                        issue_id,
                        type(exc).__name__,
                    )
                    return EvidenceDraft(
                        source_type=EVIDENCE_SOURCE_TYPE_ISSUE,
                        source_record_id=issue_id,
                        source_reference=source_ref,
                        collection_status=EVIDENCE_COLLECTION_STATUS_UNAVAILABLE,
                        evidence_summary=f"Issue lookup failed: {type(exc).__name__}",
                        relevance_score=None,
                        metadata={"issue_id": str(issue_id)},
                    )

            if result.status == "success" and result.issue is not None:
                issue = result.issue
                return EvidenceDraft(
                    source_type=EVIDENCE_SOURCE_TYPE_ISSUE,
                    source_record_id=issue_id,
                    source_reference=source_ref,
                    collection_status=EVIDENCE_COLLECTION_STATUS_COLLECTED,
                    evidence_summary=build_issue_evidence_summary(issue),
                    relevance_score=None,
                    metadata={
                        "issue_id": str(issue.id),
                        "status": issue.status,
                        "level": issue.level,
                        "occurrence_count": issue.occurrence_count,
                        "affected_users_count": issue.affected_users_count,
                    },
                )

            if result.status == "not_found":
                return EvidenceDraft(
                    source_type=EVIDENCE_SOURCE_TYPE_ISSUE,
                    source_record_id=issue_id,
                    source_reference=source_ref,
                    collection_status=EVIDENCE_COLLECTION_STATUS_EMPTY,
                    evidence_summary="Issue was not found in Processing.",
                    relevance_score=None,
                    metadata={"issue_id": str(issue_id)},
                )

            reason = _truncate_text(result.reason, MAX_EVIDENCE_SUMMARY_CHARS) or (
                "Processing service unavailable"
            )
            return EvidenceDraft(
                source_type=EVIDENCE_SOURCE_TYPE_ISSUE,
                source_record_id=issue_id,
                source_reference=source_ref,
                collection_status=EVIDENCE_COLLECTION_STATUS_UNAVAILABLE,
                evidence_summary=reason,
                relevance_score=None,
                metadata={"issue_id": str(issue_id)},
            )

        return list(
            await asyncio.gather(*(_collect_one(item.issue_id) for item in selected_issues))
        )
