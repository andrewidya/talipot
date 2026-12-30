# Tasks

## 1. Contract

- [x] 1.1 Review `contracts/openapi.yaml`, generated clients, and corresponding runtime routes against the archived Phase 1 specs; create `review-report.md` with contract findings, severity, file/line, impact, remediation, and verification evidence.
- [x] 1.2 Update the OpenAPI contract for confirmed input/resource limits, invitation/session cache and referrer headers, generic unexpected-error responses, and member/invitation pagination semantics; extend `backend/tests/test_contract.py` to assert the changed contract and verify with `cd backend && uv run pytest tests/test_contract.py -q`.
- [x] 1.3 Regenerate Pydantic and TypeScript clients without hand edits and verify contract lint plus generated imports with `make generate` and `cd backend && uv run python -c "from app.schemas.generated import models; print(models.__name__)"`.

## 2. Database / Alembic

- [x] 2.1 Inspect the applied Phase 1 migrations and disposable PostgreSQL schema for append-only audit enforcement, singleton-workspace behavior, foreign keys, constraints, indexes, and downgrade safety; update `backend/tests/test_schema.py` with the checks and verify with `cd backend && uv run pytest tests/test_schema.py -q` plus `cd backend && uv run alembic check`.
- [x] 2.2 If the database review confirms missing append-only enforcement or another accepted schema finding, add one timestamped forward migration without rewriting history or changing pgvector behavior; add migration tests and verify with disposable-database `upgrade head`, `downgrade base`, `upgrade head`, and the direct denied audit-mutation check.

## 3. Backend

- [x] 3.1 Enforce production fail-closed settings, trusted API/CORS origins, secure cookies, and an explicit session-secret policy; add settings/startup tests and verify with `cd backend && uv run pytest tests/test_security.py tests/test_health.py -q`.
- [x] 3.2 Harden login and invitation acceptance with bounded fields/bodies, dummy password verification where needed, bounded rate-limiter storage, and public acceptance throttling; add enumeration, oversized-input, retry, eviction, and failure-path tests and verify with `cd backend && uv run pytest tests/test_auth.py tests/test_invitations.py tests/test_security.py -q`.
- [x] 3.3 Correct session heartbeat persistence/frequency and configurable cookie usage while preserving idle and absolute expiry semantics; add active-read, expiry, rotation, logout, and cookie tests and verify with `cd backend && uv run pytest tests/test_auth.py -q`.
- [x] 3.4 Remove bootstrap password exposure through command-line arguments and harden invitation/access-log redaction, no-store responses, and referrer handling; add process/configuration and log-capture tests and verify with `cd backend && uv run pytest tests/test_bootstrap.py tests/test_logging_redaction.py tests/test_invitations.py -q`.
- [x] 3.5 Make audit action taxonomy requirement-complete, preserve mutation/audit transaction behavior, and emit sanitized operational evidence when audit writes fail; add role-only, ACL-only, redaction, atomicity, denial-failure, and tenant-scope tests and verify with `cd backend && uv run pytest tests/test_audit.py tests/test_members.py tests/test_tenant_isolation.py -q`.
- [x] 3.6 Align member and invitation endpoint limits, cursors, generic error responses, and cross-tenant/RBAC denial behavior with the contract; add runtime parity and no-state-change tests and verify with `cd backend && uv run pytest tests/test_members.py tests/test_invitations.py tests/test_tenant_isolation.py tests/test_health.py -q`.

## 4. Frontend

- [x] 4.1 Make production API configuration fail closed and update the generated-client transport to clear CSRF/query state and redirect on every authenticated `401`, including invitation revocation; add API-client and identity-switch tests and verify with `cd frontend && npm run test -- src/lib`.
- [x] 4.2 Protect invitation UI flows with no-store/referrer expectations, replace the consumed invitation URL, and preserve Loading/Empty/Error/expired-session states using generated hooks; add invitation page tests and verify with `cd frontend && npm run test -- src/features/auth`.
- [x] 4.3 Make member controls reflect effective owner/admin authority, allow ACL-only last-owner edits, prevent forbidden role choices, and handle mutation errors/pending states; add member loading/empty/error/forbidden/last-owner tests and verify with `cd frontend && npm run test -- src/features/members`.
- [x] 4.4 Reconcile frontend generated types/hooks with the corrected contract and verify strict typechecking, linting, and production bundling with `cd frontend && npm run lint && npm run typecheck && npm run build`.

## 5. Verification

- [x] 5.1 Run `make generate` and `npx @redocly/cli lint contracts/openapi.yaml`; record successful contract lint and generated-file parity in `review-report.md`.
- [x] 5.2 Run `make db-up`, `cd backend && uv run alembic check`, and the disposable migration upgrade/downgrade/upgrade checks; record schema and pgvector evidence in `review-report.md`.
- [x] 5.3 Run `make lint` and record Ruff, ESLint, and TypeScript results in `review-report.md`.
- [x] 5.4 Run `make test` and record backend/frontend test counts, warnings, and failures in `review-report.md`.
- [x] 5.5 Run `cd frontend && npm run build` and record the production build result and any non-blocking warnings in `review-report.md`.
- [x] 5.6 Run the available dependency and secret scanners, review the final diff against the archived Phase 1 scope, and update `review-report.md` with every finding disposition and final verification evidence.

## Workflow follow-up

- After all tracked tasks pass, run the repository code review checklist and validate the OpenSpec change.
- Archive the change only after the review report and all required verification evidence are complete.
