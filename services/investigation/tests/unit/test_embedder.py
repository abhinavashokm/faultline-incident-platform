import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from openai import APIConnectionError

from app.core.config import Settings
from app.core.exceptions import EmbeddingError
from app.knowledge.embedder import OpenAIEmbedder, create_embedder


def _make_response(vectors: list[list[float]]) -> SimpleNamespace:
    data = [SimpleNamespace(index=idx, embedding=vec) for idx, vec in enumerate(vectors)]
    return SimpleNamespace(data=data)


async def test_embedder_batches_and_returns_vectors() -> None:
    client = SimpleNamespace(
        embeddings=SimpleNamespace(
            create=AsyncMock(
                side_effect=[
                    _make_response([[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]),
                    _make_response([[0.7, 0.8, 0.9]]),
                ]
            )
        )
    )
    embedder = OpenAIEmbedder(
        api_key="sk-secret-key",
        model="text-embedding-3-small",
        dimensions=3,
        batch_size=2,
        client=client,  # type: ignore[arg-type]
    )

    result = await embedder.embed(["a", "b", "c"])

    assert result == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6], [0.7, 0.8, 0.9]]
    assert client.embeddings.create.await_count == 2


async def test_embedder_rejects_wrong_dimension() -> None:
    client = SimpleNamespace(
        embeddings=SimpleNamespace(create=AsyncMock(return_value=_make_response([[0.1, 0.2]])))
    )
    embedder = OpenAIEmbedder(
        api_key="sk-secret-key",
        dimensions=3,
        client=client,  # type: ignore[arg-type]
    )

    with pytest.raises(EmbeddingError, match="Expected embedding dimension 3, got 2"):
        await embedder.embed(["hello"])


async def test_embedder_raises_embedding_error_without_logging_api_key(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_key = "sk-super-secret-value-12345"
    request = httpx.Request("POST", "https://api.openai.com/v1/embeddings")
    client = SimpleNamespace(
        embeddings=SimpleNamespace(
            create=AsyncMock(side_effect=APIConnectionError(request=request))
        )
    )
    embedder = OpenAIEmbedder(
        api_key=secret_key,
        dimensions=3,
        client=client,  # type: ignore[arg-type]
    )

    with caplog.at_level(logging.WARNING):
        with pytest.raises(EmbeddingError, match="APIConnectionError"):
            await embedder.embed(["hello"])

    assert secret_key not in caplog.text


def test_create_embedder_returns_openai_embedder_from_settings() -> None:
    settings = Settings(
        openai_api_key="sk-test-key",
        embedding_provider="OpenAI",
        embedding_model="text-embedding-3-large",
        embedding_dimensions=3072,
        embedding_timeout_seconds=12.5,
    )

    embedder = create_embedder(settings)

    assert isinstance(embedder, OpenAIEmbedder)
    assert embedder.model == "text-embedding-3-large"
    assert embedder.dimensions == 3072


def test_create_embedder_rejects_unsupported_provider() -> None:
    settings = Settings(embedding_provider="unknown-provider")

    with pytest.raises(ValueError, match="Unsupported embedding provider: unknown-provider"):
        create_embedder(settings)
