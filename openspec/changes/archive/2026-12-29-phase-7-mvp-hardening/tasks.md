# Tasks

## 1. Database and Alembic Verification

- [x] 1.1 Add a disposable PostgreSQL migration test that upgrades from base,
  verifies the `vector` extension, HNSW `vector_cosine_ops`, GIN `content_tsv`,
  tenant-leading, unique, and partial indexes, then downgrades to base; verify
  with `TEST_DATABASE_URL=<disposable-url> cd backend && uv run pytest
  tests/test_migration_release.py -q`.
- [x] 1.2 Add a migration safety guard that refuses release checks when the
  configured database is not explicitly disposable and add its failure-path
  test; verify with `cd backend && uv run pytest tests/test_migration_release.py
  -q` using both an accepted test URL and a rejected production-like URL.
- [x] 1.3 Add a migration verification command or Make target that runs
  `alembic check` against the disposable database and documents the exact
  upgrade/downgrade commands; verify with `make db-migrate-check` and
  `git diff --check`.

## 2. Backend Security, Failure, and Performance Tests

- [x] 2.1 Add shared synthetic two-tenant release fixtures for owner, admin,
  editor, viewer, read/ingest/revoked/expired API keys, ACL labels, collections,
  documents, chunks, and ingestion states; verify fixture isolation with
  `cd backend && uv run pytest tests/test_release_tenant_fixtures.py -q`.
- [x] 2.2 Add parametrized cross-tenant and RBAC tests for every tenant-owned
  resource family, including list omission, `404` identifier behavior, search,
  hard-delete, metadata/content separation, API-key scope, and MCP access; verify
  with `cd backend && uv run pytest tests/test_release_tenant_isolation.py -q`.
- [x] 2.3 Add failure-injection tests for database, model loading, storage
  read/write, parser timeout/crash, worker mid-job exit, key revocation, and
  audit persistence; assert stable errors, rollback/fencing, redaction, and no
  partial `ready` state; verify with `cd backend && uv run pytest
  tests/test_release_failure_injection.py -q`.
- [x] 2.4 Add the release-sized retrieval dataset generator and performance
  harness for five tenants, 1,000 documents, and 10,000 chunks, including
  top-20 rerank-off/on p95 measurements and sanitized JSON output; verify with
  `cd backend && uv run pytest -m performance
  tests/performance/test_release_retrieval.py -q`.
- [x] 2.5 Add `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` assertions for vector,
  keyword, and selective ACL queries, checking tenant/ACL predicates and
  relevant index plans; verify with the performance command from 2.4 and retain
  the generated plan summary without query content.
- [x] 2.6 Add backend coverage configuration for the 85% overall threshold and
  90% auth/authorization, ingestion, and retrieval thresholds; verify with
  `cd backend && uv run pytest --cov=talipot --cov-report=term-missing
  --cov-fail-under=85` plus the scoped threshold command.
- [x] 2.7 Add `security/dependency-exceptions.yaml`, the Pillow exception ADR,
  and a validator that requires exact package/CVE/version matching, Engineering
  Lead ownership, 2026-12-29 approval, 2027-03-29 review, rationale, and
  compensating controls; verify with `cd backend && uv run python
  ../scripts/validate-security-exceptions.py`.

## 3. Frontend E2E Coverage

- [x] 3.1 Add Playwright dependencies, configuration, synthetic environment
  setup, and safe artifact redaction; verify with `cd frontend && npm install`
  and `npx playwright --version`.
- [x] 3.2 Add E2E coverage for bootstrap, invitation acceptance, collection
  creation, upload through `ready`, search/citation inspection, API-key
  creation/one-time display, MCP configuration, and role-denied paths; verify
  with `cd frontend && npx playwright test e2e --reporter=line`.
- [x] 3.3 Add E2E assertions for loading, empty, error, forbidden, expired
  session, mutation-pending, and cross-tenant states without persisting secrets
  in browser storage or artifacts; verify with the Playwright suite and an
  artifact scan that contains no API key, CSRF token, or document content.
- [x] 3.4 Add frontend coverage configuration with a 75% component threshold and
  ensure E2E setup uses generated API contracts where client code is involved;
  verify with `cd frontend && npm run test -- --coverage` and
  `cd frontend && npm run typecheck`.

## 4. Release Automation and Container Hardening

- [x] 4.1 Add hardened backend and frontend production image definitions,
  `.dockerignore` files, non-root runtime users, health checks, minimal runtime
  contents, and explicit writable mounts; verify with `docker build` for both
  images and a non-root smoke check.
- [x] 4.2 Add PR CI workflow jobs for `make generate` with a clean generated
  diff, backend/frontend lint and tests, frontend build, migration checks,
  dependency scans, secret scans, and coverage thresholds; verify workflow YAML
  parses and each referenced command exists in `Makefile`, package scripts, or
  checked-in scripts.
- [x] 4.3 Add nightly/release CI jobs for Playwright, model smoke, performance
  and `EXPLAIN` checks, image builds, Trivy scans, and full security scans;
  verify workflow YAML parses and the jobs expose sanitized failure artifacts.
- [x] 4.4 Make CI dependency scanning run normally while applying only the
  structured Pillow exception, and fail on expired/malformed/broader findings;
  verify with a passing fixture for the approved finding and failing fixtures
  for expiry, package mismatch, and an unrelated CVE.
- [x] 4.5 Update `docs/testing-strategy.md`, `docs/security.md`,
  `docs/mvp-roadmap.md`, and the release runbook with the new commands, gate
  ownership, exception expiry, container assumptions, and evidence policy;
  verify all documented commands are executable or explicitly marked
  environment-dependent with `git diff --check`.

## 5. Verification

- [x] 5.1 Run contract lint and generation, then verify generated files are clean
  with `make generate` and `git diff --exit-code -- contracts/openapi.yaml
  backend/talipot/schemas/generated/models.py frontend/src/api/generated/index.ts`.
  Generation is idempotent after the timestamp header was disabled; the local
  branch diff contains that intentional generated-header change.
- [x] 5.2 Run backend lint/format, frontend lint/typecheck/format, backend and
  frontend tests, and the frontend production build; verify with `make lint`,
  `make test`, and `cd frontend && npm run build`.
- [x] 5.3 Run PostgreSQL-backed migration checks, the release security/failure
  tests, and the non-slow integration suite; record the exact database image and
  test database in the release report, verifying with `make db-migrate-check`
  and `cd backend && uv run pytest -m "not slow"`.
- [x] 5.4 Run `npm audit`, `pip-audit`, Gitleaks, and Trivy; retain raw finding
   visibility, document the approved Pillow exception only, and record tool
   availability/failures in `docs/release/phase-7-verification.md`. Gitleaks
   and Trivy are unavailable in this environment and remain release gaps.
- [x] 5.5 Review the complete diff for tenant/RBAC enforcement, secret
  redaction, generated-file parity, migration safety, transaction behavior,
  pagination/limits, error envelopes, and observability; verify with
  `git diff --check`, `openspec validate --strict`, and a documented review
  checklist in the release report.

## Workflow follow-up

- Ask for review of the completed implementation and verification report.
- Run `openspec verify-change` for `phase-7-mvp-hardening`.
- Archive the change only after all required gates and review findings are
  resolved.
