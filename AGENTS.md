# Repository Guidelines

This repository implements the DPP Freshness Notary CLI and supporting library.

## Project Structure & Module Organization
- `src/dpp_freshness_notary/` contains the Python package (CLI, stamping, verification, hashing, and Sigstore helpers).
- `tests/` holds pytest tests and fixtures.
- `dpp/` is the default output location for signed DPP artifacts (`<uid>/versions/`, `latest.json`, `chain.json`).
- `pending/<uid>/dpp.json` is the expected input layout for CI stamping.
- `.github/workflows/` contains automation for stamping and signing.

## Build, Test, and Development Commands
```bash
# Create env and install dev deps
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Lint, format, type-check
ruff check src/ tests/
ruff format src/ tests/
mypy src/

# Tests
pytest
pytest --cov=dpp_freshness_notary --cov-report=term-missing

# CLI sanity check
dpp-notary --version
```

## Coding Style & Naming Conventions
- Python 3.11+ only; use type hints and keep mypy strict.
- Formatting and linting are enforced via Ruff; line length is 100.
- Prefer `snake_case` for modules/functions and `PascalCase` for classes.
- Test files/functions follow `test_*.py` and `test_*` naming (per pytest config).

## Testing Guidelines
- Use pytest with fixtures from `tests/conftest.py`.
- Favor temporary directories for artifacts; unit tests typically pass `sign=False` to avoid external cosign calls.
- Add coverage for new logic in `stamp`, `verify`, and hashing/canonicalization helpers.

## Commit & Pull Request Guidelines
- There is no established commit convention yet (no git history). Keep messages concise and imperative (e.g., `Add chain update for duplicates`).
- CI automation uses a `notary:` prefix for its own commits; avoid squashing those.
- PRs should include: summary, tests run, and any required configuration changes. Link related issues when applicable.

## Security & Configuration Tips
- Signing requires the `cosign` CLI and an OIDC identity; use `--no-sign` for local-only tests.
- Avoid committing secrets; CI relies on GitHub OIDC and the repo token for signing.
