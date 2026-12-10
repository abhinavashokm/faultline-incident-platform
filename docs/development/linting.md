# Development

## Linting

This repository uses **Ruff** (linting and formatting) and **Pyright** (static type checking in `basic` mode).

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
