from collections.abc import Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.core.exceptions import EmbeddingError
from app.investigations.models import KnowledgeChunk, KnowledgeDocument
from app.knowledge.repository import KnowledgeRepository
from app.knowledge.retriever import IncidentIssueSnapshot
from app.knowledge.service import KnowledgeIndexerService, format_resolved_incident_markdown


class FakeSession:
    def __init__(self) -> None:
        self.committed = False
        self.rolled_back = False

    @asynccontextmanager
    async def begin(self):
        try:
            yield
            self.committed = True
        except Exception:
            self.rolled_back = True
            raise


class FakeSessionFactory:
    def __init__(self) -> None:
        self.sessions: list[FakeSession] = []

    @asynccontextmanager
    async def __call__(self):
        session = FakeSession()
        self.sessions.append(session)
        yield session


class InMemoryKnowledgeStore:
    def __init__(self) -> None:
        self.documents: dict[UUID, KnowledgeDocument] = {}
        self.chunks: dict[UUID, list[KnowledgeChunk]] = {}


class FakeKnowledgeRepository(KnowledgeRepository):
    def __init__(self, store: InMemoryKnowledgeStore) -> None:
        self._store = store

    async def get_document_by_source(
        self,
        workspace_id: UUID,
        source_type: str,
        source_uri: str,
        *,
        project_id: UUID | None = None,
    ) -> KnowledgeDocument | None:
        for doc in self._store.documents.values():
            if (
                doc.workspace_id == workspace_id
                and (project_id is None or doc.project_id == project_id)
                and doc.source_type == source_type
                and doc.source_uri == source_uri
            ):
                return doc
        return None

    async def upsert_pending_document(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID | None,
        title: str,
        source_type: str,
        source_uri: str | None,
        content_hash: str,
    ) -> KnowledgeDocument:
        if source_uri is not None:
            existing = await self.get_document_by_source(workspace_id, source_type, source_uri)
            if existing is not None:
                existing.project_id = project_id
                existing.title = title
                existing.content_hash = content_hash
                existing.status = "pending"
                return existing

        now = datetime.now(UTC)
        doc = KnowledgeDocument(
            id=uuid4(),
            workspace_id=workspace_id,
            project_id=project_id,
            title=title,
            source_type=source_type,
            source_uri=source_uri,
            content_hash=content_hash,
            status="pending",
            created_at=now,
            updated_at=now,
        )
        self._store.documents[doc.id] = doc
        return doc

    async def get_first_document_chunk(
        self,
        workspace_id: UUID,
        document_id: UUID,
    ) -> KnowledgeChunk | None:
        doc = self._store.documents.get(document_id)
        if doc is None or doc.workspace_id != workspace_id:
            return None
        chunks = self._store.chunks.get(document_id, [])
        return sorted(chunks, key=lambda c: c.chunk_index)[0] if chunks else None

    async def replace_document_chunks(
        self,
        *,
        workspace_id: UUID,
        document_id: UUID,
        chunks: Sequence[KnowledgeChunk],
    ) -> None:
        doc = self._store.documents.get(document_id)
        if doc is not None and doc.workspace_id == workspace_id:
            self._store.chunks[document_id] = list(chunks)

    async def set_document_status(
        self,
        *,
        workspace_id: UUID,
        document_id: UUID,
        status: str,
    ) -> None:
        doc = self._store.documents.get(document_id)
        if doc is not None and doc.workspace_id == workspace_id:
            doc.status = status
            doc.updated_at = datetime.now(UTC)


class FakeEmbedder:
    def __init__(self, *, model: str = "text-embedding-3-small", fail: bool = False) -> None:
        self._model = model
        self._fail = fail
        self.calls: list[list[str]] = []

    @property
    def model(self) -> str:
        return self._model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        if self._fail:
            raise EmbeddingError("mock embedder failure")
        return [[float(idx)] * 4 for idx in range(len(texts))]


def _make_service(
    store: InMemoryKnowledgeStore,
    embedder: FakeEmbedder,
    *,
    chunk_size_tokens: int = 50,
    chunk_overlap_tokens: int = 10,
) -> KnowledgeIndexerService:
    session_factory = FakeSessionFactory()
    return KnowledgeIndexerService(
        session_factory=session_factory,  # type: ignore[arg-type]
        embedder=embedder,
        chunk_size_tokens=chunk_size_tokens,
        chunk_overlap_tokens=chunk_overlap_tokens,
        repository_factory=lambda _session: FakeKnowledgeRepository(store),
    )


async def test_indexer_indexes_new_document() -> None:
    store = InMemoryKnowledgeStore()
    embedder = FakeEmbedder()
    service = _make_service(store, embedder)
    workspace_id = uuid4()
    project_id = uuid4()

    result = await service.index_document(
        workspace_id=workspace_id,
        project_id=project_id,
        title="Kafka Lag Runbook",
        source_type="runbook",
        source_uri="runbooks/kafka-lag.md",
        content="Check consumer group lag and verify partition assignment.",
    )

    assert result.skipped is False
    assert result.status == "ready"
    assert result.chunk_count == 1
    doc = store.documents[result.document_id]
    assert doc.status == "ready"
    chunks = store.chunks[result.document_id]
    assert len(chunks) == 1
    assert chunks[0].workspace_id == workspace_id
    assert chunks[0].project_id == project_id
    assert chunks[0].embedding_model == "text-embedding-3-small"


async def test_indexer_skips_unchanged_ready_document() -> None:
    store = InMemoryKnowledgeStore()
    embedder = FakeEmbedder()
    service = _make_service(store, embedder)
    workspace_id = uuid4()
    content = "Restart pod when memory exceeds 90 percent."

    first = await service.index_document(
        workspace_id=workspace_id,
        project_id=None,
        title="OOM Runbook",
        source_type="runbook",
        source_uri="runbooks/oom.md",
        content=content,
    )
    second = await service.index_document(
        workspace_id=workspace_id,
        project_id=None,
        title="OOM Runbook",
        source_type="runbook",
        source_uri="runbooks/oom.md",
        content=content,
    )

    assert second.skipped is True
    assert second.document_id == first.document_id
    assert len(embedder.calls) == 1


async def test_indexer_reindexes_when_content_changes() -> None:
    store = InMemoryKnowledgeStore()
    embedder = FakeEmbedder()
    service = _make_service(store, embedder)
    workspace_id = uuid4()

    first = await service.index_document(
        workspace_id=workspace_id,
        project_id=None,
        title="DB Runbook",
        source_type="runbook",
        source_uri="runbooks/db.md",
        content="Original instructions.",
    )
    second = await service.index_document(
        workspace_id=workspace_id,
        project_id=None,
        title="DB Runbook",
        source_type="runbook",
        source_uri="runbooks/db.md",
        content="Updated instructions with more details. " * 20,
    )

    assert second.skipped is False
    assert second.document_id == first.document_id
    assert second.chunk_count > 1
    assert len(store.chunks[first.document_id]) == second.chunk_count
    assert len(embedder.calls) == 2


async def test_indexer_marks_document_failed_on_embedder_error() -> None:
    store = InMemoryKnowledgeStore()
    embedder = FakeEmbedder(fail=True)
    service = _make_service(store, embedder)
    workspace_id = uuid4()

    with pytest.raises(EmbeddingError, match="mock embedder failure"):
        await service.index_document(
            workspace_id=workspace_id,
            project_id=None,
            title="Broken Runbook",
            source_type="manual",
            source_uri="manual/broken",
            content="Some content to embed.",
        )

    assert len(store.documents) == 1
    doc = next(iter(store.documents.values()))
    assert doc.status == "failed"
    assert store.chunks.get(doc.id, []) == []


@pytest.mark.parametrize(
    ("new_model", "new_chunk_size", "new_overlap"),
    [
        ("text-embedding-3-large", 50, 10),
        ("text-embedding-3-small", 25, 10),
        ("text-embedding-3-small", 50, 5),
    ],
)
async def test_indexer_reindexes_when_indexing_config_changes(
    new_model: str,
    new_chunk_size: int,
    new_overlap: int,
) -> None:
    store = InMemoryKnowledgeStore()
    workspace_id = uuid4()
    content = "Check consumer group lag and verify partition assignment. " * 10

    first_embedder = FakeEmbedder(model="text-embedding-3-small")
    first_service = _make_service(
        store,
        first_embedder,
        chunk_size_tokens=50,
        chunk_overlap_tokens=10,
    )
    first = await first_service.index_document(
        workspace_id=workspace_id,
        project_id=None,
        title="Kafka Lag Runbook",
        source_type="runbook",
        source_uri="runbooks/kafka-lag.md",
        content=content,
    )

    second_embedder = FakeEmbedder(model=new_model)
    second_service = _make_service(
        store,
        second_embedder,
        chunk_size_tokens=new_chunk_size,
        chunk_overlap_tokens=new_overlap,
    )
    second = await second_service.index_document(
        workspace_id=workspace_id,
        project_id=None,
        title="Kafka Lag Runbook",
        source_type="runbook",
        source_uri="runbooks/kafka-lag.md",
        content=content,
    )

    assert second.skipped is False
    assert second.document_id == first.document_id
    assert second.status == "ready"
    assert len(second_embedder.calls) == 1
    assert all(c.embedding_model == new_model for c in store.chunks[first.document_id])


def test_format_resolved_incident_markdown_includes_sections() -> None:
    markdown = format_resolved_incident_markdown(
        title="Checkout API 500s",
        description="HTTP 500 spike on POST /checkout",
        issues=[
            IncidentIssueSnapshot(
                issue_id=uuid4(),
                issue_title="Missing currency_code",
                error_type="KeyError",
            )
        ],
        root_cause="Removed default USD fallback in serializer.",
        solution="Restored payload.get('currency_code', 'USD') fallback.",
    )
    assert "# Checkout API 500s" in markdown
    assert "## Symptoms" in markdown
    assert "KeyError — Missing currency_code" in markdown
    assert "## Root Cause" in markdown
    assert "## Fix" in markdown


async def test_index_and_get_resolved_incident_solution_is_idempotent_and_updatable() -> None:
    store = InMemoryKnowledgeStore()
    embedder = FakeEmbedder()
    service = _make_service(store, embedder)
    workspace_id = uuid4()
    project_id = uuid4()
    incident_id = uuid4()

    assert (
        await service.get_resolved_incident_solution(
            workspace_id=workspace_id,
            project_id=project_id,
            incident_id=incident_id,
        )
        is None
    )

    saved = await service.index_resolved_incident_solution(
        workspace_id=workspace_id,
        project_id=project_id,
        incident_id=incident_id,
        title="DB pool exhausted",
        description="Requests timing out",
        issues=[],
        root_cause="Leak in worker connection cleanup",
        solution="Closed connection in finally block",
    )
    assert saved.incident_id == incident_id
    assert saved.status == "ready"
    assert saved.root_cause == "Leak in worker connection cleanup"
    assert saved.solution == "Closed connection in finally block"
    assert store.documents[saved.document_id].source_type == "resolved_incident"
    assert store.documents[saved.document_id].source_uri == f"incident:{incident_id}"

    # Update solution
    updated = await service.index_resolved_incident_solution(
        workspace_id=workspace_id,
        project_id=project_id,
        incident_id=incident_id,
        title="DB pool exhausted",
        description="Requests timing out",
        issues=[],
        root_cause=None,
        solution="Increased pool_size to 20 and closed connection in finally block",
    )
    assert updated.document_id == saved.document_id
    assert updated.root_cause is None
    assert updated.solution == "Increased pool_size to 20 and closed connection in finally block"

    # Tenant isolation: another workspace cannot read it
    assert (
        await service.get_resolved_incident_solution(
            workspace_id=uuid4(),
            project_id=project_id,
            incident_id=incident_id,
        )
        is None
    )
