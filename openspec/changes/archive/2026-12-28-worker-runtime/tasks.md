# Tasks

## 1. Contract

- [x] 1.1 Extend `contracts/openapi.yaml` operational schemas with `WorkerStatus.role`, `restart_count`, `last_failure_code`, `last_failure_at`, bounded cleanup queue fields, and the documented owner/admin-only behavior; add contract assertions for required fields and redaction, then verify with `npx @redocly/cli lint contracts/openapi.yaml`.
- [x] 1.2 Regenerate backend Pydantic models and frontend Orval types with `make generate`; verify the generated operational types contain the role and cleanup fields and no generated file was hand-edited.

## 2. Database/Alembic

- [x] 2.1 Wire the existing Alembic database URL and model metadata prerequisites required for migration checks; verify the baseline with `cd backend && uv run alembic check`.
- [x] 2.2 Add the timestamped migration for `document_cleanup_outbox`, its tenant/status/scheduling indexes and constraints, and the `worker_heartbeats.role`, `restart_count`, `last_failure_code`, and `last_failure_at` columns with safe defaults; add upgrade/downgrade tests on a disposable PostgreSQL database and verify with `make db-migrate-check`.

## 3. Backend

- [x] 3.1 Add the framework-independent cleanup-outbox model and PostgreSQL queue source with tenant-scoped claims, lease tokens, retry scheduling, idempotent completion, and bounded failure metadata; add tests for claim contention, stale leases, duplicate intents, and tenant isolation, then verify with `cd backend && uv run pytest tests/test_cleanup_outbox.py`.
- [x] 3.2 Add the document cleanup reconciler with storage-key reference checks, missing-object success, retryable storage failures, and stale-completion fencing; add tests for shared keys, storage failures, and restart recovery, then verify with `cd backend && uv run pytest tests/test_cleanup_reconciler.py`.
- [x] 3.3 Refactor the worker entrypoint into one supervisor service with separate ingestion and document-cleanup child roles, bounded restart backoff, graceful shutdown, role-specific heartbeats, restart counts, and stable failure metadata; add lifecycle, restart, and process-isolation tests, then verify with `cd backend && uv run pytest tests/test_worker_runtime.py`.
- [x] 3.4 Extend worker heartbeat persistence and the operational summary with role identity, restart/failure metadata, and cleanup queue health while preserving owner/admin scoping and redaction; add API tests for current/stale roles, partial worker failures, cleanup counts, failure metadata, and editor/viewer restrictions, then verify with `cd backend && uv run pytest tests/test_observability.py`.

## 4. Frontend

- [x] 4.1 Consume generated worker-role, restart/failure, and cleanup-health types in the existing operational dashboard; visibly render worker role, stale/restart state, cleanup pending/failed counts, and oldest cleanup age with loading, unavailable, empty-queue, and safe-error states; add co-located tests and verify with `cd frontend && npm run test && npm run lint && npm run typecheck && npm run build`.

## 5. Verification

- [x] 5.1 Run `make generate`, `make lint`, `make test`, `make db-migrate-check`, and `cd frontend && npm run test && npm run build`; inspect for configured dependency/secret scan commands with `find . -maxdepth 3 -type f \( -iname '*audit*' -o -iname '*scan*' -o -iname '*gitleaks*' -o -iname '*trivy*' \)` and record the executed scans or the absence of configured tooling.

Archive verification: code generation, lint, migration checks, the frontend
production build, and strict OpenSpec validation passed. The full feature suite
passed with 293 backend tests and 78 frontend tests. `npm audit --audit-level=high`
reported zero vulnerabilities. No repository scan configuration was found, and
`pip-audit` and Gitleaks were unavailable in the archive environment.

## Workflow follow-up

- Apply `worker-runtime` before applying `delete-document`, because the latter writes cleanup intents to this change's outbox contract.
- Archive `worker-runtime` independently. Verify the deletion-to-outbox integration
  before archiving `delete-document`.
- Integrate `feature/worker-runtime` and `feature/delete-document` into `develop`, then remove both feature worktrees and local branches after integration.
