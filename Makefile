SHELL := /bin/bash

.PHONY: fmt lint tests tests-live docs-check serve-docs

fmt:
	@echo "Running formatter ..."
	venv/bin/black .

lint:
	@echo "Running linters ..."
	ruff check .
	black . --check

tests:
	@echo "Running tests ..."
	venv/bin/pytest -q

tests-live:
	@echo "Running live provider integration tests ..."
	venv/bin/pytest -m live_provider tests/test_integration.py

docs-check:
	@echo "Checking documentation build ..."
	mkdocs build --strict

serve-docs:
	mkdocs serve
