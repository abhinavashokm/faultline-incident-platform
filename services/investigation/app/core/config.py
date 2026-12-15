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
