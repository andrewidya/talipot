# Tasks

## 1. Contract

- [x] 1.1 Extend `contracts/openapi.yaml` with the role-scoped observability summary schema, `window` enum (`1h`, `24h`, `7d`, `30d`), session-only security, workspace settings read/update schemas, CSRF declaration, no-store headers, bounded audit filter constraints, and standard error responses; verify with `npx @redocly/cli lint contracts/openapi.yaml` and contract assertions covering role-scoped fields, bounds, security, unknown fields, and error envelopes in `backend/tests/test_admin_console_contract.py`.
- [x] 1.2 Run `make generate` and verify generated Pydantic models and Orval hooks expose the observability and workspace-settings operations without manual edits or generated-file drift.

## 2. Database/Alembic

- [x] 2.1 Add the deployment-owned `WorkerHeartbeat` SQLAlchemy model with unique worker identity, bounded lifecycle status, positive capacity, startup/heartbeat/stopped timestamps, and status/timestamp indexes; add model constraint tests in `backend/tests/test_worker_liveness.py` and verify with `cd backend && uv run pytest tests/test_worker_liveness.py`.
- [x] 2.2 Create the timestamped Alembic migration for `worker_heartbeats`, register the model metadata, and verify upgrade, constraints, indexes, `alembic check`, empty-database migration, and disposable downgrade with `make db-migrate-check` plus migration assertions in `backend/tests/test_worker_heartbeat_migration.py`.

## 3. Backend

- [x] 3.1 Implement worker heartbeat lifecycle updates for startup, periodic refresh, graceful stop, bounded failure logging, and stale-state derivation without blocking ingestion; add current, stale, stopped, restart, and heartbeat-failure tests in `backend/tests/test_worker_liveness.py` and verify with `cd backend && uv run pytest tests/test_worker_liveness.py`.
- [x] 3.2 Implement tenant-scoped, role-scoped snapshot and activity aggregation in `backend/talipot/services/observability.py`, including the default `24h` window, allowed windows, queue lag, oldest queued age, safe audit-derived usage metrics, ACL-visible content-only metrics for editors/viewers, partial sections, and no-content redaction; add full-summary, limited-summary, empty, invalid-window, RBAC, ACL, cross-tenant, partial-failure, and sensitive-data tests in `backend/tests/test_observability.py` and verify with `cd backend && uv run pytest tests/test_observability.py`.
- [x] 3.3 Add `GET /v1/observability/summary` with session authentication and role-scoped serialization, bounded validation before queries, no-store responses, request IDs, generic dependency failures, and standard serialization; add owner/admin full-summary, editor/viewer limited-summary, API-key denial, rate/bound, failure, and response-safety tests in `backend/tests/test_observability.py` and verify with the targeted pytest command.
- [x] 3.4 Add workspace settings read/update services and routes using the current tenant, editable workspace name, read-only slug and safe deployment values, owner/admin authorization, CSRF protection, atomic persistence, no-store responses, and settings audit events; add owner/admin, editor/viewer, API-key, cross-tenant, invalid-field, CSRF, audit-failure, and rollback tests in `backend/tests/test_workspace_settings.py` and verify with `cd backend && uv run pytest tests/test_workspace_settings.py`.
- [x] 3.5 Add bounded `search.completed` and `search.failed` REST telemetry for every authenticated outcome, including validation, authorization, not-found, rate-limit, and dependency failure, with result count when available, latency, rerank state when available, HTTP outcome, stable error code, and no query or content fields; add success, early-failure, redaction, audit-write failure, and tenant/key identity tests in `backend/tests/test_search_api.py` and verify with `cd backend && uv run pytest tests/test_search_api.py`.
- [x] 3.6 Harden audit filter validation and add settings/search action coverage while preserving append-only persistence, tenant predicates, cursor behavior, safe metadata, and generic errors; add audit read, filter-bound, pagination, redaction, and two-tenant tests in `backend/tests/test_audit.py` and verify with `cd backend && uv run pytest tests/test_audit.py`.

## 4. Frontend

- [x] 4.1 Implement generated-hook observability types and the role-aware Dashboard layout: full snapshot/activity/ingestion/worker metrics for owners/admins and ACL-visible collection/document counts plus ingestion statuses for editors/viewers; cover last-updated state, partial widgets, and loading/empty/error/forbidden/stale states; add component tests in `frontend/src/features/dashboard/dashboard-page.test.tsx` and verify with `cd frontend && npm run test -- src/features/dashboard/dashboard-page.test.tsx`.
- [x] 4.2 Implement `frontend/src/features/audit/` with generated `useListAuditEvents`, filters, cursor pagination, manual refresh, redacted metadata rendering, and loading/empty/filtered-empty/error/forbidden states; add keyboard and pagination tests in `frontend/src/features/audit/audit-page.test.tsx` and verify with `cd frontend && npm run test -- src/features/audit`.
- [x] 4.3 Implement `frontend/src/features/settings/` with generated workspace-settings hooks, editable workspace name, read-only slug/deployment fields, CSRF mutation handling, validation, pending, success refresh, forbidden, expired-session, and server-error states; add mutation and secret/non-editable-field tests in `frontend/src/features/settings/settings-page.test.tsx` and verify with `cd frontend && npm run test -- src/features/settings`.
- [x] 4.4 Register Audit and Settings routes and sidebar navigation; add route, role-visibility, loading, error, and `401` handling tests in `frontend/src/app/router.test.tsx` and verify with `cd frontend && npm run test -- src/app/router.test.tsx`.
- [x] 4.5 Add generated-hook operational status, last-updated, and partial-unavailable surfaces to the Documents page; add loading/error/partial tests in `frontend/src/features/documents/documents-page.test.tsx` and verify with `cd frontend && npm run test -- src/features/documents`.
- [x] 4.6 Add generated-hook operational status, last-updated, and partial-unavailable surfaces to the Collections page; add loading/error/partial tests in `frontend/src/features/collections/collections-page.test.tsx` and verify with `cd frontend && npm run test -- src/features/collections`.
- [x] 4.7 Add generated-hook operational status, last-updated, and partial-unavailable surfaces to the Playground page; add loading/error/partial tests in `frontend/src/features/playground/playground-page.test.tsx` and verify with `cd frontend && npm run test -- src/features/playground`.
- [x] 4.8 Add generated-hook operational status, last-updated, and partial-unavailable surfaces to the API Keys page; add loading/error/partial tests in `frontend/src/features/api-keys/api-keys-page.test.tsx` and verify with `cd frontend && npm run test -- src/features/api-keys`.
- [x] 4.9 Add generated-hook operational status, last-updated, and partial-unavailable surfaces to the MCP Connections page; add loading/error/partial tests in `frontend/src/features/mcp/mcp-connections-page.test.tsx` and verify with `cd frontend && npm run test -- src/features/mcp`.
- [x] 4.10 Run frontend formatting and production compilation after the feature implementation and verify with `cd frontend && npm run lint && npm run typecheck && npm run format:check && npm run build`.

## 5. Verification

- [x] 5.1 Run `make generate && make db-migrate-check` and verify OpenAPI lint, generated-file cleanliness, migration model parity, heartbeat indexes/constraints, and disposable upgrade/downgrade evidence.
- [x] 5.2 Run `make lint && make test && cd frontend && npm run build` and record backend lint/tests, frontend lint/typecheck/tests, and production build results for the complete Phase 6 change.
- [ ] 5.3 Run `cd frontend && npm audit`, `cd backend && uv run pip-audit`, and `gitleaks detect --source . --redact`; record pass results or explicit tool-unavailable evidence without weakening the release gate.
- [x] 5.4 Verify the two-tenant RBAC matrix, owner/admin full dashboard metrics, editor/viewer ACL-visible-only dashboard metrics, settings audit atomicity, REST search redaction, worker stale detection, summary partial failure, no-store headers, and representative aggregate `EXPLAIN ANALYZE` plans against disposable PostgreSQL before review.

## Verification notes

- 5.1 passed: `make generate`, `make db-migrate-check`, disposable upgrade to `e9f0a1b2c3d4`, downgrade to `d7e8f9a0b1c2`, and re-upgrade all passed. OpenAPI lint and generated outputs completed successfully; the second Orval output was stable.
- 5.2 passed: `make lint`, `make test` (`243` backend tests and `67` frontend tests), and `cd frontend && npm run build` passed. ESLint reported existing complexity/line-count warnings but no errors.
- 5.3 remains open: `npm audit` passed with zero vulnerabilities. `transformers` is now constrained to `>=5.25.0` and resolves to `5.27.1`, removing `CVE-2026-145808`. `uv run --with pip-audit pip-audit` still reports `pillow 13.0.0` (`CVE-2026-137940`) with no published fix version. Gitleaks `v8.30.1` scanned the repository history with redaction and found no leaks. The release gate remains blocking because the Pillow finding is unresolved.
- 5.4 passed: targeted RBAC/isolation, observability, settings, search, and worker tests passed (`28` tests). Aggregate `EXPLAIN (ANALYZE, COSTS OFF)` plans used tenant indexes for documents, audit events, and status aggregation.

## Workflow follow-up

- Archive the completed change after implementation and all verification gates pass.
- Integrate `feature/admin-console` into `develop` only after review, then remove the dedicated worktree and local feature branch according to repository workflow.
