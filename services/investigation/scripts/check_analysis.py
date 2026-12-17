"""Manual end-to-end smoke-check script for Investigation analysis (no DB writes)."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from uuid import UUID

SERVICE_ROOT = Path(__file__).resolve().parent.parent
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.analysis.llm_client import LLMClientProtocol, create_llm_client  # noqa: E402
from app.analysis.schemas import ConfidenceLabel, LLMAnalysisOutput  # noqa: E402
from app.analysis.service import InvestigationAnalysisService  # noqa: E402
from app.clients.processing import ProcessingClient  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.core.db import create_engine, create_session_factory  # noqa: E402
from app.core.logging import setup_logging  # noqa: E402
from app.evidence.collector import EvidenceCollector, EvidenceDraft  # noqa: E402
from app.knowledge.embedder import create_embedder  # noqa: E402
from app.knowledge.retriever import (  # noqa: E402
    IncidentIssueSnapshot,
    IncidentSnapshot,
    KnowledgeRetrieverService,
)

logger = logging.getLogger(__name__)


class _ConfidenceRecordingClient(LLMClientProtocol):
    """Forwards calls to the real LLM client while recording raw model confidence."""

    def __init__(self, inner: LLMClientProtocol) -> None:
        self._inner = inner
        self.last_model_confidence: ConfidenceLabel | None = None

    @property
    def model(self) -> str:
        return self._inner.model

    async def analyze(self, *, system_prompt: str, user_prompt: str) -> LLMAnalysisOutput:
        output = await self._inner.analyze(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        self.last_model_confidence = output.confidence
        return output


def build_sample_snapshot(*, issue_id: UUID | None) -> IncidentSnapshot:
    """Build a sample PostgreSQL pool exhaustion incident snapshot."""
    issues = (
        [
            IncidentIssueSnapshot(
                issue_id=issue_id,
                issue_title="sqlalchemy.exc.TimeoutError: QueuePool limit reached",
                error_type="TimeoutError",
            )
        ]
        if issue_id is not None
        else []
    )
    return IncidentSnapshot(
        title="PostgreSQL connection pool exhausted",
        description=(
            "Services report TimeoutError acquiring a PostgreSQL connection; "
            "QueuePool limit reached and idle in transaction sessions are climbing."
        ),
        issues=issues,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Manual end-to-end smoke check for Investigation analysis (read-only).",
    )
    parser.add_argument(
        "--workspace-id",
        type=UUID,
        required=True,
        help="Target workspace UUID.",
    )
    parser.add_argument(
        "--project-id",
        type=UUID,
        required=True,
        help="Target project UUID.",
    )
    parser.add_argument(
        "--issue-id",
        type=UUID,
        default=None,
        help="Optional Processing issue UUID to collect live evidence for.",
    )
    return parser.parse_args(argv)


async def _run_cli(args: argparse.Namespace) -> int:
    settings = Settings()
    setup_logging(settings.log_level)

    snapshot = build_sample_snapshot(issue_id=args.issue_id)
    engine = create_engine(settings)

    try:
        session_factory = create_session_factory(engine)
        embedder = create_embedder(settings)
        retriever = KnowledgeRetrieverService(
            session_factory=session_factory,
            embedder=embedder,
            top_k_runbooks=settings.top_k_runbooks,
            top_k_incidents=settings.top_k_incidents,
            min_score=settings.min_score,
            query_max_chars=settings.query_max_chars,
        )

        retrieved_chunks = await retriever.retrieve(
            workspace_id=args.workspace_id,
            project_id=args.project_id,
            snapshot=snapshot,
        )

        evidence_drafts: list[EvidenceDraft] = []
        if args.issue_id is not None:
            processing_client = ProcessingClient(
                base_url=settings.processing_url,
                service_token=settings.processing_internal_service_secret,
                timeout_seconds=settings.evidence_http_timeout_seconds,
                retries=settings.evidence_http_retries,
            )
            collector = EvidenceCollector(
                processing_client=processing_client,
                max_issues=settings.evidence_max_issues,
            )
            evidence_drafts = await collector.collect_issue_evidence(
                workspace_id=args.workspace_id,
                project_id=args.project_id,
                snapshot=snapshot,
            )

        real_llm_client = create_llm_client(settings)
        recording_client = _ConfidenceRecordingClient(real_llm_client)
        analysis_service = InvestigationAnalysisService(
            llm_client=recording_client,
            strong_match_threshold=settings.confidence_strong_threshold,
        )

        result = await analysis_service.analyze(
            snapshot=snapshot,
            evidence_drafts=evidence_drafts,
            retrieved_chunks=retrieved_chunks,
        )
    finally:
        await engine.dispose()

    print(f"Evidence ({len(result.evidence_items)} items):")
    if not result.evidence_items:
        print("  (none)")
    for item in result.evidence_items:
        eid = item.evidence_id or "-"
        if item.kind == "retrieved_chunk" and item.chunk is not None:
            print(
                f"  - {eid} | type={item.chunk.source_type} "
                f"| score={item.chunk.score:.4f} | cited={item.cited_by_llm} "
                f"| title={item.chunk.document_title!r}"
            )
        elif item.draft is not None:
            print(
                f"  - {eid} | type={item.draft.source_type} "
                f"| status={item.draft.collection_status} | cited={item.cited_by_llm} "
                f"| ref={item.draft.source_reference}"
            )

    print(f"\nFinal status: {result.status}")
    print(f"Model: {result.model_name or '(skipped)'}")
    print(
        "Model confidence (before cap): "
        f"{recording_client.last_model_confidence or '(unavailable)'}"
    )
    print(f"Final confidence: {result.confidence_label or '(none)'}")
    print(f"Summary: {result.summary or '(none)'}")
    print(f"Likely cause: {result.likely_cause or '(none)'}")
    print(f"Citations: {', '.join(result.cited_evidence) if result.cited_evidence else '(none)'}")

    print(f"\nRecommendations ({len(result.recommendations)}):")
    if not result.recommendations:
        print("  (none)")
    for idx, rec in enumerate(result.recommendations, start=1):
        print(f"  {idx}. [{rec.priority}] ({rec.action_type}) {rec.description}")
        if rec.rationale:
            print(f"     rationale: {rec.rationale}")

    if result.error_message:
        print(f"\nError reason: {result.error_message}")

    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return asyncio.run(_run_cli(args))


if __name__ == "__main__":
    raise SystemExit(main())
