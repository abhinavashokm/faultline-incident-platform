# Development

## Linting

This repository uses **Ruff** (linting and formatting) and **Pyright** (static type checking in `basic` mode).

### Quick Start (Makefile)

From the repository root, you can set up a single shared `.venv` and run Ruff or Pyright across all services:

```bash
# First-time setup (creates .venv and installs all services + dev tools)
make setup-dev

# Run Ruff lint + format checks
make lint

# Run Pyright across libs/faultline-auth and all services
make typecheck
```

### Local Environment Strategy

`make setup-dev` creates a **single `.venv` at the repository root** for local linting, type checking, and IDE diagnostics rather than separate per-service virtual environments:

- **Runtime & CI remain isolated per service:** Docker Compose builds each service in its own container, and `.github/workflows/backend.yml` / `.github/workflows/frontend.yml` run CI checks.
- **Note:** `services/investigation` is not yet included in `make setup-dev` or `make typecheck` in `Makefile`.
- **Compatible dependencies:** All services currently share compatible dependency bounds (e.g., `fastapi>=0.115`, `sqlalchemy[asyncio]>=2.0`, `pydantic>=2.0`), so one root `.venv` avoids 7 separate local setups on every fresh clone.
- **Per-service resolution:** `make typecheck` `cd`s into each service directory before running `pyright`, so each service's `pyproject.toml` (`[tool.pyright]`) and `app/` package resolve cleanly.
- **When to split:** If two services ever require conflicting versions of the same dependency, switch to per-service `.venv`s (e.g., `services/<name>/.venv`).

### Ruff (Repo Root)

Ruff is configured once at the repository root in `ruff.toml`.

```bash
# Check lint rules across the monorepo
ruff check .

# Auto-fix safe lint issues
ruff check --fix .

# Check formatting
ruff format --check .

# Format files
ruff format .
```

### Pyright (Per Service)

Pyright is configured per service (and for `libs/faultline-auth`) in each `pyproject.toml` under `[tool.pyright]`. Run it from the target directory after installing its `dev` dependencies (plus local `libs/faultline-auth` and `libs/events` where used):

```bash
# Example for a service (e.g., services/control-plane)
cd services/control-plane
pip install ../../libs/faultline-auth ../../libs/events
pip install -e ".[dev]"
pyright
```

### Pre-commit

Pre-commit runs Ruff (`ruff-check --fix` and `ruff-format`) on staged Python files:

```bash
pip install pre-commit
pre-commit install

# Optional: run against all files
pre-commit run --all-files
```

## Frontend linting

The `frontend/` Next.js app uses **ESLint** (`eslint-config-next`), **Prettier**, and **TypeScript** (`tsc --noEmit`).

From `frontend/` (after `npm install`):

```bash
# Run ESLint
npm run lint

# Auto-fix ESLint issues
npm run lint:fix

# Check Prettier formatting
npm run format:check

# Format files with Prettier
npm run format

# Run TypeScript type checking
npm run typecheck
```

Or from the repository root using the `Makefile`:

```bash
make lint-web
make format-web
make typecheck-web
```
