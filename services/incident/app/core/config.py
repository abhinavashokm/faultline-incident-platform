from pydantic import AnyHttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="INCIDENT_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://faultline:faultline@localhost:5432/incident"
    db_pool_size: int = 5
    db_max_overflow: int = 10


class Settings(DatabaseSettings):
    control_plane_url: AnyHttpUrl = AnyHttpUrl("http://localhost:8000")
    processing_url: AnyHttpUrl = AnyHttpUrl("http://localhost:8002")
    http_timeout_seconds: float = 5.0


settings = Settings()
