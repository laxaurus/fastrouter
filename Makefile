# LLM Router Makefile
# Auto-detects docker compose (v2) or docker-compose (v1)

DOCKER_COMPOSE := $(shell if docker compose version >/dev/null 2>&1; then echo "docker compose"; else echo "docker-compose"; fi)

.PHONY: help build up down logs test test-unit test-integration test-e2e clean

help: ## Show this help
	@echo "Docker Compose: $(DOCKER_COMPOSE)"
	@echo "Available commands:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'

build: ## Build all Docker images
	$(DOCKER_COMPOSE) build

up: ## Start all services
	$(DOCKER_COMPOSE) up -d

up-logs: ## Start all services with logs
	$(DOCKER_COMPOSE) up

down: ## Stop all services
	$(DOCKER_COMPOSE) down

down-volumes: ## Stop all services and remove volumes
	$(DOCKER_COMPOSE) down -v

logs: ## View logs
	$(DOCKER_COMPOSE) logs -f

logs-backend: ## View backend logs
	$(DOCKER_COMPOSE) logs -f backend

logs-frontend: ## View frontend logs
	$(DOCKER_COMPOSE) logs -f frontend

logs-litellm: ## View LiteLLM logs
	$(DOCKER_COMPOSE) logs -f litellm-proxy

shell-backend: ## Open shell in backend container
	$(DOCKER_COMPOSE) exec backend bash

shell-frontend: ## Open shell in frontend container
	$(DOCKER_COMPOSE) exec frontend sh

shell-db: ## Open PostgreSQL shell
	$(DOCKER_COMPOSE) exec postgres psql -U postgres -d llm_router

migrate: ## Run database migrations
	$(DOCKER_COMPOSE) exec backend alembic upgrade head

makemigrations: ## Create new migration
	$(DOCKER_COMPOSE) exec backend alembic revision --autogenerate -m "$(message)"

pull-models: ## Pull Ollama models
	$(DOCKER_COMPOSE) exec ollama ollama pull llama3.2
	$(DOCKER_COMPOSE) exec ollama ollama pull qwen2.5

db-backup: ## Backup database
	$(DOCKER_COMPOSE) exec postgres pg_dump -U postgres llm_router > backup_$(shell date +%Y%m%d_%H%M%S).sql

db-restore: ## Restore database (make db-restore file=backup.sql)
	cat $(file) | $(DOCKER_COMPOSE) exec -T postgres psql -U postgres -d llm_router

test: ## Run all tests
	$(MAKE) test-unit
	$(MAKE) test-integration

test-unit: ## Run unit tests
	cd backend && python -m pytest ../tests/unit -v

test-integration: ## Run integration tests
	cd backend && python -m pytest ../tests/integration -v

test-e2e: ## Run E2E tests (requires services to be running)
	cd tests && npm install && npx playwright test

test-e2e-ui: ## Run E2E tests with UI
	cd tests && npx playwright test --ui

clean: ## Clean up Docker resources
	$(DOCKER_COMPOSE) down -v --remove-orphans
	docker system prune -f

dev-backend: ## Run backend locally (requires dependencies)
	cd backend && uvicorn main:app --reload --port 8000

dev-frontend: ## Run frontend locally (requires dependencies)
	cd frontend && npm start

install-dev: ## Install development dependencies
	cd backend && pip install -r requirements.txt
	cd frontend && npm install
	cd tests && npm install

format: ## Format Python code
	cd backend && black . --line-length 100

lint: ## Lint Python code
	cd backend && flake8 . --max-line-length 100 --extend-ignore E203

typecheck: ## Type check Python code
	cd backend && mypy . --ignore-missing-imports
