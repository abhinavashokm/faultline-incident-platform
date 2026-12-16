from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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


settings = Settings()
