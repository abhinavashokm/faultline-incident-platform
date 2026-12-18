"""Read-only smoke-check script for knowledge retrieval in the Investigation service."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

SERVICE_ROOT = Path(__file__).resolve().parent.parent
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.core.config import Settings  # noqa: E402
from app.core.constants import (  # noqa: E402
    RETRIEVAL_SOURCE_RESOLVED_INCIDENT,
    RETRIEVAL_SOURCE_RUNBOOK,
)
from app.core.db import create_engine, create_session_factory  # noqa: E402
from app.core.logging import setup_logging  # noqa: E402
from app.investigations.models import KnowledgeChunk, KnowledgeDocument  # noqa: E402
from app.knowledge.embedder import Embedder, create_embedder  # noqa: E402
from app.knowledge.repository import KnowledgeRepository, RetrievedChunk  # noqa: E402
from app.knowledge.retriever import (  # noqa: E402
    IncidentIssueSnapshot,
    IncidentSnapshot,
    build_query_text,
)

logger = logging.getLogger(__name__)

MIN_SIMILARITY_SMOKE_CHECK = 0.0
CHUNK_PREVIEW_CHARS = 80


@dataclass(frozen=True, slots=True)
class DocumentSummary:
    """Read-only summary of a stored knowledge document and its chunk count."""

    title: str
    source_type: str
    status: str
    chunk_count: int


@dataclass(frozen=True, slots=True)
class RetrievalSample:
    """Named incident snapshot sample for smoke-checking retrieval."""

    label: str
    snapshot: IncidentSnapshot


def build_smoke_samples() -> tuple[RetrievalSample, ...]:
    """Return 3 sample snapshots: runbook match, resolved incident match, and unrelated control."""
    return (
        RetrievalSample(
            label="runbook_match",
            snapshot=IncidentSnapshot(
                title="PostgreSQL connection pool exhausted",
                description=(
                    "Services report TimeoutError acquiring a PostgreSQL connection; "
                    "QueuePool limit reached and idle in transaction sessions growing."
                ),
                issues=[
                    IncidentIssueSnapshot(
                        issue_id=UUID(int=1),
                        issue_title="sqlalchemy.exc.TimeoutError: QueuePool limit reached",
                        error_type="TimeoutError",
                    )
                ],
            ),
        ),
        RetrievalSample(
            label="resolved_incident_match",
            snapshot=IncidentSnapshot(
                title="Checkout API 500s after v2.18.0 release",
                description=(
                    "HTTP 500 errors spiked on POST /api/v1/checkout after deploying "
                    "checkout-api:v2.18.0 due to missing currency_code."
                ),
                issues=[
                    IncidentIssueSnapshot(
                        issue_id=UUID(int=2),
                        issue_title="KeyError: 'currency_code' in payment serializer",
                        error_type="KeyError",
                    )
                ],
            ),
        ),
        RetrievalSample(
            label="unrelated_control",
            snapshot=IncidentSnapshot(
                title="Office coffee machine is broken",
                description=(
                    "The espresso maker on the third floor is leaking water and needs descaling."
                ),
            ),
        ),
    )


async def fetch_document_summaries(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    project_id: UUID,
) -> list[DocumentSummary]:
    """Fetch read-only document metadata and chunk counts for a workspace and project."""
    stmt = (
        select(
            KnowledgeDocument.title,
            KnowledgeDocument.source_type,
            KnowledgeDocument.status,
            func.count(KnowledgeChunk.id).label("chunk_count"),
        )
        .outerjoin(
            KnowledgeChunk,
            (KnowledgeChunk.workspace_id == KnowledgeDocument.workspace_id)
            & (KnowledgeChunk.document_id == KnowledgeDocument.id),
        )
        .where(
            KnowledgeDocument.workspace_id == workspace_id,
            KnowledgeDocument.project_id == project_id,
        )
        .group_by(
            KnowledgeDocument.id,
            KnowledgeDocument.title,
            KnowledgeDocument.source_type,
            KnowledgeDocument.status,
        )
        .order_by(KnowledgeDocument.source_type.asc(), KnowledgeDocument.title.asc())
    )
    rows = await session.execute(stmt)
    return [
        DocumentSummary(
            title=title,
            source_type=source_type,
            status=status,
            chunk_count=int(chunk_count),
        )
        for title, source_type, status, chunk_count in rows
    ]


async def run_sample_search(
    *,
    session: AsyncSession,
    embedder: Embedder,
    settings: Settings,
    workspace_id: UUID,
    project_id: UUID,
    sample: RetrievalSample,
) -> tuple[str, list[RetrievedChunk]]:
    """Build query text, embed once, and search runbooks and resolved incidents with min_score=0."""
    query_text = build_query_text(sample.snapshot, max_chars=settings.query_max_chars)
    vectors = await embedder.embed([query_text])
    if len(vectors) != 1:
        raise RuntimeError(f"Expected 1 query embedding, received {len(vectors)}")
    query_vector = vectors[0]

    repo = KnowledgeRepository(session)
    runbook_chunks = await repo.search_similar_chunks(
        workspace_id=workspace_id,
        project_id=project_id,
        query_embedding=query_vector,
        embedding_model=embedder.model,
        source_type=RETRIEVAL_SOURCE_RUNBOOK,
        limit=settings.top_k_runbooks,
        min_score=MIN_SIMILARITY_SMOKE_CHECK,
    )
    incident_chunks = await repo.search_similar_chunks(
        workspace_id=workspace_id,
        project_id=project_id,
        query_embedding=query_vector,
        embedding_model=embedder.model,
        source_type=RETRIEVAL_SOURCE_RESOLVED_INCIDENT,
        limit=settings.top_k_incidents,
        min_score=MIN_SIMILARITY_SMOKE_CHECK,
    )

    combined = sorted(
        [*runbook_chunks, *incident_chunks], key=lambda item: item.score, reverse=True
    )
    return query_text, combined


def _format_chunk_preview(content: str, max_chars: int = CHUNK_PREVIEW_CHARS) -> str:
    return content[:max_chars].replace("\r", " ").replace("\n", " ")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only smoke check for knowledge retrieval in the Investigation service.",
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
    return parser.parse_args(argv)


async def _run_cli(args: argparse.Namespace) -> int:
    settings = Settings()
    setup_logging(settings.log_level)

    engine = create_engine(settings)
    try:
        session_factory = create_session_factory(engine)
        embedder = create_embedder(settings)

        async with session_factory() as session:
            documents = await fetch_document_summaries(
                session,
                workspace_id=args.workspace_id,
                project_id=args.project_id,
            )
            print(
                f"Knowledge documents for workspace={args.workspace_id} "
                f"project={args.project_id} ({len(documents)} found):"
            )
            if not documents:
                print("  (none)")
            for doc in documents:
                print(
                    f"  - title={doc.title!r} | source_type={doc.source_type} "
                    f"| status={doc.status} | chunks={doc.chunk_count}"
                )

            for sample in build_smoke_samples():
                print(f"\nSample [{sample.label}]:")
                query_text, results = await run_sample_search(
                    session=session,
                    embedder=embedder,
                    settings=settings,
                    workspace_id=args.workspace_id,
                    project_id=args.project_id,
                    sample=sample,
                )
                print(f"  query_text: {query_text.replace(chr(10), ' | ')}")
                if not results:
                    print("  (no matching chunks)")
                    continue
                for chunk in results:
                    preview = _format_chunk_preview(chunk.content)
                    print(
                        f"  - source_type={chunk.source_type} | title={chunk.document_title!r} "
                        f"| score={chunk.score:.4f} | preview={preview!r}"
                    )
    finally:
        await engine.dispose()

    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return asyncio.run(_run_cli(args))


if __name__ == "__main__":
    raise SystemExit(main())
