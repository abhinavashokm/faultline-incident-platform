from uuid import UUID

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.constants import (
    DEFAULT_CONFIDENCE_STRONG_THRESHOLD,
    DEFAULT_EVIDENCE_HTTP_RETRIES,
    DEFAULT_EVIDENCE_HTTP_TIMEOUT_SECONDS,
    DEFAULT_EVIDENCE_MAX_ISSUES,
    DEFAULT_LLM_TIMEOUT_SECONDS,
    DEFAULT_PROCESSING_URL,
    DEFAULT_RETRIEVAL_MIN_SCORE,
    DEFAULT_RETRIEVAL_QUERY_MAX_CHARS,
    DEFAULT_RETRIEVAL_TOP_K_INCIDENTS,
    DEFAULT_RETRIEVAL_TOP_K_RUNBOOKS,
    DEFAULT_WORKER_BATCH_SIZE,
    DEFAULT_WORKER_ENABLED,
    DEFAULT_WORKER_MAX_CONCURRENCY,
    DEFAULT_WORKER_POLL_INTERVAL_SECONDS,
    DEFAULT_WORKER_STALE_TIMEOUT_SECONDS,
)


class Settings(BaseSettings):
    """Configuration for Investigation service.

    Reads environment variables prefixed with INVESTIGATION_.
    """

    model_config = SettingsConfigDict(
        env_prefix="INVESTIGATION_",
        env_file=".env",
        extra="ignore",
        case_sensitive=False,
    )

    database_url: str = "postgresql+asyncpg://faultline:faultline@localhost:5432/investigation"
    database_schema: str = "investigation"
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout_seconds: float = 30.0
    service_port: int = 8005
    log_level: str = "INFO"

    openai_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("investigation_openai_api_key", "openai_api_key"),
    )
    embedding_provider: str = Field(
        default="openai",
        validation_alias=AliasChoices("investigation_embedding_provider", "embedding_provider"),
    )
    embedding_model: str = Field(
        default="text-embedding-3-small",
        validation_alias=AliasChoices("investigation_embedding_model", "embedding_model"),
    )
    embedding_dimensions: int = Field(
        default=1536,
        validation_alias=AliasChoices("investigation_embedding_dimensions", "embedding_dimensions"),
    )
    chunk_size_tokens: int = Field(
        default=300,
        validation_alias=AliasChoices("investigation_chunk_size_tokens", "chunk_size_tokens"),
    )
    chunk_overlap_tokens: int = Field(
        default=50,
        validation_alias=AliasChoices("investigation_chunk_overlap_tokens", "chunk_overlap_tokens"),
    )
    embedding_timeout_seconds: float = Field(
        default=30.0,
        validation_alias=AliasChoices(
            "investigation_embedding_timeout_seconds",
            "embedding_timeout_seconds",
        ),
    )
    top_k_runbooks: int = Field(
        default=DEFAULT_RETRIEVAL_TOP_K_RUNBOOKS,
        validation_alias=AliasChoices("investigation_top_k_runbooks", "top_k_runbooks"),
    )
    top_k_incidents: int = Field(
        default=DEFAULT_RETRIEVAL_TOP_K_INCIDENTS,
        validation_alias=AliasChoices("investigation_top_k_incidents", "top_k_incidents"),
    )
    min_score: float = Field(
        default=DEFAULT_RETRIEVAL_MIN_SCORE,
        validation_alias=AliasChoices("investigation_min_score", "min_score"),
    )
    query_max_chars: int = Field(
        default=DEFAULT_RETRIEVAL_QUERY_MAX_CHARS,
        validation_alias=AliasChoices("investigation_query_max_chars", "query_max_chars"),
    )
    llm_model: str = Field(
        default="",
        validation_alias=AliasChoices("investigation_llm_model", "llm_model"),
    )
    llm_timeout_seconds: float = Field(
        default=DEFAULT_LLM_TIMEOUT_SECONDS,
        validation_alias=AliasChoices("investigation_llm_timeout_seconds", "llm_timeout_seconds"),
    )
    confidence_strong_threshold: float = Field(
        default=DEFAULT_CONFIDENCE_STRONG_THRESHOLD,
        validation_alias=AliasChoices(
            "investigation_confidence_strong_threshold",
            "confidence_strong_threshold",
        ),
    )
    processing_url: str = Field(
        default=DEFAULT_PROCESSING_URL,
        validation_alias=AliasChoices("investigation_processing_url", "processing_url"),
    )
    processing_internal_service_secret: str = Field(
        default="",
        validation_alias=AliasChoices(
            "processing_internal_service_secret",
            "investigation_processing_internal_service_secret",
        ),
    )
    evidence_http_timeout_seconds: float = Field(
        default=DEFAULT_EVIDENCE_HTTP_TIMEOUT_SECONDS,
        validation_alias=AliasChoices(
            "investigation_evidence_http_timeout_seconds",
            "evidence_http_timeout_seconds",
        ),
    )
    evidence_http_retries: int = Field(
        default=DEFAULT_EVIDENCE_HTTP_RETRIES,
        validation_alias=AliasChoices(
            "investigation_evidence_http_retries",
            "evidence_http_retries",
        ),
    )
    evidence_max_issues: int = Field(
        default=DEFAULT_EVIDENCE_MAX_ISSUES,
        validation_alias=AliasChoices(
            "investigation_evidence_max_issues",
            "evidence_max_issues",
        ),
    )
    worker_enabled: bool = Field(
        default=DEFAULT_WORKER_ENABLED,
        validation_alias=AliasChoices("investigation_worker_enabled", "worker_enabled"),
    )
    worker_poll_interval_seconds: float = Field(
        default=DEFAULT_WORKER_POLL_INTERVAL_SECONDS,
        validation_alias=AliasChoices(
            "investigation_worker_poll_interval_seconds",
            "worker_poll_interval_seconds",
        ),
    )
    worker_max_concurrency: int = Field(
        default=DEFAULT_WORKER_MAX_CONCURRENCY,
        validation_alias=AliasChoices(
            "investigation_worker_max_concurrency",
            "worker_max_concurrency",
        ),
    )
    worker_batch_size: int = Field(
        default=DEFAULT_WORKER_BATCH_SIZE,
        validation_alias=AliasChoices("investigation_worker_batch_size", "worker_batch_size"),
    )
    worker_stale_timeout_seconds: float = Field(
        default=DEFAULT_WORKER_STALE_TIMEOUT_SECONDS,
        validation_alias=AliasChoices(
            "investigation_worker_stale_timeout_seconds",
            "worker_stale_timeout_seconds",
        ),
    )
    # Local development only: optional tenant scope for the MCP server.
    mcp_workspace_id: UUID | None = Field(
        default=None,
        validation_alias=AliasChoices("mcp_workspace_id", "investigation_mcp_workspace_id"),
    )
    mcp_project_id: UUID | None = Field(
        default=None,
        validation_alias=AliasChoices("mcp_project_id", "investigation_mcp_project_id"),
    )

    @field_validator("mcp_workspace_id", "mcp_project_id", mode="before")
    @classmethod
    def _empty_string_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


settings = Settings()
