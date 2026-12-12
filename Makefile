.PHONY: up down up-dev down-dev logs ps rebuild migrate psql test reset-db setup-dev lint typecheck lint-web format-web typecheck-web

COMPOSE = docker compose
COMPOSE_DEV = $(COMPOSE) -f docker-compose.yml -f docker-compose.dev.yml

## Start all services (uses COMPOSE_PROFILES from .env)
up:
	$(COMPOSE) up -d

## Stop and remove containers (volumes preserved)
down:
	$(COMPOSE) down

## Start all services including dev overrides (e.g. kafka-ui)
up-dev:
	$(COMPOSE_DEV) up -d

## Stop and remove containers started with dev overrides (volumes preserved)
down-dev:
	$(COMPOSE_DEV) down

## Tail logs for all running services
logs:
	$(COMPOSE) logs -f

## Show running container status
ps:
	$(COMPOSE) ps

## Rebuild all images without cache
rebuild:
	$(COMPOSE) build --no-cache

## Run database migrations manually
migrate:
	$(COMPOSE) run --rm migrate

## Open a psql shell on the postgres container
psql:
	$(COMPOSE) exec postgres psql -U faultline

## Run pytest inside each backend service container
test:
	$(COMPOSE) exec control-plane pytest tests/
	$(COMPOSE) exec ingestion pytest tests/
	$(COMPOSE) exec processing-api pytest tests/

## ⚠️  Destroy ALL data (drops postgres volume) and restart infra
reset-db:
	@echo "⚠️  WARNING: This will DELETE all data in the Postgres volume."
	@echo "Press Ctrl+C to cancel or Enter to continue..."
	@read _confirm
	$(COMPOSE) down -v
	$(COMPOSE) up -d postgres

## Create root .venv and install all services + dev tools (ruff, pyright)
setup-dev:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install \
		-e "./libs/faultline-auth[dev]" \
		-e "./libs/events[dev]" \
		-e "./sdk/python[dev]" \
		-e "./services/alerting[dev]" \
		-e "./services/control-plane[dev]" \
		-e "./services/gateway[dev]" \
		-e "./services/incident[dev]" \
		-e "./services/ingestion[dev]" \
		-e "./services/processing[dev]"

## Run Ruff lint and format checks across the repo
lint:
	@if [ ! -x .venv/bin/ruff ]; then $(MAKE) setup-dev; fi
	.venv/bin/ruff check .
	.venv/bin/ruff format --check .

## Run Pyright type checking across all services
typecheck:
	@if [ ! -x .venv/bin/pyright ]; then $(MAKE) setup-dev; fi
	@set -e; for target in libs/events libs/faultline-auth sdk/python services/alerting services/control-plane services/gateway services/incident services/ingestion services/processing; do \
		echo "=== Pyright: $$target ==="; \
		(cd "$$target" && "$(CURDIR)/.venv/bin/pyright" --pythonpath "$(CURDIR)/.venv/bin/python"); \
	done

## Run ESLint on the frontend
lint-web:
	cd frontend && npm run lint

## Check Prettier formatting on the frontend
format-web:
	cd frontend && npm run format:check

## Run TypeScript type checking on the frontend
typecheck-web:
	cd frontend && npm run typecheck
