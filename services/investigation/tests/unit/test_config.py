from uuid import uuid4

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


def test_knowledge_settings_defaults_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    defaults = Settings(_env_file=None)
    assert defaults.embedding_model == "text-embedding-3-small"
    assert defaults.embedding_dimensions == 1536
    assert defaults.chunk_size_tokens == 300
    assert defaults.chunk_overlap_tokens == 50
    assert defaults.embedding_timeout_seconds == 30.0

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-123")
    monkeypatch.setenv("EMBEDDING_MODEL", "text-embedding-3-large")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "3072")
    monkeypatch.setenv("CHUNK_SIZE_TOKENS", "400")
    monkeypatch.setenv("CHUNK_OVERLAP_TOKENS", "60")
    monkeypatch.setenv("EMBEDDING_TIMEOUT_SECONDS", "15.5")

    overridden = Settings(_env_file=None)
    assert overridden.openai_api_key == "sk-test-123"
    assert overridden.embedding_model == "text-embedding-3-large"
    assert overridden.embedding_dimensions == 3072
    assert overridden.chunk_size_tokens == 400
    assert overridden.chunk_overlap_tokens == 60
    assert overridden.embedding_timeout_seconds == 15.5


def test_retrieval_settings_defaults_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    defaults = Settings(_env_file=None)
    assert defaults.top_k_runbooks == 3
    assert defaults.top_k_incidents == 2
    assert defaults.min_score == 0.35
    assert defaults.query_max_chars == 2000

    monkeypatch.setenv("INVESTIGATION_TOP_K_RUNBOOKS", "5")
    monkeypatch.setenv("INVESTIGATION_TOP_K_INCIDENTS", "4")
    monkeypatch.setenv("INVESTIGATION_MIN_SCORE", "0.75")
    monkeypatch.setenv("INVESTIGATION_QUERY_MAX_CHARS", "1500")

    overridden = Settings(_env_file=None)
    assert overridden.top_k_runbooks == 5
    assert overridden.top_k_incidents == 4
    assert overridden.min_score == 0.75
    assert overridden.query_max_chars == 1500


def test_llm_settings_defaults_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    defaults = Settings(_env_file=None)
    assert defaults.llm_model == ""
    assert defaults.llm_timeout_seconds == 30.0
    assert defaults.confidence_strong_threshold == 0.6

    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("INVESTIGATION_LLM_TIMEOUT_SECONDS", "45.0")
    monkeypatch.setenv("INVESTIGATION_CONFIDENCE_STRONG_THRESHOLD", "0.7")

    overridden = Settings(_env_file=None)
    assert overridden.llm_model == "gpt-4o-mini"
    assert overridden.llm_timeout_seconds == 45.0
    assert overridden.confidence_strong_threshold == 0.7


def test_evidence_settings_defaults_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    defaults = Settings(_env_file=None)
    assert defaults.processing_url == "http://localhost:8002"
    assert defaults.processing_internal_service_secret == ""
    assert defaults.evidence_http_timeout_seconds == 5.0
    assert defaults.evidence_http_retries == 1
    assert defaults.evidence_max_issues == 5

    monkeypatch.setenv("INVESTIGATION_PROCESSING_URL", "http://processing.internal:8002")
    monkeypatch.setenv("PROCESSING_INTERNAL_SERVICE_SECRET", "super-secret-value")
    monkeypatch.setenv("INVESTIGATION_EVIDENCE_HTTP_TIMEOUT_SECONDS", "8.5")
    monkeypatch.setenv("INVESTIGATION_EVIDENCE_HTTP_RETRIES", "2")
    monkeypatch.setenv("INVESTIGATION_EVIDENCE_MAX_ISSUES", "7")

    overridden = Settings(_env_file=None)
    assert overridden.processing_url == "http://processing.internal:8002"
    assert overridden.processing_internal_service_secret == "super-secret-value"
    assert overridden.evidence_http_timeout_seconds == 8.5
    assert overridden.evidence_http_retries == 2
    assert overridden.evidence_max_issues == 7


def test_mcp_settings_optional_and_parse_uuids(monkeypatch: pytest.MonkeyPatch) -> None:
    defaults = Settings(_env_file=None)
    assert defaults.mcp_workspace_id is None
    assert defaults.mcp_project_id is None

    monkeypatch.setenv("MCP_WORKSPACE_ID", "")
    monkeypatch.setenv("MCP_PROJECT_ID", "   ")
    empty = Settings(_env_file=None)
    assert empty.mcp_workspace_id is None
    assert empty.mcp_project_id is None

    workspace_id = uuid4()
    project_id = uuid4()
    monkeypatch.setenv("MCP_WORKSPACE_ID", str(workspace_id))
    monkeypatch.setenv("MCP_PROJECT_ID", str(project_id))

    configured = Settings(_env_file=None)
    assert configured.mcp_workspace_id == workspace_id
    assert configured.mcp_project_id == project_id
