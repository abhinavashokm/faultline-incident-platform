# Faultline Investigation Service

Service skeleton for incident investigation and evidence analysis in Faultline.

## Endpoints

- `GET /healthz`: Liveness probe (does not check external dependencies).
- `GET /readyz`: Readiness probe (verifies PostgreSQL connectivity).

## Environment Variables

Configure via environment variables or `services/investigation/.env` (see `.env.example`):

- `INVESTIGATION_DATABASE_URL`: Async PostgreSQL connection URL (e.g., `postgresql+asyncpg://faultline:faultline@postgres:5432/investigation`).
- `INVESTIGATION_DATABASE_SCHEMA`: PostgreSQL schema name (default: `investigation`).
- `INVESTIGATION_DB_POOL_SIZE`: SQLAlchemy async pool size (default: `5`).
- `INVESTIGATION_DB_MAX_OVERFLOW`: SQLAlchemy async pool max overflow (default: `10`).
- `INVESTIGATION_SERVICE_PORT`: HTTP port for the service (default: `8005`).
- `INVESTIGATION_LOG_LEVEL`: Logging level (default: `INFO`).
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
