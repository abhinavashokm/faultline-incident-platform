import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.constants import (
    DEFAULT_CHUNK_OVERLAP_TOKENS,
    DEFAULT_CHUNK_SIZE_TOKENS,
    INCIDENT_SOLUTION_URI_PREFIX,
    KNOWLEDGE_SOURCE_TYPES,
    MAX_DOCUMENT_TITLE_LENGTH,
    RETRIEVAL_SOURCE_RESOLVED_INCIDENT,
    RETRIEVAL_SOURCE_RUNBOOK,
    RUNBOOK_URI_PREFIX,
)
from app.core.exceptions import EmbeddingError
from app.investigations.models import KnowledgeChunk
from app.knowledge.chunker import chunk_text
from app.knowledge.embedder import Embedder
from app.knowledge.repository import KnowledgeRepository
from app.knowledge.retriever import IncidentIssueSnapshot

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class IndexResult:
    """Outcome of indexing a knowledge document."""

    document_id: UUID
    status: str
    chunk_count: int
    skipped: bool


@dataclass(frozen=True, slots=True)
class ResolvedIncidentSolution:
    """Persisted solution for a resolved incident in the AI knowledge base."""

    document_id: UUID
    incident_id: UUID
    status: str
    root_cause: str | None
    solution: str
    updated_at: datetime
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RunbookSummary:
    """Summary metadata for a project runbook in the AI knowledge base."""

    document_id: UUID
    project_id: UUID
    title: str
    source_uri: str | None
    status: str
    updated_at: datetime
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RunbookDetail:
    """Full runbook document including raw markdown content."""

    document_id: UUID
    project_id: UUID
    title: str
    source_uri: str | None
    status: str
    content: str
    updated_at: datetime
    created_at: datetime


def format_resolved_incident_markdown(
    *,
    title: str,
    description: str | None,
    issues: list[IncidentIssueSnapshot],
    root_cause: str | None,
    solution: str,
) -> str:
    """Format a resolved incident and its solution into markdown for RAG indexing."""
    sections: list[str] = [f"# {title.strip()}"]

    symptom_lines: list[str] = []
    if description and description.strip():
        symptom_lines.append(description.strip())
    for issue in issues:
        issue_parts = [p.strip() for p in (issue.error_type, issue.issue_title) if p and p.strip()]
        if issue_parts:
            symptom_lines.append(f"- {' — '.join(issue_parts)}")
    if symptom_lines:
        sections.append("## Symptoms\n" + "\n".join(symptom_lines))

    if root_cause and root_cause.strip():
        sections.append(f"## Root Cause\n{root_cause.strip()}")

    sections.append(f"## Fix\n{solution.strip()}")
    return "\n\n".join(sections)


def compute_content_hash(
    content: str,
    *,
    embedding_model: str,
    chunk_size_tokens: int,
    chunk_overlap_tokens: int,
) -> str:
    """Compute a deterministic SHA-256 hex digest for content and indexing config."""
    hasher = hashlib.sha256()
    for part in (
        embedding_model,
        str(chunk_size_tokens),
        str(chunk_overlap_tokens),
        content,
    ):
        encoded = part.encode("utf-8")
        hasher.update(f"{len(encoded)}:".encode("ascii"))
        hasher.update(encoded)
    return hasher.hexdigest()


class KnowledgeIndexerService:
    """Coordinates chunking, embedding, and transactional persistence for knowledge docs."""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        embedder: Embedder,
        chunk_size_tokens: int = DEFAULT_CHUNK_SIZE_TOKENS,
        chunk_overlap_tokens: int = DEFAULT_CHUNK_OVERLAP_TOKENS,
        repository_factory: Callable[[AsyncSession], KnowledgeRepository] = KnowledgeRepository,
    ) -> None:
        self._session_factory = session_factory
        self._embedder = embedder
        self._chunk_size_tokens = chunk_size_tokens
        self._chunk_overlap_tokens = chunk_overlap_tokens
        self._repository_factory = repository_factory

    async def _mark_failed(self, workspace_id: UUID, document_id: UUID) -> None:
        async with self._session_factory() as session:
            async with session.begin():
                repo = self._repository_factory(session)
                await repo.set_document_status(
                    workspace_id=workspace_id,
                    document_id=document_id,
                    status="failed",
                )

    async def index_document(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID | None,
        title: str,
        source_type: str,
        source_uri: str | None,
        content: str,
        metadata: dict[str, object] | None = None,
    ) -> IndexResult:
        """Chunk, embed, and persist a knowledge document idempotently."""
        if source_type not in KNOWLEDGE_SOURCE_TYPES:
            raise ValueError(f"Unsupported knowledge source_type: {source_type}")

        content_hash = compute_content_hash(
            content,
            embedding_model=self._embedder.model,
            chunk_size_tokens=self._chunk_size_tokens,
            chunk_overlap_tokens=self._chunk_overlap_tokens,
        )

        async with self._session_factory() as session:
            async with session.begin():
                repo = self._repository_factory(session)
                if source_uri is not None:
                    existing = await repo.get_document_by_source(
                        workspace_id=workspace_id,
                        project_id=project_id,
                        source_type=source_type,
                        source_uri=source_uri,
                    )
                    if (
                        existing is not None
                        and existing.status == "ready"
                        and existing.content_hash == content_hash
                    ):
                        logger.info(
                            "Skipping unchanged knowledge document %s (source_type=%s)",
                            existing.id,
                            source_type,
                        )
                        return IndexResult(
                            document_id=existing.id,
                            status=existing.status,
                            chunk_count=0,
                            skipped=True,
                        )

                document = await repo.upsert_pending_document(
                    workspace_id=workspace_id,
                    project_id=project_id,
                    title=title,
                    source_type=source_type,
                    source_uri=source_uri,
                    content_hash=content_hash,
                )
                document_id = document.id
                doc_workspace_id = document.workspace_id
                doc_project_id = document.project_id

        chunks = chunk_text(
            content,
            chunk_size_tokens=self._chunk_size_tokens,
            overlap_tokens=self._chunk_overlap_tokens,
        )

        try:
            vectors = await self._embedder.embed(chunks)
        except EmbeddingError:
            logger.exception(
                "Embedding failed for knowledge document %s (workspace_id=%s)",
                document_id,
                doc_workspace_id,
            )
            await self._mark_failed(doc_workspace_id, document_id)
            raise

        chunk_models = [
            KnowledgeChunk(
                workspace_id=doc_workspace_id,
                project_id=doc_project_id,
                document_id=document_id,
                chunk_index=idx,
                content=chunk_content,
                embedding_model=self._embedder.model,
                embedding=vector,
                chunk_metadata=metadata if idx == 0 else None,
            )
            for idx, (chunk_content, vector) in enumerate(zip(chunks, vectors, strict=True))
        ]

        async with self._session_factory() as session:
            async with session.begin():
                repo = self._repository_factory(session)
                await repo.replace_document_chunks(
                    workspace_id=doc_workspace_id,
                    document_id=document_id,
                    chunks=chunk_models,
                )
                await repo.set_document_status(
                    workspace_id=doc_workspace_id,
                    document_id=document_id,
                    status="ready",
                )

        logger.info(
            "Indexed knowledge document %s with %d chunks",
            document_id,
            len(chunk_models),
        )
        return IndexResult(
            document_id=document_id,
            status="ready",
            chunk_count=len(chunk_models),
            skipped=False,
        )

    async def get_resolved_incident_solution(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        incident_id: UUID,
    ) -> ResolvedIncidentSolution | None:
        """Fetch a previously indexed solution for a resolved incident, if present."""
        source_uri = f"{INCIDENT_SOLUTION_URI_PREFIX}{incident_id}"
        async with self._session_factory() as session:
            repo = self._repository_factory(session)
            document = await repo.get_document_by_source(
                workspace_id=workspace_id,
                project_id=project_id,
                source_type=RETRIEVAL_SOURCE_RESOLVED_INCIDENT,
                source_uri=source_uri,
            )
            if document is None:
                return None
            first_chunk = await repo.get_first_document_chunk(
                workspace_id=workspace_id,
                document_id=document.id,
            )

        metadata = first_chunk.chunk_metadata if first_chunk and first_chunk.chunk_metadata else {}
        raw_root_cause = metadata.get("root_cause")
        root_cause = str(raw_root_cause) if isinstance(raw_root_cause, str) else None
        raw_solution = metadata.get("solution")
        if isinstance(raw_solution, str) and raw_solution.strip():
            solution_text = raw_solution
        elif first_chunk is not None:
            solution_text = first_chunk.content
        else:
            solution_text = ""

        return ResolvedIncidentSolution(
            document_id=document.id,
            incident_id=incident_id,
            status=document.status,
            root_cause=root_cause,
            solution=solution_text,
            updated_at=document.updated_at,
            created_at=document.created_at,
        )

    async def index_resolved_incident_solution(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        incident_id: UUID,
        title: str,
        description: str | None,
        issues: list[IncidentIssueSnapshot],
        root_cause: str | None,
        solution: str,
    ) -> ResolvedIncidentSolution:
        """Index or update a resolved incident's solution in the AI knowledge base."""
        normalized_title = title.strip()[:MAX_DOCUMENT_TITLE_LENGTH]
        normalized_root_cause = root_cause.strip() if root_cause and root_cause.strip() else None
        normalized_solution = solution.strip()
        source_uri = f"{INCIDENT_SOLUTION_URI_PREFIX}{incident_id}"

        markdown = format_resolved_incident_markdown(
            title=normalized_title,
            description=description,
            issues=issues,
            root_cause=normalized_root_cause,
            solution=normalized_solution,
        )
        metadata: dict[str, object] = {
            "incident_id": str(incident_id),
            "solution": normalized_solution,
        }
        if normalized_root_cause is not None:
            metadata["root_cause"] = normalized_root_cause

        await self.index_document(
            workspace_id=workspace_id,
            project_id=project_id,
            title=normalized_title,
            source_type=RETRIEVAL_SOURCE_RESOLVED_INCIDENT,
            source_uri=source_uri,
            content=markdown,
            metadata=metadata,
        )

        saved = await self.get_resolved_incident_solution(
            workspace_id=workspace_id,
            project_id=project_id,
            incident_id=incident_id,
        )
        if saved is None:
            raise RuntimeError("Indexed resolved incident solution could not be reloaded")
        return saved

    async def list_runbooks(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
    ) -> list[RunbookSummary]:
        """List all runbooks for a project within the authenticated workspace."""
        async with self._session_factory() as session:
            repo = self._repository_factory(session)
            documents = await repo.list_documents_by_source_type(
                workspace_id=workspace_id,
                project_id=project_id,
                source_type=RETRIEVAL_SOURCE_RUNBOOK,
            )
        return [
            RunbookSummary(
                document_id=doc.id,
                project_id=doc.project_id,
                title=doc.title,
                source_uri=doc.source_uri,
                status=doc.status,
                updated_at=doc.updated_at,
                created_at=doc.created_at,
            )
            for doc in documents
        ]

    async def get_runbook(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        document_id: UUID,
    ) -> RunbookDetail | None:
        """Fetch a single runbook with its content within the authenticated workspace."""
        async with self._session_factory() as session:
            repo = self._repository_factory(session)
            document = await repo.get_document_by_id(
                workspace_id=workspace_id,
                project_id=project_id,
                document_id=document_id,
                source_type=RETRIEVAL_SOURCE_RUNBOOK,
            )
            if document is None:
                return None
            chunks = await repo.get_document_chunks(
                workspace_id=workspace_id,
                document_id=document.id,
            )

        first_metadata = chunks[0].chunk_metadata if chunks and chunks[0].chunk_metadata else {}
        raw_content = first_metadata.get("raw_content")
        if isinstance(raw_content, str):
            content = raw_content
        else:
            content = "\n\n".join(chunk.content for chunk in chunks)

        return RunbookDetail(
            document_id=document.id,
            project_id=document.project_id,
            title=document.title,
            source_uri=document.source_uri,
            status=document.status,
            content=content,
            updated_at=document.updated_at,
            created_at=document.created_at,
        )

    async def create_runbook(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        title: str,
        content: str,
        source_uri: str | None = None,
    ) -> RunbookDetail:
        """Create and index a new runbook in the AI knowledge base."""
        normalized_title = title.strip()[:MAX_DOCUMENT_TITLE_LENGTH]
        normalized_content = content.strip()
        normalized_uri = (
            source_uri.strip()
            if source_uri and source_uri.strip()
            else f"{RUNBOOK_URI_PREFIX}{uuid4()}"
        )
        result = await self.index_document(
            workspace_id=workspace_id,
            project_id=project_id,
            title=normalized_title,
            source_type=RETRIEVAL_SOURCE_RUNBOOK,
            source_uri=normalized_uri,
            content=normalized_content,
            metadata={"raw_content": normalized_content, "source": "ui"},
        )
        saved = await self.get_runbook(
            workspace_id=workspace_id,
            project_id=project_id,
            document_id=result.document_id,
        )
        if saved is None:
            raise RuntimeError("Indexed runbook could not be reloaded")
        return saved

    async def update_runbook(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        document_id: UUID,
        title: str,
        content: str,
    ) -> RunbookDetail | None:
        """Update and re-index an existing runbook within the authenticated workspace."""
        async with self._session_factory() as session:
            repo = self._repository_factory(session)
            existing = await repo.get_document_by_id(
                workspace_id=workspace_id,
                project_id=project_id,
                document_id=document_id,
                source_type=RETRIEVAL_SOURCE_RUNBOOK,
            )
        if existing is None:
            return None

        normalized_title = title.strip()[:MAX_DOCUMENT_TITLE_LENGTH]
        normalized_content = content.strip()
        source_uri = existing.source_uri or f"{RUNBOOK_URI_PREFIX}{document_id}"
        result = await self.index_document(
            workspace_id=workspace_id,
            project_id=project_id,
            title=normalized_title,
            source_type=RETRIEVAL_SOURCE_RUNBOOK,
            source_uri=source_uri,
            content=normalized_content,
            metadata={"raw_content": normalized_content, "source": "ui"},
        )
        return await self.get_runbook(
            workspace_id=workspace_id,
            project_id=project_id,
            document_id=result.document_id,
        )

    async def delete_runbook(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        document_id: UUID,
    ) -> bool:
        """Delete a runbook and its embedded chunks within the authenticated workspace."""
        async with self._session_factory() as session:
            async with session.begin():
                repo = self._repository_factory(session)
                return await repo.delete_document(
                    workspace_id=workspace_id,
                    project_id=project_id,
                    document_id=document_id,
                    source_type=RETRIEVAL_SOURCE_RUNBOOK,
                )
