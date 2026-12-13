# AGENTS.md

## Local Guardrails & CI Parity

Run these commands from the repository root before opening or updating a pull request. They mirror the checks enforced in `.pre-commit-config.yaml` and `.github/workflows/make_test_ebook.yaml`:

```bash
# Run all configured pre-commit hooks (formatting, linting, spelling, file hygiene)
pre-commit run --all-files

# Python linting (Ruff: E, F, W, PLW1510; E501 ignored)
ruff check .

# Python formatting (Black)
black . --check

# Spell check (configured via typos.toml)
typos

# Hermetic test suite (deselects corpus, live_provider, and pdf_route_ci markers)
pytest -q
```

You can also run the combined lint and format check via:

```bash
make lint
```
