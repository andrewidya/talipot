# Tasks

## 1. Contract

- [x] 1.1 Add the OpenAPI 3.1 skeleton with info, servers, `sessionCookie` security scheme, shared error envelope, `X-Request-ID`, `X-CSRF-Token`, and list envelope; verify with `npx @redocly/cli lint contracts/openapi.yaml`.
- [x] 1.2 Add auth paths and schemas for login, logout, session, and CSRF; verify with `npx @redocly/cli lint contracts/openapi.yaml`.
- [x] 1.3 Add invitation paths and schemas for preview, accept, list, create, and revoke; verify with `npx @redocly/cli lint contracts/openapi.yaml`.
- [x] 1.4 Add workspace, member, ACL label, and audit event paths and schemas; verify with `npx @redocly/cli lint contracts/openapi.yaml`.
- [x] 1.5 Add `/healthz` and `/readyz` paths plus standard error responses on every operation; verify with `npx @redocly/cli lint contracts/openapi.yaml`.
- [x] 1.6 Add explicit `pyyaml` dev dependency and `backend/tests/test_contract.py` asserting every Phase 1 path, security scheme, and shared error schema exists; verify with `cd backend && uv run pytest tests/test_contract.py -q`.
- [x] 1.7 Run `make generate` and verify `backend/app/schemas/generated/models.py` and `frontend/src/api/generated/index.ts` are non-empty and the backend generated module imports.

## 2. Database / Alembic

- [x] 2.1 Add `core/config.py`, `db/base.py`, and `db/session.py` with settings-driven `DATABASE_URL`, declarative base, and session factory; verify with `cd backend && uv run python -c "from app.db.session import SessionLocal; from app.db.base import Base; print(Base.metadata)"`.
- [x] 2.2 Add all Phase 1 SQLAlchemy 2.0 `Mapped` models and exports for tenants, users, memberships, sessions, invitations, ACL labels, and audit events; verify table/constraint names with `cd backend && uv run python -c "from app.models import *; from app.db.base import Base; print(sorted(Base.metadata.tables))"`.
- [x] 2.3 Wire `alembic.ini` URL/file template, `alembic/env.py` target metadata, and `alembic/script.py.mako` pgvector import; verify with `make db-up` and `cd backend && uv run alembic current`.
- [x] 2.4 Generate the initial timestamped migration, inspect it for `CREATE EXTENSION IF NOT EXISTS vector`, role/ACL checks, unique constraints, and indexes, then apply it; verify filename matches `YYYYMMDD_HHMM_*_phase1_foundation.py` and `cd backend && uv run alembic upgrade head`.
- [x] 2.5 Add `backend/tests/test_schema.py` covering Phase 1 tables, key constraints, and absence of vector columns/indexes; verify with `cd backend && uv run pytest tests/test_schema.py -q`, then run `uv run alembic downgrade base && uv run alembic upgrade head` and confirm `select extname from pg_extension where extname='vector'` returns `vector`.

## 3. Backend

- [x] 3.1 Add `argon2-cffi`, core security/config helpers, structured errors, request ID handling, and the login limiter; verify password hashing, token hashing, CSRF comparison, and error envelopes with `backend/tests/test_security.py`.
- [x] 3.2 Add the auth service for login, logout, current session, CSRF issuance, session rotation, expiry, and revocation plus database fixtures; verify with `backend/tests/test_auth.py` covering valid/invalid login, rotation, expiry, logout, and rate limiting.
- [x] 3.3 Add auth API dependencies and endpoints for login, logout, session, and CSRF; verify cookie attributes, `401`/`403`/`429` behavior, and CSRF enforcement with `backend/tests/test_auth.py`.
- [x] 3.4 Add the invitation service for create, preview, accept, revoke, expiry, replay, email match, and single-use updates; verify with `backend/tests/test_invitations.py`.
- [x] 3.5 Add invitation endpoints and owner/admin policy checks; verify public preview/accept plus create/list/revoke authorization with `backend/tests/test_invitations.py`.
- [x] 3.6 Add member and ACL label services covering role hierarchy, admin limits, last-owner guard, session revocation on role/ACL change or removal, and normalized unique labels; verify with `backend/tests/test_members.py` and `backend/tests/test_acl_labels.py`.
- [x] 3.7 Add workspace, member, and ACL label endpoints; verify allowed roles, denied roles, last-owner rejection, and cross-tenant `404` with the member/ACL API tests.
- [x] 3.8 Add the audit service and read endpoint with required events, redaction, tenant scope, cursor filters, and fail-closed writes; verify with `backend/tests/test_audit.py`.
- [x] 3.9 Add bootstrap, `/healthz`, `/readyz`, app lifespan, and router wiring; verify bootstrap idempotency, readiness failure when the DB is unavailable, and app startup with `backend/tests/test_bootstrap.py` and `backend/tests/test_health.py`.
- [x] 3.10 Add CORS, request logging with invitation-token redaction, and no-secret logging; verify with `backend/tests/test_logging_redaction.py` and a manual review of log output.
- [x] 3.11 Add two-tenant integration coverage for cross-tenant member/invitation/audit reads and client-supplied tenant values; verify with `backend/tests/test_tenant_isolation.py`.

## 4. Frontend

- [x] 4.1 Add React Router, `react-hook-form`, `zod`, `@hookform/resolvers`, `@fontsource-variable/jetbrains-mono`, and `sonner`; verify `npm install` and `npm ls` show the dependencies.
- [x] 4.2 Add `src/styles/tokens.css`, `theme.css`, and the shadcn `base-nova` primitives (`input`, `label`, `card`, `alert`, `field`, `badge`, `table`, `dialog`, `sheet`, `select`, `checkbox`, `dropdown-menu`, `avatar`, `skeleton`, `separator`, `tooltip`, `sonner`); verify tokens and primitives compile with `npm run typecheck`.
- [x] 4.3 Configure the Orval axios mutator with credentials and in-memory CSRF, add `QueryClientProvider`, router, and auth/session gate; verify generated hooks are used, run `make generate`, and add `session-gate.test.tsx` for loading, unauthenticated, and error states.
- [x] 4.4 Add the collapsible app shell, sidebar, topbar, mobile sheet, theme toggle, and Phase 1 nav; verify collapse persistence and mobile navigation with `app-shell.test.tsx`.
- [x] 4.5 Add the login page with generated auth hooks and loading, invalid-credentials, rate-limited, and submitting states; verify with `login-page.test.tsx`.
- [x] 4.6 Add the accept-invitation page with generated invitation hooks and valid, invalid/expired, email-mismatch, and submitting states; verify with `accept-invitation-page.test.tsx`.
- [x] 4.7 Add members table, invite dialog, access dialog, revoke/remove confirmations, one-time invite link, and last-owner disabled state using generated member/invitation/ACL hooks; verify loading, empty, error, and last-owner states with `members-page.test.tsx`.
- [x] 4.8 Add the dashboard empty shell and dev-only `/_design` token/primitive preview; verify the dashboard empty state and `/_design` render with `dashboard-page.test.tsx`.
- [x] 4.9 Update `frontend/AGENTS.md` status rows for wired dependencies, QueryClient, generated client, layout, and feature folders; verify with `cd frontend && npm run lint && npm run typecheck && npm run test && npm run build`.

## 5. Verification

- [x] 5.1 Run `make generate` and `npx @redocly/cli lint contracts/openapi.yaml`; record zero lint errors and confirm generated files match the contract with no manual edits.
- [x] 5.2 Run `make lint` and record the Ruff, ESLint, and TypeScript results.
- [x] 5.3 Run `make test` and record backend and frontend test results.
- [x] 5.4 Run `cd frontend && npm run build` and record a successful production build.
- [x] 5.5 Run a manual smoke test against `make db-up`: bootstrap, login, invite, accept, change role, remove member, and read audit; record the observed results and any deferred limitations.

## Workflow follow-up

- After review is satisfied, archive the change and verify the archived specs.
- Promote the local Docker database note: install `pgvector` on the host PostgreSQL when approved; keep Compose on port 5433 until then.

## Verification Record

- Contract/codegen: `make generate` passed; Redocly reported zero contract errors and both generated clients were regenerated from the contract.
- Lint: `make lint` passed with Ruff, ESLint, and TypeScript. Ruff ignores `B008` because FastAPI dependency and query declarations intentionally call `Depends` and `Query` in parameter defaults.
- Tests: `make test` passed with 28 backend tests and 17 frontend tests. Backend emitted one Starlette deprecation warning about the installed TestClient/httpx combination.
- Build: `cd frontend && npm run build` passed. Vite emitted a non-blocking chunk-size warning for the single production JavaScript bundle.
- Smoke test: Docker PostgreSQL was healthy; Alembic was at head; bootstrap, login, invitation creation, invitation acceptance, role change, member removal, and audit read all passed against the Compose database.
- Deferred limitations: email delivery, shared rate-limit storage, owner transfer, generic idempotency, and host PostgreSQL pgvector installation remain outside Phase 1.
