import logging
from collections.abc import Callable
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.constants import (
    DEFAULT_RETRIEVAL_MIN_SCORE,
    DEFAULT_RETRIEVAL_QUERY_MAX_CHARS,
    DEFAULT_RETRIEVAL_TOP_K_INCIDENTS,
    DEFAULT_RETRIEVAL_TOP_K_RUNBOOKS,
    RETRIEVAL_SOURCE_RESOLVED_INCIDENT,
    RETRIEVAL_SOURCE_RUNBOOK,
)
from app.core.exceptions import EmbeddingError
from app.knowledge.embedder import Embedder
from app.knowledge.repository import KnowledgeRepository, RetrievedChunk

logger = logging.getLogger(__name__)

__all__ = [
    "IncidentIssueSnapshot",
    "IncidentSnapshot",
    "KnowledgeRetrieverService",
    "RetrievedChunk",
    "build_query_text",
]


class IncidentIssueSnapshot(BaseModel):
    """Minimal snapshot of an issue linked to an incident."""

    issue_id: UUID
    issue_title: str | None = None
    error_type: str | None = None


class IncidentSnapshot(BaseModel):
    """Minimal incident snapshot used to build a retrieval query."""

    title: str | None = None
    description: str | None = None
    issues: list[IncidentIssueSnapshot] = Field(default_factory=list)


def build_query_text(
    snapshot: IncidentSnapshot,
    *,
    max_chars: int = DEFAULT_RETRIEVAL_QUERY_MAX_CHARS,
) -> str:
    """Build a plain concatenated query string from non-empty incident snapshot fields."""
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")

    raw_parts: list[str | None] = [snapshot.title, snapshot.description]
    for issue in snapshot.issues:
        raw_parts.append(issue.issue_title)
        raw_parts.append(issue.error_type)

    parts = [cleaned for raw in raw_parts if raw is not None and (cleaned := raw.strip())]
    if not parts:
        return ""
    return "\n".join(parts)[:max_chars]


class KnowledgeRetrieverService:
    """Embeds an incident snapshot once and retrieves relevant runbook and incident chunks."""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        embedder: Embedder,
        top_k_runbooks: int = DEFAULT_RETRIEVAL_TOP_K_RUNBOOKS,
        top_k_incidents: int = DEFAULT_RETRIEVAL_TOP_K_INCIDENTS,
        min_score: float = DEFAULT_RETRIEVAL_MIN_SCORE,
        query_max_chars: int = DEFAULT_RETRIEVAL_QUERY_MAX_CHARS,
        repository_factory: Callable[[AsyncSession], KnowledgeRepository] = KnowledgeRepository,
    ) -> None:
        if top_k_runbooks < 0:
            raise ValueError("top_k_runbooks must be non-negative")
        if top_k_incidents < 0:
            raise ValueError("top_k_incidents must be non-negative")
        if not 0.0 <= min_score <= 1.0:
            raise ValueError("min_score must be between 0.0 and 1.0")
        if query_max_chars <= 0:
            raise ValueError("query_max_chars must be positive")

        self._session_factory = session_factory
        self._embedder = embedder
        self._top_k_runbooks = top_k_runbooks
        self._top_k_incidents = top_k_incidents
        self._min_score = min_score
        self._query_max_chars = query_max_chars
        self._repository_factory = repository_factory

    async def retrieve(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        snapshot: IncidentSnapshot,
    ) -> list[RetrievedChunk]:
        """Retrieve relevant runbook and resolved-incident chunks for an incident snapshot."""
        query_text = build_query_text(snapshot, max_chars=self._query_max_chars)
        if not query_text:
            logger.info(
                "Skipping retrieval for empty query text (workspace_id=%s, project_id=%s)",
                workspace_id,
                project_id,
            )
            return []

        try:
            vectors = await self._embedder.embed([query_text])
        except EmbeddingError:
            logger.exception(
                "Embedding failed during knowledge retrieval (workspace_id=%s, project_id=%s)",
                workspace_id,
                project_id,
            )
            raise
        except Exception as exc:
            logger.exception(
                "Unexpected embedding failure during knowledge retrieval "
                "(workspace_id=%s, project_id=%s)",
                workspace_id,
                project_id,
            )
            raise EmbeddingError(f"Failed to embed retrieval query: {type(exc).__name__}") from exc

        if len(vectors) != 1:
            raise EmbeddingError(f"Expected 1 query embedding, received {len(vectors)}")

        query_vector = vectors[0]

        async with self._session_factory() as session:
            repo = self._repository_factory(session)
            runbook_chunks = await repo.search_similar_chunks(
                workspace_id=workspace_id,
                project_id=project_id,
                query_embedding=query_vector,
                embedding_model=self._embedder.model,
                source_type=RETRIEVAL_SOURCE_RUNBOOK,
                limit=self._top_k_runbooks,
                min_score=self._min_score,
            )
            incident_chunks = await repo.search_similar_chunks(
                workspace_id=workspace_id,
                project_id=project_id,
                query_embedding=query_vector,
                embedding_model=self._embedder.model,
                source_type=RETRIEVAL_SOURCE_RESOLVED_INCIDENT,
                limit=self._top_k_incidents,
                min_score=self._min_score,
            )

        logger.info(
            "Retrieved %d runbook and %d resolved_incident chunks (workspace_id=%s, project_id=%s)",
            len(runbook_chunks),
            len(incident_chunks),
            workspace_id,
            project_id,
        )
        return [*runbook_chunks, *incident_chunks]
