"""Seed sample runbooks and resolved incidents into the knowledge store."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

SERVICE_ROOT = Path(__file__).resolve().parent.parent
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.core.config import Settings  # noqa: E402
from app.core.db import create_engine, create_session_factory  # noqa: E402
from app.core.exceptions import EmbeddingError  # noqa: E402
from app.core.logging import setup_logging  # noqa: E402
from app.knowledge.embedder import create_embedder  # noqa: E402
from app.knowledge.service import KnowledgeIndexerService  # noqa: E402

logger = logging.getLogger(__name__)

DEFAULT_SEED_DIR = SERVICE_ROOT / "seed_data" / "knowledge"
SOURCE_DIR_TO_TYPE: tuple[tuple[str, str], ...] = (
    ("runbooks", "runbook"),
    ("resolved_incidents", "resolved_incident"),
)


@dataclass(frozen=True, slots=True)
class SeedDocument:
    """A markdown knowledge document loaded from disk for seeding."""

    title: str
    source_type: str
    source_uri: str
    content: str


@dataclass(frozen=True, slots=True)
class SeedSummary:
    """Counts of seeded, skipped, and failed documents."""

    indexed: int
    skipped: int
    failed: int

    @property
    def has_failures(self) -> bool:
        return self.failed > 0


def _extract_title(content: str, fallback: str) -> str:
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            title = stripped[2:].strip()
            if title:
                return title
    return fallback


def load_seed_documents(seed_dir: Path = DEFAULT_SEED_DIR) -> list[SeedDocument]:
    """Load markdown knowledge documents from runbooks/ and resolved_incidents/."""
    documents: list[SeedDocument] = []
    for folder_name, source_type in SOURCE_DIR_TO_TYPE:
        folder = seed_dir / folder_name
        if not folder.is_dir():
            continue
        for md_path in sorted(folder.glob("*.md")):
            content = md_path.read_text(encoding="utf-8")
            title = _extract_title(content, fallback=md_path.stem.replace("-", " ").title())
            documents.append(
                SeedDocument(
                    title=title,
                    source_type=source_type,
                    source_uri=f"seed/{folder_name}/{md_path.name}",
                    content=content,
                )
            )
    return documents


async def seed_knowledge(
    *,
    indexer: KnowledgeIndexerService,
    workspace_id: UUID,
    project_id: UUID,
    seed_dir: Path = DEFAULT_SEED_DIR,
) -> SeedSummary:
    """Index all seed markdown documents using KnowledgeIndexerService."""
    documents = load_seed_documents(seed_dir)
    if not documents:
        raise ValueError(f"No seed markdown documents found in {seed_dir}")

    indexed = 0
    skipped = 0
    failed = 0

    for doc in documents:
        try:
            result = await indexer.index_document(
                workspace_id=workspace_id,
                project_id=project_id,
                title=doc.title,
                source_type=doc.source_type,
                source_uri=doc.source_uri,
                content=doc.content,
            )
        except Exception as exc:
            failed += 1
            logger.error(
                "Failed to index seed document %s (source_type=%s): %s",
                doc.source_uri,
                doc.source_type,
                exc,
            )
            if isinstance(exc, EmbeddingError) and exc.fatal:
                logger.error("Aborting seed due to fatal embedding error: %s", exc)
                break
            continue

        if result.skipped:
            skipped += 1
            logger.info("Skipped unchanged seed document %s", doc.source_uri)
        else:
            indexed += 1
            logger.info(
                "Indexed seed document %s (chunks=%d)",
                doc.source_uri,
                result.chunk_count,
            )

    return SeedSummary(indexed=indexed, skipped=skipped, failed=failed)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Seed sample runbooks and resolved incidents into the knowledge base.",
    )
    parser.add_argument(
        "--workspace-id",
        type=UUID,
        required=True,
        help="Target workspace UUID for seeded knowledge documents.",
    )
    parser.add_argument(
        "--project-id",
        type=UUID,
        required=True,
        help="Target project UUID for seeded knowledge documents.",
    )
    parser.add_argument(
        "--seed-dir",
        type=Path,
        default=DEFAULT_SEED_DIR,
        help="Directory containing runbooks/ and resolved_incidents/ markdown files.",
    )
    return parser.parse_args(argv)


async def _run_cli(args: argparse.Namespace) -> int:
    settings = Settings()
    setup_logging(settings.log_level)

    engine = create_engine(settings)
    try:
        session_factory = create_session_factory(engine)
        embedder = create_embedder(settings)
        indexer = KnowledgeIndexerService(
            session_factory=session_factory,
            embedder=embedder,
            chunk_size_tokens=settings.chunk_size_tokens,
            chunk_overlap_tokens=settings.chunk_overlap_tokens,
        )
        summary = await seed_knowledge(
            indexer=indexer,
            workspace_id=args.workspace_id,
            project_id=args.project_id,
            seed_dir=args.seed_dir,
        )
    finally:
        await engine.dispose()

    logger.info(
        "Knowledge seed complete: indexed=%d skipped=%d failed=%d",
        summary.indexed,
        summary.skipped,
        summary.failed,
    )
    return 1 if summary.has_failures else 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return asyncio.run(_run_cli(args))


if __name__ == "__main__":
    raise SystemExit(main())
