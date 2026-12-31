# Faultline Investigation Service

Incident investigation, RAG knowledge indexing, and LLM analysis service for Faultline.

## Endpoints

- `GET /healthz`: Liveness probe (does not check external dependencies).
- `GET /readyz`: Readiness probe (verifies PostgreSQL connectivity).
- `POST /api/v1/projects/{project_id}/incidents/{incident_id}/investigations`: Queue an async incident investigation (`202 Accepted`).
- `GET /api/v1/projects/{project_id}/incidents/{incident_id}/investigations/latest`: Fetch the latest investigation, evidence items, and recommendations.
- `GET /api/v1/projects/{project_id}/incidents/{incident_id}/investigations/solution`: Fetch the saved resolved-incident solution from the knowledge base.
- `PUT /api/v1/projects/{project_id}/incidents/{incident_id}/investigations/solution`: Create or update a resolved-incident solution in the knowledge base.
- `GET /api/v1/projects/{project_id}/runbooks`: List indexed runbooks for a project.
- `POST /api/v1/projects/{project_id}/runbooks`: Create and index a runbook (`201 Created`).
- `GET /api/v1/projects/{project_id}/runbooks/{document_id}`: Fetch a runbook and its content.
- `PUT /api/v1/projects/{project_id}/runbooks/{document_id}`: Update and re-index a runbook.
- `DELETE /api/v1/projects/{project_id}/runbooks/{document_id}`: Delete a runbook and its embedded chunks (`204 No Content`).

## MCP Server

A local stdio MCP server (`python -m app.mcp_server.server`) exposes two read tools backed by the Processing service: `list_issues` and `get_issue_details`. External MCP integrations (Grafana Loki, Prometheus, GitHub) and human-approved remediation workflows are not implemented yet.

## Environment Variables

Configure via environment variables or `services/investigation/.env` (see `.env.example`):

- `INVESTIGATION_DATABASE_URL`: Async PostgreSQL connection URL (e.g., `postgresql+asyncpg://faultline:faultline@postgres:5432/investigation`).
- `INVESTIGATION_DATABASE_SCHEMA`: PostgreSQL schema name (default: `investigation`).
- `INVESTIGATION_DB_POOL_SIZE`: SQLAlchemy async pool size (default: `5`).
- `INVESTIGATION_DB_MAX_OVERFLOW`: SQLAlchemy async pool max overflow (default: `10`).
- `INVESTIGATION_SERVICE_PORT`: HTTP port for the service (default: `8005`).
- `INVESTIGATION_LOG_LEVEL`: Logging level (default: `INFO`).
- `INVESTIGATION_OPENAI_API_KEY`: OpenAI API key for embeddings and LLM analysis (also accepts `OPENAI_API_KEY`).
- `INVESTIGATION_EMBEDDING_MODEL`: Embedding model name (default: `text-embedding-3-small`, `1536` dimensions).
- `INVESTIGATION_LLM_MODEL`: LLM model name (default: empty in code; `gpt-4o-mini` in `.env.example`).
- `INVESTIGATION_PROCESSING_URL`: Processing API base URL.
- `PROCESSING_INTERNAL_SERVICE_SECRET`: Shared secret matching Processing's `INTERNAL_SERVICE_SECRET` (required at startup).
- `INVESTIGATION_WORKER_ENABLED`: Enable in-process background investigation worker (default: `true`).
- `AUTH_PROVIDER`: Shared `faultline-auth` provider (`jwks` or `static`).
- `AUTH_JWKS_URL`: JWKS endpoint URL when `AUTH_PROVIDER=jwks`.
- `AUTH_ISSUER`: Expected JWT `iss` claim.
- `AUTH_AUDIENCE`: Expected JWT `aud` claim.

## Run Locally

From the repository root:

```sh
python3.12 -m venv services/investigation/.venv
services/investigation/.venv/bin/python -m pip install -e libs/faultline-auth -e "services/investigation[dev]"
services/investigation/.venv/bin/python -m uvicorn app.main:app --app-dir services/investigation --port 8005
```

## Run in Docker

```sh
docker build -f services/investigation/Dockerfile -t faultline-investigation .
docker run --rm --env-file services/investigation/.env -p 8005:8005 faultline-investigation
```

Or via Docker Compose:

```sh
docker compose --profile backend up -d --build investigation
```

## Run Tests

```sh
services/investigation/.venv/bin/pytest services/investigation/tests/
```

## Seed Sample Knowledge

> **Note:** The documents in `services/investigation/seed_data/knowledge/` (5 runbooks and 3 resolved incidents) are **seeded sample data** for local development and testing.

Run the idempotent seed script against a target workspace and project (requires PostgreSQL and `INVESTIGATION_OPENAI_API_KEY` / `OPENAI_API_KEY`):

```sh
.venv/bin/python services/investigation/scripts/seed_knowledge.py \
  --workspace-id <WORKSPACE_UUID> \
  --project-id <PROJECT_UUID>
```
