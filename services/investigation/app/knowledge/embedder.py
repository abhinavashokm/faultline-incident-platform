import asyncio
import logging
from typing import Protocol

from openai import (
    AsyncOpenAI,
    AuthenticationError,
    OpenAIError,
    PermissionDeniedError,
    RateLimitError,
)

from app.core.config import Settings
from app.core.constants import (
    DEFAULT_EMBEDDING_BATCH_SIZE,
    DEFAULT_EMBEDDING_MODEL,
    DEFAULT_EMBEDDING_PROVIDER,
    DEFAULT_EMBEDDING_TIMEOUT_SECONDS,
    EMBEDDING_DIMENSIONS,
)
from app.core.exceptions import EmbeddingError

logger = logging.getLogger(__name__)


class Embedder(Protocol):
    """Embedding provider interface for knowledge indexing and retrieval."""

    @property
    def model(self) -> str: ...

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class OpenAIEmbedder:
    """Async OpenAI embedding client with batching, timeout, and dimension checks."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_EMBEDDING_MODEL,
        dimensions: int = EMBEDDING_DIMENSIONS,
        timeout_seconds: float = DEFAULT_EMBEDDING_TIMEOUT_SECONDS,
        batch_size: int = DEFAULT_EMBEDDING_BATCH_SIZE,
        client: AsyncOpenAI | None = None,
    ) -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")

        self._api_key = api_key
        self._model = model
        self._dimensions = dimensions
        self._timeout_seconds = timeout_seconds
        self._batch_size = batch_size
        self._client = client

    @property
    def model(self) -> str:
        return self._model

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _get_client(self) -> AsyncOpenAI:
        if self._client is not None:
            return self._client
        if not self._api_key:
            raise EmbeddingError("OpenAI API key is not configured", fatal=True)
        self._client = AsyncOpenAI(
            api_key=self._api_key,
            timeout=self._timeout_seconds,
        )
        return self._client

    async def _embed_batch(self, client: AsyncOpenAI, batch: list[str]) -> list[list[float]]:
        try:
            response = await asyncio.wait_for(
                client.embeddings.create(
                    model=self._model,
                    input=batch,
                    dimensions=self._dimensions,
                ),
                timeout=self._timeout_seconds,
            )
        except TimeoutError as exc:
            logger.warning(
                "Embedding request timed out after %.1fs (model=%s, batch_size=%d)",
                self._timeout_seconds,
                self._model,
                len(batch),
            )
            raise EmbeddingError(
                f"Embedding request timed out after {self._timeout_seconds}s"
            ) from exc
        except OpenAIError as exc:
            fatal = _is_fatal_openai_error(exc)
            logger.warning(
                "OpenAI embedding request failed (model=%s, batch_size=%d, error=%s, fatal=%s)",
                self._model,
                len(batch),
                type(exc).__name__,
                fatal,
            )
            raise EmbeddingError(
                f"OpenAI embedding request failed: {type(exc).__name__}",
                fatal=fatal,
            ) from exc

        items = sorted(response.data, key=lambda item: item.index)
        if len(items) != len(batch):
            raise EmbeddingError(f"Expected {len(batch)} embeddings, received {len(items)}")

        vectors: list[list[float]] = []
        for item in items:
            vector = list(item.embedding)
            if len(vector) != self._dimensions:
                raise EmbeddingError(
                    f"Expected embedding dimension {self._dimensions}, got {len(vector)}"
                )
            vectors.append(vector)
        return vectors

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for all input texts in batches."""
        if not texts:
            return []

        client = self._get_client()
        all_vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            all_vectors.extend(await self._embed_batch(client, batch))
        return all_vectors


def _is_fatal_openai_error(exc: OpenAIError) -> bool:
    """Return True for non-recoverable OpenAI auth, permission, or zero-credit errors."""
    if isinstance(exc, (AuthenticationError, PermissionDeniedError)):
        return True
    if isinstance(exc, RateLimitError):
        code = getattr(exc, "code", None)
        message = str(exc).lower()
        return (
            code == "insufficient_quota"
            or "no credits" in message
            or "insufficient_quota" in message
        )
    return False


def create_embedder(settings: Settings) -> Embedder:
    """Construct an Embedder instance from service settings."""
    provider = settings.embedding_provider.strip().lower()
    if provider == DEFAULT_EMBEDDING_PROVIDER:
        return OpenAIEmbedder(
            api_key=settings.openai_api_key,
            model=settings.embedding_model,
            dimensions=settings.embedding_dimensions,
            timeout_seconds=settings.embedding_timeout_seconds,
        )
    raise ValueError(f"Unsupported embedding provider: {settings.embedding_provider}")
