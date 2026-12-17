from collections.abc import Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest

from app.core.exceptions import EmbeddingError
from app.knowledge.repository import KnowledgeRepository, RetrievedChunk
from app.knowledge.retriever import (
    IncidentIssueSnapshot,
    IncidentSnapshot,
    KnowledgeRetrieverService,
    build_query_text,
)


class FakeSession:
    pass


class FakeSessionFactory:
    @asynccontextmanager
    async def __call__(self):
        yield FakeSession()


@dataclass(frozen=True)
class SearchCall:
    workspace_id: UUID
    project_id: UUID
    query_embedding: list[float]
    embedding_model: str
    source_type: str
    limit: int
    min_score: float


class FakeKnowledgeRepository(KnowledgeRepository):
    def __init__(self, results_by_source_type: dict[str, list[RetrievedChunk]]) -> None:
        self._results_by_source_type = results_by_source_type
        self.calls: list[SearchCall] = []

    async def search_similar_chunks(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        query_embedding: Sequence[float],
        embedding_model: str,
        source_type: str,
        limit: int,
        min_score: float,
    ) -> list[RetrievedChunk]:
        self.calls.append(
            SearchCall(
                workspace_id=workspace_id,
                project_id=project_id,
                query_embedding=list(query_embedding),
                embedding_model=embedding_model,
                source_type=source_type,
                limit=limit,
                min_score=min_score,
            )
        )
        return list(self._results_by_source_type.get(source_type, []))[:limit]


class FakeEmbedder:
    def __init__(
        self,
        *,
        model: str = "text-embedding-3-small",
        vector: list[float] | None = None,
        error: Exception | None = None,
    ) -> None:
        self._model = model
        self._vector = vector or [0.1, 0.2, 0.3]
        self._error = error
        self.calls: list[list[str]] = []

    @property
    def model(self) -> str:
        return self._model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        if self._error is not None:
            raise self._error
        return [list(self._vector) for _ in texts]


def test_build_query_text_skips_empty_fields_and_includes_issues() -> None:
    snapshot = IncidentSnapshot(
        title="  Checkout API 500 spike  ",
        description="   ",
        issues=[
            IncidentIssueSnapshot(
                issue_id=uuid4(), issue_title="DB pool exhausted", error_type="TimeoutError"
            ),
            IncidentIssueSnapshot(issue_id=uuid4(), issue_title=None, error_type=""),
            IncidentIssueSnapshot(
                issue_id=uuid4(), issue_title="Redis connection reset", error_type=None
            ),
        ],
    )

    result = build_query_text(snapshot)

    assert result == (
        "Checkout API 500 spike\nDB pool exhausted\nTimeoutError\nRedis connection reset"
    )


def test_build_query_text_truncates_to_max_chars() -> None:
    snapshot = IncidentSnapshot(
        title="A" * 50,
        description="B" * 50,
        issues=[IncidentIssueSnapshot(issue_id=uuid4(), issue_title="C" * 50, error_type="D" * 50)],
    )

    result = build_query_text(snapshot, max_chars=75)

    assert len(result) == 75
    assert result == ("A" * 50 + "\n" + "B" * 24)


def test_build_query_text_returns_empty_when_all_fields_missing() -> None:
    snapshot = IncidentSnapshot(
        title=None,
        description="  ",
        issues=[IncidentIssueSnapshot(issue_id=uuid4(), issue_title="", error_type=None)],
    )

    assert build_query_text(snapshot) == ""


def test_build_query_text_rejects_non_positive_max_chars() -> None:
    with pytest.raises(ValueError, match="max_chars"):
        build_query_text(IncidentSnapshot(title="Test"), max_chars=0)


async def test_retriever_embeds_once_and_merges_two_searches() -> None:
    workspace_id = uuid4()
    project_id = uuid4()
    runbook_chunk = RetrievedChunk(
        chunk_id=uuid4(),
        document_id=uuid4(),
        document_title="Postgres Pool Runbook",
        source_type="runbook",
        content="Increase max_connections or check idle transactions.",
        score=0.89,
    )
    incident_chunk = RetrievedChunk(
        chunk_id=uuid4(),
        document_id=uuid4(),
        document_title="INC-42 Pool Exhaustion",
        source_type="resolved_incident",
        content="Rolled back connection leak in checkout worker.",
        score=0.76,
    )
    repo = FakeKnowledgeRepository(
        {
            "runbook": [runbook_chunk],
            "resolved_incident": [incident_chunk],
        }
    )
    embedder = FakeEmbedder(model="text-embedding-3-small", vector=[0.25, 0.5, 0.75])
    service = KnowledgeRetrieverService(
        session_factory=FakeSessionFactory(),  # type: ignore[arg-type]
        embedder=embedder,
        repository_factory=lambda _session: repo,
    )

    snapshot = IncidentSnapshot(
        title="Database timeouts",
        description="Elevated 500s on /checkout",
        issues=[
            IncidentIssueSnapshot(
                issue_id=uuid4(), issue_title="Pool timeout", error_type="TimeoutError"
            )
        ],
    )
    results = await service.retrieve(
        workspace_id=workspace_id,
        project_id=project_id,
        snapshot=snapshot,
    )

    assert results == [runbook_chunk, incident_chunk]
    assert len(embedder.calls) == 1
    assert embedder.calls[0] == [
        "Database timeouts\nElevated 500s on /checkout\nPool timeout\nTimeoutError"
    ]

    assert len(repo.calls) == 2
    assert repo.calls[0] == SearchCall(
        workspace_id=workspace_id,
        project_id=project_id,
        query_embedding=[0.25, 0.5, 0.75],
        embedding_model="text-embedding-3-small",
        source_type="runbook",
        limit=3,
        min_score=0.35,
    )
    assert repo.calls[1] == SearchCall(
        workspace_id=workspace_id,
        project_id=project_id,
        query_embedding=[0.25, 0.5, 0.75],
        embedding_model="text-embedding-3-small",
        source_type="resolved_incident",
        limit=2,
        min_score=0.35,
    )


async def test_retriever_handles_empty_results() -> None:
    repo = FakeKnowledgeRepository({})
    embedder = FakeEmbedder()
    service = KnowledgeRetrieverService(
        session_factory=FakeSessionFactory(),  # type: ignore[arg-type]
        embedder=embedder,
        repository_factory=lambda _session: repo,
    )

    results = await service.retrieve(
        workspace_id=uuid4(),
        project_id=uuid4(),
        snapshot=IncidentSnapshot(title="Unknown failure"),
    )

    assert results == []
    assert len(embedder.calls) == 1
    assert len(repo.calls) == 2


async def test_retriever_skips_embedder_when_snapshot_query_is_empty() -> None:
    repo = FakeKnowledgeRepository({})
    embedder = FakeEmbedder()
    service = KnowledgeRetrieverService(
        session_factory=FakeSessionFactory(),  # type: ignore[arg-type]
        embedder=embedder,
        repository_factory=lambda _session: repo,
    )

    results = await service.retrieve(
        workspace_id=uuid4(),
        project_id=uuid4(),
        snapshot=IncidentSnapshot(title=None, description="  ", issues=[]),
    )

    assert results == []
    assert embedder.calls == []
    assert repo.calls == []


async def test_retriever_propagates_embedding_error() -> None:
    repo = FakeKnowledgeRepository({})
    embedder = FakeEmbedder(error=EmbeddingError("OpenAI timeout"))
    service = KnowledgeRetrieverService(
        session_factory=FakeSessionFactory(),  # type: ignore[arg-type]
        embedder=embedder,
        repository_factory=lambda _session: repo,
    )

    with pytest.raises(EmbeddingError, match="OpenAI timeout"):
        await service.retrieve(
            workspace_id=uuid4(),
            project_id=uuid4(),
            snapshot=IncidentSnapshot(title="Checkout error"),
        )

    assert len(embedder.calls) == 1
    assert repo.calls == []


async def test_retriever_wraps_unexpected_embedder_exception() -> None:
    repo = FakeKnowledgeRepository({})
    embedder = FakeEmbedder(error=RuntimeError("connection reset"))
    service = KnowledgeRetrieverService(
        session_factory=FakeSessionFactory(),  # type: ignore[arg-type]
        embedder=embedder,
        repository_factory=lambda _session: repo,
    )

    with pytest.raises(EmbeddingError, match="RuntimeError"):
        await service.retrieve(
            workspace_id=uuid4(),
            project_id=uuid4(),
            snapshot=IncidentSnapshot(title="Checkout error"),
        )

    assert repo.calls == []
