.DEFAULT_GOAL := help

.PHONY: help up down build restart ps logs \
        backend-dev backend-check \
        db-migrate db-current db-check

help: ## List available tasks
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  %-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ---------------------------------------------------------------------------
# Docker Compose
# ---------------------------------------------------------------------------

up: ## Build and start all services
	docker compose up --build --detach --wait

down: ## Stop and remove containers
	docker compose down

build: ## Build Docker images
	docker compose build

restart: ## Restart all services
	docker compose restart

ps: ## Display service status
	docker compose ps

logs: ## Follow service logs
	docker compose logs --follow

# ---------------------------------------------------------------------------
# Backend
# ---------------------------------------------------------------------------

backend-dev: ## Start the local FastAPI development server
	cd backend && uv run --locked uvicorn backend.main:app --reload

backend-check: ## Run backend quality checks
	$(MAKE) -C backend check

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

db-migrate: ## Apply database migrations
	docker compose run --rm backend alembic upgrade head

db-current: ## Display the current database revision
	docker compose run --rm backend alembic current

db-check: ## Check database schema consistency
	docker compose run --rm backend alembic check
