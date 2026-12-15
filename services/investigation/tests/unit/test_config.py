import pytest

from app.core.config import Settings


def test_settings_load_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "INVESTIGATION_DATABASE_URL",
        "postgresql+asyncpg://user:pass@db.example:5432/investigation_test",
    )
    monkeypatch.setenv("INVESTIGATION_DATABASE_SCHEMA", "custom_investigation")
    monkeypatch.setenv("INVESTIGATION_DB_POOL_SIZE", "12")
    monkeypatch.setenv("INVESTIGATION_DB_MAX_OVERFLOW", "24")
    monkeypatch.setenv("INVESTIGATION_SERVICE_PORT", "9005")
    monkeypatch.setenv("INVESTIGATION_LOG_LEVEL", "DEBUG")

    settings = Settings(_env_file=None)

    assert (
        settings.database_url == "postgresql+asyncpg://user:pass@db.example:5432/investigation_test"
    )
    assert settings.database_schema == "custom_investigation"
    assert settings.db_pool_size == 12
    assert settings.db_max_overflow == 24
    assert settings.service_port == 9005
    assert settings.log_level == "DEBUG"
