.DEFAULT_GOAL := default

.PHONY: default sync \
		lint lint-fix format format-check typecheck \
        test-unit test-integration test-celery test-lifecycle test-workflow test-api test-observability coverage \
        secrets secrets-audit audit \
        check hooks

default: ## List available tasks
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  %-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------

sync: ## Synchronize dependencies
	uv sync --locked

# ---------------------------------------------------------------------------
# Code quality
# ---------------------------------------------------------------------------

lint: ## Check code with Ruff
	uv run --locked ruff check .

lint-fix: ## Check and fix code with Ruff
	uv run --locked ruff check --fix .

format: ## Format code with Ruff
	uv run --locked ruff format .

format-check: ## Check code formatting
	uv run --locked ruff format --check .

typecheck: ## Check types with Pyright
	uv run --locked pyright

# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

test-unit: ## Run unit tests
	uv run --locked pytest -m unit

test-integration: ## Run infrastructure integration tests
	uv run --locked pytest -m integration

test-celery: ## Run distributed Celery integration tests
	uv run --locked pytest tests/integration/test_celery_integration.py -v

test-lifecycle: ## Run persistent job lifecycle integration tests
	uv run --locked pytest tests/integration/test_job_processing.py -v

test-workflow: ## Run distributed document workflow tests
	uv run --locked pytest tests/integration/test_workflow_e2e.py -v

test-api: ## Run REST API unit and integration tests
	uv run --locked pytest \
		tests/unit/test_api.py \
		tests/integration/test_api_queries.py \
		tests/integration/test_api_workflow.py \
		-v

test-observability: ## Run observability unit and integration tests
	uv run --locked pytest \
		tests/unit/test_logging.py \
		tests/unit/test_request_middleware.py \
		tests/unit/test_readiness.py \
		tests/integration/test_observability.py \
		-v

coverage: ## Run tests with coverage
	uv run --locked pytest --cov --cov-report=term-missing

# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------

secrets: ## Check repository for new secrets
	cd .. && uv run --project backend --locked pre-commit run --config backend/.pre-commit-config.yaml detect-secrets --all-files

secrets-audit: ## Audit the secrets baseline
	cd .. && uv run --project backend --locked detect-secrets audit backend/.secrets.baseline

audit: ## Audit dependencies for vulnerabilities
	uv run --locked pip-audit

# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

check: lint format-check typecheck coverage ## Run all deterministic code quality checks

# ---------------------------------------------------------------------------
# Pre-commit
# ---------------------------------------------------------------------------

hooks: ## Run repository pre-commit hooks
	cd .. && uv run --project backend --locked pre-commit run --config backend/.pre-commit-config.yaml --all-files
