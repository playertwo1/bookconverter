# AGENTS.md

Local guardrail and CI parity instructions for `bookconverter`. Run these checks before opening or updating a pull request.

## Pre-commit Hooks

Run all configured pre-commit checks (matches `.pre-commit-config.yaml` and CI):

```bash
pre-commit run --all-files
```

## Linting & Formatting

Tool versions are pinned in `.github/workflows/make_test_ebook.yaml` and `.pre-commit-config.yaml` (`ruff==0.17.6`, `black==26.10.1`):

```bash
make lint
# Equivalent commands:
ruff check .
black . --check
```

To auto-format with Black:

```bash
make fmt
```

## Spell Check

Uses the repository's `typos.toml` configuration (matching `crate-ci/typos@v1.16.6` in CI):

```bash
typos --config ./typos.toml
```

## Tests

The default pytest selection in `pyproject.toml` is hermetic (`-m 'not corpus and not live_provider and not pdf_route_ci'`), requiring no network access or API keys:

```bash
make tests
# Or directly:
pytest -q
```

### Opt-in Pytest Markers

- **`live_provider`** — Calls real translation providers (requires API keys and network access):
  ```bash
  make tests-live
  # Or directly:
  pytest -m live_provider tests/test_integration.py
  ```
- **`corpus`** — Runs the 45-book `./epub-sample` offline acceptance gate:
  ```bash
  pytest -m corpus
  ```
- **`pdf_route_ci`** — Runs the end-to-end PDF extraction/translation/export smoke test (requires optional `pdf` dependencies and Pandoc):
  ```bash
  pytest -m pdf_route_ci tests/test_ci_pdf_route_smoke.py
  ```

## Documentation Check

Validates `docs/` links and navigation strictly (matches the `docs-check` CI job using `mkdocs-material==9.7.7`):

```bash
make docs-check
# Or directly:
mkdocs build --strict
```

## Package Build & Metadata Check

Verifies sdist/wheel packaging and PyPI metadata locally (matches the `build` job in `.github/workflows/release.yaml` using `build==1.6.1` and `twine==7.0.0`):

```bash
pip install build==1.6.1 twine==7.0.0
python -m build
twine check dist/*
```

## Windows GUI Build and Smoke

Reproduces the portable Windows GUI build and offline smoke checks from `.github/workflows/windows-gui.yml` (PowerShell on Windows):

```powershell
# Build release_dist\BookConverter-<Version>-Windows-x64.zip in a fresh .venv-winbuild
./tools/windows_gui/build.ps1

# Run the offline CLI smoke test against an unpacked BookConverter folder
python tools/windows_gui/smoke.py <path-to-unpacked-BookConverter>

# Or run the same offline smoke test directly against source (cross-platform)
python tools/windows_gui/smoke.py --source

# Run the packaged Windows GUI self-test
.\BookConverter.exe --selftest
```
