.PHONY: generate setup setup-backend setup-frontend setup-precommit \
        dev-backend dev-frontend dev-worker test test-backend test-frontend \
        lint lint-backend lint-frontend lint-all \
        db-up db-down db-reset db-logs db-psql \
        db-migrate db-migrate-check db-migrate-down bootstrap-backend

REVISION ?= -1
TEST_DATABASE_URL ?= postgresql+psycopg://talipot:talipot_dev@localhost:5433/talipot_test

generate:
	npx @redocly/cli lint contracts/openapi.yaml
	cd backend && uv run datamodel-codegen \
		--input ../contracts/openapi.yaml \
		--input-file-type openapi \
		--output talipot/schemas/generated/models.py \
		--disable-timestamp \
		--output-model-type pydantic_v2.BaseModel
	cd frontend && npx orval --config orval.config.ts

db-up:
	docker compose up -d --wait db

db-down:
	docker compose down

db-reset:
	docker compose down -v

db-logs:
	docker compose logs -f db

db-psql:
	docker compose exec db psql -U talipot -d talipot

db-migrate:
	cd backend && uv run alembic upgrade head

db-migrate-check:
	cd backend && DATABASE_URL="$(TEST_DATABASE_URL)" uv run python -m talipot.core.release_checks
	cd backend && DATABASE_URL="$(TEST_DATABASE_URL)" uv run alembic upgrade head
	cd backend && DATABASE_URL="$(TEST_DATABASE_URL)" uv run alembic check

db-migrate-down:
	cd backend && uv run alembic downgrade $(REVISION)

bootstrap-backend:
	cd backend && uv run alembic upgrade head
	cd backend && uv run python -m talipot.services.bootstrap $(ARGS)

setup: setup-backend setup-frontend

setup-backend:
	cd backend && uv sync

setup-frontend:
	cd frontend && npm install

setup-precommit:
	cd backend && uv run pre-commit install

# Linters also run automatically via pre-commit hooks on `git commit`.
lint-backend:
	cd backend && uv run ruff check .
	cd backend && uv run ruff format --check .

lint-frontend:
	cd frontend && npm run lint
	cd frontend && npm run typecheck
	cd frontend && npm run format:check

lint: lint-backend lint-frontend

# Run every pre-commit hook against the whole tree (not just staged files).
lint-all:
	cd backend && uv run pre-commit run --all-files

dev-backend:
	cd backend && uv run uvicorn talipot.main:app --reload

dev-frontend:
	cd frontend && npm run dev

dev-worker:
	cd backend && uv run python -m talipot.workers.main

test-backend:
	cd backend && uv run pytest

coverage-backend:
	cd backend && uv run pytest -m "not performance" \
		--cov=talipot --cov-report=term-missing --cov-report=json:coverage.json \
		--cov-fail-under=85
	cd backend && uv run python ../scripts/check-backend-coverage.py coverage.json

coverage-backend-security:
	cd backend && uv run pytest -m "not performance" \
		--cov=talipot.core.security --cov=talipot.core.rbac \
		--cov=talipot.services.auth --cov=talipot.services.api_keys \
		--cov=talipot.services.ingestion --cov=talipot.services.embeddings \
		--cov=talipot.services.parsers --cov=talipot.services.retrieval \
		--cov-report=term-missing --cov-report=json:coverage-scoped.json
	cd backend && uv run python ../scripts/check-backend-coverage.py coverage-scoped.json

test-frontend:
	cd frontend && npm run test

test: test-backend test-frontend
