from collections.abc import Sequence
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
from scripts.seed_knowledge import (
    DEFAULT_SEED_DIR,
    SeedSummary,
    _run_cli,
    load_seed_documents,
    parse_args,
    seed_knowledge,
)

from app.core.exceptions import EmbeddingError
from app.investigations.models import KnowledgeChunk, KnowledgeDocument
from app.knowledge.repository import KnowledgeRepository
from app.knowledge.service import KnowledgeIndexerService


class _FakeSession:
    @asynccontextmanager
    async def begin(self):
        yield


class _FakeSessionFactory:
    @asynccontextmanager
    async def __call__(self):
        yield _FakeSession()


class _InMemoryStore:
    def __init__(self) -> None:
        self.documents: dict[UUID, KnowledgeDocument] = {}
        self.chunks: dict[UUID, list[KnowledgeChunk]] = {}


class _FakeKnowledgeRepository(KnowledgeRepository):
    def __init__(self, store: _InMemoryStore) -> None:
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

        doc = KnowledgeDocument(
            id=uuid4(),
            workspace_id=workspace_id,
            project_id=project_id,
            title=title,
            source_type=source_type,
            source_uri=source_uri,
            content_hash=content_hash,
            status="pending",
        )
        self._store.documents[doc.id] = doc
        return doc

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


class _MockEmbedder:
    def __init__(self, *, fail_on_call: int | None = None, fatal: bool = False) -> None:
        self._fail_on_call = fail_on_call
        self._fatal = fatal
        self.calls: list[list[str]] = []

    @property
    def model(self) -> str:
        return "text-embedding-3-small"

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        if self._fail_on_call is not None and len(self.calls) == self._fail_on_call:
            raise EmbeddingError("mock embedding failure", fatal=self._fatal)
        return [[0.1, 0.2, 0.3, 0.4] for _ in texts]


def _make_indexer(store: _InMemoryStore, embedder: _MockEmbedder) -> KnowledgeIndexerService:
    return KnowledgeIndexerService(
        session_factory=_FakeSessionFactory(),  # type: ignore[arg-type]
        embedder=embedder,
        repository_factory=lambda _session: _FakeKnowledgeRepository(store),
    )


def test_load_seed_documents_contains_expected_runbooks_and_incidents() -> None:
    docs = load_seed_documents(DEFAULT_SEED_DIR)

    runbooks = [d for d in docs if d.source_type == "runbook"]
    incidents = [d for d in docs if d.source_type == "resolved_incident"]

    assert len(runbooks) == 5
    assert len(incidents) == 3
    assert len({d.source_uri for d in docs}) == 8

    for incident in incidents:
        assert "## Symptoms" in incident.content
        assert "## Root Cause" in incident.content
        assert "## Fix" in incident.content


async def test_seed_knowledge_indexes_and_is_idempotent() -> None:
    store = _InMemoryStore()
    embedder = _MockEmbedder()
    indexer = _make_indexer(store, embedder)
    workspace_id = uuid4()
    project_id = uuid4()

    first = await seed_knowledge(
        indexer=indexer,
        workspace_id=workspace_id,
        project_id=project_id,
    )

    assert first == SeedSummary(indexed=8, skipped=0, failed=0)
    assert len(store.documents) == 8
    assert all(doc.workspace_id == workspace_id for doc in store.documents.values())
    assert all(doc.project_id == project_id for doc in store.documents.values())
    assert len(embedder.calls) == 8

    second = await seed_knowledge(
        indexer=indexer,
        workspace_id=workspace_id,
        project_id=project_id,
    )

    assert second == SeedSummary(indexed=0, skipped=8, failed=0)
    assert len(store.documents) == 8
    assert len(embedder.calls) == 8


async def test_seed_knowledge_counts_failures_when_embedder_errors() -> None:
    store = _InMemoryStore()
    embedder = _MockEmbedder(fail_on_call=2)
    indexer = _make_indexer(store, embedder)

    summary = await seed_knowledge(
        indexer=indexer,
        workspace_id=uuid4(),
        project_id=uuid4(),
    )

    assert summary == SeedSummary(indexed=7, skipped=0, failed=1)
    assert summary.has_failures is True


async def test_seed_knowledge_aborts_early_on_fatal_embedding_error() -> None:
    store = _InMemoryStore()
    embedder = _MockEmbedder(fail_on_call=1, fatal=True)
    indexer = _make_indexer(store, embedder)

    summary = await seed_knowledge(
        indexer=indexer,
        workspace_id=uuid4(),
        project_id=uuid4(),
    )

    assert summary == SeedSummary(indexed=0, skipped=0, failed=1)
    assert summary.has_failures is True
    assert len(embedder.calls) == 1


def test_parse_args_requires_workspace_and_project_ids() -> None:
    with pytest.raises(SystemExit):
        parse_args([])

    workspace_id = uuid4()
    project_id = uuid4()
    args = parse_args(["--workspace-id", str(workspace_id), "--project-id", str(project_id)])
    assert args.workspace_id == workspace_id
    assert args.project_id == project_id


async def test_run_cli_returns_nonzero_when_any_document_fails() -> None:
    args = parse_args(["--workspace-id", str(uuid4()), "--project-id", str(uuid4())])
    fake_engine = MagicMock()
    fake_engine.dispose = AsyncMock()

    with (
        patch("scripts.seed_knowledge.create_engine", return_value=fake_engine),
        patch("scripts.seed_knowledge.create_session_factory", return_value=MagicMock()),
        patch("scripts.seed_knowledge.create_embedder", return_value=MagicMock()),
        patch(
            "scripts.seed_knowledge.seed_knowledge",
            new=AsyncMock(return_value=SeedSummary(indexed=7, skipped=0, failed=1)),
        ),
    ):
        exit_code = await _run_cli(args)

    assert exit_code == 1
    fake_engine.dispose.assert_awaited_once()
