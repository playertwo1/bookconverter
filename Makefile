SHELL := /bin/bash

fmt:
	@echo "Running formatter ..."
	venv/bin/black .

.PHONY: lint
lint:
	@echo "Running linter and format check ..."
	ruff check .
	black . --check

.PHONY:tests
tests:
	@echo "Running tests ..."
	venv/bin/pytest tests/test_integration.py

serve-docs:
	mkdocs serve
