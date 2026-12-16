# Proposal

## Why

The project has a complete product, architecture, security, API, testing, and design
specification, but no executable backend, database migration, authentication flow,
or tenant/member administration. Phase 1 establishes the smallest secure vertical
slice so later document, ingestion, retrieval, and MCP work can build on a real
multi-tenant foundation instead of a blank scaffold.

## What Changes

Change types: **Added** (new capabilities, contract, schema, migration, runtime,
UI). **Modified** (frontend scaffold and generated API client). **Removed**: none.

- Add a runnable FastAPI application with configuration, database session management,
  health/readiness endpoints, structured errors, and Alembic wiring.
- Add the initial PostgreSQL schema, including the `vector` extension, for tenants,
  users, memberships, sessions, invites, ACL labels, and audit events.
- Add email/password authentication with server-side sessions, secure cookies, CSRF
  protection, session rotation, logout, and basic login rate limiting.
- Add invite-only onboarding: create a one-time invite, accept it, and bind the new
  membership to the workspace, role, and ACL labels.
- Add workspace and member administration: list workspace, list members, invite,
  update role and ACL labels, revoke invites, remove members, and enforce the
  last-owner guard.
- Add ACL label listing and creation for member assignment.
- Add append-only audit events for authentication and administrative actions, with
  secrets and document content excluded; anonymous authentication failures may be
  stored without a tenant association.
- Add the Phase 1 OpenAPI contract and regenerate Pydantic and TypeScript clients.
- Add the frontend token layer, application shell, login, accept-invite, members,
  dashboard shell, and a development-only design-system preview route.
- Add a local Docker Compose database (`pgvector/pgvector:pg16`) on port 5433 so
  migrations and integration tests run against real PostgreSQL + pgvector.
- Add backend integration tests and frontend state tests for the new flows.

## In Scope

- One workspace per deployment; workspace is created by a bootstrap command or seed,
  not by public self-serve signup.
- Email/password login, logout, current-session lookup, and CSRF token issuance.
- Session cookie authentication for the admin console.
- One-time invite links copied by an admin; no email delivery.
- Roles `owner`, `admin`, `editor`, and `viewer` with the documented hierarchy.
- ACL label list/create and member label assignment. Labels are created for later
  document and collection use.
- Member invite, role change, label change, revoke, and remove flows, including the
  last-owner guard.
- Append-only audit rows for login, logout, failed login, invite, member, role, ACL,
  and bootstrap actions. Unknown-account authentication failures may have no tenant.
- Tenant isolation at the query boundary; cross-tenant identifiers return `404`.
- Frontend shell, token layer, login, accept invite, members, dashboard shell, and
  `/_design` preview.
- Local development database via Docker Compose.
- OpenAPI contract, generated clients, migrations, and tests for the above.

## Out of Scope

- Document upload, parsing, chunking, embedding, ingestion workers, and pipeline UI.
- Retrieval/search/playground, pgvector HNSW indexes, and query-time ranking.
- Collections, API keys, MCP connections, and MCP tool handling.
- Audit log UI, settings page, theme persistence beyond the shell, and workspace
  deletion or transfer UI.
- OAuth, SSO, SAML, social login, public signup, self-serve workspace creation, and
  email delivery.
- Password reset by email, MFA, device management, and session listing UI.
- Billing, quotas, usage analytics, SIEM export, and multi-workspace switching.
- API key scopes and authentication; API keys arrive in a later phase.
- Production deployment manifests, reverse proxy, TLS, and secret manager integration.

## Capabilities

### New Capabilities

- `identity/authentication`: email/password sign-in, server-side sessions, secure
  cookies, CSRF, session rotation, logout, login rate limiting, and invite acceptance.
- `identity/workspace-access`: workspace bootstrap, memberships, role hierarchy, ACL
  labels, invite lifecycle, last-owner protection, and tenant isolation.
- `audit/event-log`: append-only audit records for authentication and administrative
  actions, with redaction and query-safe metadata.

### Modified Capabilities

None. No main specs exist yet.

## Impact

### Contract

- `contracts/openapi.yaml` — add Phase 1 auth, workspace, invite, member, ACL label,
  and audit endpoints plus shared error/security schemes.
- `backend/app/schemas/generated/models.py` — regenerated only.
- `frontend/src/api/generated/index.ts` — regenerated only.

### Database / Migration

- `compose.yaml` — local PostgreSQL 16 + pgvector service on port 5433.
- `.env.example` — development database and application settings.
- `backend/alembic.ini` — real database URL wiring and timestamped migration template.
- `backend/alembic/env.py` — application metadata and settings wiring.
- `backend/alembic/script.py.mako` — pgvector import for generated migrations.
- `backend/alembic/versions/20261216_1200_phase1_foundation.py` — initial schema and
  `CREATE EXTENSION IF NOT EXISTS vector`.
- `backend/app/db/base.py`, `backend/app/db/session.py` — declarative base and session.
- `backend/app/models/tenant.py`, `user.py`, `membership.py`, `session.py`,
  `invite.py`, `acl_label.py`, `audit_event.py` — Phase 1 tables.

### Backend

- `backend/app/main.py` — app factory, lifespan, router, health, error handlers.
- `backend/app/core/config.py`, `security.py`, `csrf.py`, `rbac.py`, `errors.py`,
  `rate_limit.py` — settings, password/token hashing, CSRF, authorization, errors,
  and login throttling.
- `backend/app/api/deps.py`, `backend/app/api/v1/router.py`, `health.py`, `auth.py`,
  `workspace.py`, `invitations.py`, `members.py`, `acl_labels.py`, `audit.py` —
  Phase 1 HTTP surface.
- `backend/app/services/auth.py`, `invitations.py`, `members.py`, `audit.py`,
  `bootstrap.py` — application logic independent of FastAPI request types.
- `backend/app/schemas/domain.py` — internal service DTOs where generated models are
  not suitable.
- `backend/app/workers/__init__.py` — reserved package boundary; no worker behavior in
  this phase.
- `backend/app/__init__.py`, `backend/app/api/__init__.py`,
  `backend/app/api/v1/__init__.py`, `backend/app/core/__init__.py`,
  `backend/app/db/__init__.py`, `backend/app/models/__init__.py`,
  `backend/app/services/__init__.py` — package exports.

### Frontend

- `frontend/package.json`, `package-lock.json` — add React Router, form validation, and
  JetBrains Mono dependencies.
- `frontend/src/main.tsx`, `frontend/src/App.tsx` — providers, router, app bootstrap.
- `frontend/src/index.css`, `frontend/src/styles/tokens.css`,
  `frontend/src/styles/theme.css` — design tokens and shadcn compatibility layer.
- `frontend/src/lib/query-client.ts`, `frontend/src/lib/api-client.ts` — TanStack Query
  and generated-client transport.
- `frontend/src/app/providers.tsx`, `frontend/src/app/router.tsx` — app composition.
- `frontend/src/components/ui/*` — shadcn `base-nova` primitives added via CLI.
- `frontend/src/components/layout/app-shell.tsx`, `sidebar.tsx`, `topbar.tsx`,
  `mobile-nav.tsx` — collapsible shell.
- `frontend/src/features/auth/login-page.tsx`, `accept-invitation-page.tsx`,
  `use-session.ts` — authentication UI and session state.
- `frontend/src/features/members/members-page.tsx`, `member-table.tsx`,
  `invite-member-dialog.tsx`, `member-access-dialog.tsx` — member administration.
- `frontend/src/features/dashboard/dashboard-page.tsx` — empty dashboard shell.
- `frontend/src/features/design/design-page.tsx` — dev-only token preview.
- `frontend/src/features/auth/__tests__/login-page.test.tsx`,
  `frontend/src/features/members/__tests__/members-page.test.tsx` — state coverage.
- `frontend/src/App.test.tsx` — update or replace the Vite boilerplate test.
- `frontend/src/test/setup.ts`, `frontend/vitest.setup.ts`, `frontend/vite.config.ts` —
  test setup and aliases.

### Tests

- `backend/tests/conftest.py` — app, database, and client fixtures.
- `backend/tests/test_auth.py` — login, logout, CSRF, session rotation, rate limit.
- `backend/tests/test_invitations.py` — invite creation, acceptance, expiry, replay.
- `backend/tests/test_members.py` — role/label updates, remove, last-owner guard.
- `backend/tests/test_tenant_isolation.py` — cross-tenant `404` and RBAC denials.
- `backend/tests/test_audit.py` — audit rows, redaction, forbidden access.
- `frontend/src/features/auth/__tests__/login-page.test.tsx` — loading, error, success.
- `frontend/src/features/members/__tests__/members-page.test.tsx` — loading, empty,
  error, and last-owner action state.
