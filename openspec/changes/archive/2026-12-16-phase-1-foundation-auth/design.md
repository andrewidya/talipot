# Design

## Context

See `proposal.md` for motivation. The current repository has an empty backend
`app/main.py`, an unwired Alembic setup, an empty OpenAPI contract, a Vite
boilerplate frontend, and complete product/security/design documentation. PostgreSQL
is available locally, but the host instance lacks `pgvector`; the approved development
path is Docker Compose with `pgvector/pgvector:pg16` on port 5433 until the host
instance is upgraded.

Constraints that shape this design:

- Contract-first: `contracts/openapi.yaml` is edited first; generated Pydantic and
  TypeScript files are never hand-edited.
- Python 3.14, `uv`, SQLAlchemy 2.0 `Mapped`, Alembic, PostgreSQL 16 + pgvector.
- Services must not import FastAPI request/response types.
- Tenant identity and authorization are derived from the authenticated principal.
- Frontend follows `frontend/AGENTS.md`: React 19, shadcn `base-nova` via
  `@base-ui/react`, feature folders, generated TanStack Query hooks.
- Phase 1 has no document, chunk, retrieval, API key, or MCP behavior.

## Goals / Non-Goals

**Goals:**

- Deliver a runnable, secure, contract-first vertical slice for authentication,
  invitations, workspace members, ACL labels, and audit reads.
- Make the tenant and role decision explicit at the database and service boundaries.
- Establish frontend tokens, shell, routing, generated-client transport, and state
  handling that later pages can reuse.

**Non-Goals:**

- Production deployment topology, shared rate-limit storage, owner transfer,
  multi-workspace switching, password reset by email, or MFA.
- Document ingestion, vector indexes, retrieval, API keys, MCP, or settings.
- High-fidelity visual redesign; wireframes and token docs are authoritative.

## Decisions

### 1. Synchronous SQLAlchemy with psycopg

Use SQLAlchemy 2.0 synchronous sessions and `psycopg` (already in `pyproject.toml`).
FastAPI endpoints that touch the database are regular `def` handlers and run in the
threadpool. Services receive a `Session` and never import FastAPI types.

Alternatives considered:

- Async SQLAlchemy with `psycopg` async: more scalable, but adds async service and
  test complexity without a Phase 1 need.
- `asyncpg`: would add a second driver and diverge from the installed dependency.

Rationale: the MVP is low-concurrency administration; sync sessions keep transactions,
Alembic, and tests straightforward. Revisit when retrieval throughput requires it.

### 2. Opaque sessions, hashed at rest

- Session token: 32 random bytes, URL-safe encoded, sent in a `rag_session` cookie.
- Store only SHA-256 of the session token.
- Cookie: `httpOnly`, `SameSite=Lax`, `Secure` when `APP_ENV=production`, `Path=/`,
  no `Domain`.
- Idle timeout: 12 hours, updated at most once every 5 minutes.
- Absolute timeout: 7 days.
- Sign-in revokes any presented session and creates a new one.
- Role/ACL changes and member removal revoke all sessions for that membership.
- CSRF token: 32 random bytes, returned by `GET /v1/auth/csrf`, stored only as a
  SHA-256 hash on the session, and required in `X-CSRF-Token` for unsafe methods.
- Unsafe requests also require an allowed `Origin` or `Referer`.
- Password hashing: Argon2id via `argon2-cffi` (add dependency).

Alternatives considered:

- JWT sessions: no server-side revocation without extra state; rejected.
- CSRF token in localStorage: rejected by the frontend security rules.
- CSRF token in the session lookup response: rejected to keep `/auth/session` free of
  secrets; a dedicated endpoint is used.

### 3. Invite-only onboarding

- Invitation token: 32 random bytes, URL-safe encoded, hash stored.
- Expiry: 7 days. Single use.
- Invitation is bound to tenant, email, role, ACL labels, expiry, and creator.
- Only `owner`/`admin` may create or revoke; an admin may only create/revoke roles it
  may grant (`editor`, `viewer`).
- `owner` cannot be invited.
- Acceptance body contains `email`, `display_name`, and `password`; email must match.
- If no user exists, create the user. If a user exists without a membership in this
  workspace, update the password/display name and create the membership. If the user
  is already a member, return `409`.
- Successful acceptance creates an authenticated session in the same transaction.
- Invitation links use `APP_BASE_URL/invitations/<token>`; the API never sends email.
- Invitation tokens are redacted from request/access logs.

Alternative considered: token-only acceptance without email binding. Rejected because
a forwarded link would grant access without knowing the invited identity.

### 4. Tenant and role enforcement in the service boundary

- The auth dependency resolves the session, checks expiry/revocation, loads the
  membership, and constructs a principal with `user_id`, `tenant_id`, `role`, and
  `acl_roles`.
- Tenant identity is never read from a body, query, or header.
- Every tenant-owned query includes `tenant_id` from the principal.
- Cross-tenant resource identifiers return `404`, not `403`.
- Role checks are explicit policy helpers; deny by default.
- Member administration uses `owner`/`admin`. `admin` cannot act on owners or grant
  `admin`/`owner`; `owner` cannot grant `owner` through role assignment or invite.
- Last-owner protection serializes membership changes with `SELECT ... FOR UPDATE` on
  the tenant row before counting owners.
- The bootstrap owner receives all ACL labels created during bootstrap so the initial
  administrator can administer labels.

Alternative considered: database row-level security. Rejected for Phase 1 because the
application session model and tests are simpler, and the existing architecture calls
for service-level SQL predicates. RLS can be added later as defense in depth.

### 5. ACL label registry

- Tenant-global labels, unique by normalized lowercase name.
- Name pattern: `^[a-z0-9][a-z0-9_-]{0,63}$`.
- Every member may list labels; only `owner`/`admin` may create them.
- Members must have at least one ACL label.
- No rename/delete in Phase 1; document/collection references arrive later.
- Bootstrap creates `public` and any operator-supplied labels.

Alternative considered: per-collection labels. Deferred; the RBAC matrix defines
tenant-global labels for MVP.

### 6. Append-only audit in the action transaction

- Audit rows are inserted by services, never updated or deleted by the API.
- State-changing auth/admin actions and their audit row commit in one transaction. If
  the audit insert fails, the action fails.
- Failed login and denied admin actions are recorded; if a denial audit write fails,
  the denial response is preserved and the audit failure is logged without secrets.
- Store actor type (`user`, `anonymous`, `system`), actor ID, action, target, result,
  request ID, IP, user agent, and redacted JSON metadata. `tenant_id` is nullable only
  for anonymous events that cannot be associated with a tenant, such as an unknown
  login email; tenant audit reads exclude those global events.
- Never store passwords, session tokens, CSRF tokens, invite tokens, API keys,
  authorization headers, or document content.
- Read access is owner/admin only, tenant-scoped, with bounded cursor pagination.

Alternative considered: asynchronous audit queue. Rejected because losing an audit row
would violate the accountability requirement and Phase 1 has no queue.

### 7. Phase 1 API surface

Add these routes to the contract:

| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/v1/auth/login` | Public | Sets session cookie |
| POST | `/v1/auth/logout` | Session + CSRF | Revokes session |
| GET | `/v1/auth/session` | Session | No secrets |
| GET | `/v1/auth/csrf` | Session | Returns CSRF token |
| GET | `/v1/invitations/{token}` | Public | Preview only |
| POST | `/v1/invitations/{token}/accept` | Public | Creates membership + session |
| GET | `/v1/workspace` | Session | All roles |
| GET | `/v1/members` | Session | Owner/admin |
| PATCH | `/v1/members/{user_id}` | Session + CSRF | Role/ACL update |
| DELETE | `/v1/members/{user_id}` | Session + CSRF | Remove member |
| GET | `/v1/invitations` | Session | Owner/admin |
| POST | `/v1/invitations` | Session + CSRF | Create invite |
| DELETE | `/v1/invitations/{invitation_id}` | Session + CSRF | Revoke |
| GET | `/v1/acl-labels` | Session | All roles |
| POST | `/v1/acl-labels` | Session + CSRF | Owner/admin |
| GET | `/v1/audit-events` | Session | Owner/admin |
| GET | `/healthz` | Public | Liveness |
| GET | `/readyz` | Public | DB readiness |

Conventions:

- Error envelope and machine codes from `docs/api-conventions.md`.
- `X-Request-ID` on every response; generated when absent.
- Lists use `items` and `next_cursor`; Phase 1 uses cursor pagination for audit and
  bounded/simple lists for the small identity collections.
- `Cache-Control: no-store` on auth, session, and audit responses.
- CORS allowlist with credentials; no wildcard.
- Generic `Idempotency-Key` middleware is deferred. Invite creation is protected by a
  partial unique index on pending invitation email, which prevents duplicate pending
  invites; this deviation is recorded here rather than silently ignored.

### 8. Frontend architecture

- Add React Router, `react-hook-form`, `zod`, `@hookform/resolvers`,
  `@fontsource-variable/jetbrains-mono`, and `sonner`.
- Mount `QueryClientProvider` and the router in `src/main.tsx`.
- Configure Orval to use a custom axios mutator in `src/lib/api-client.ts` with
  `withCredentials: true` and an in-memory CSRF header. Generated hooks remain the
  only domain data access layer.
- Auth gate fetches `GET /v1/auth/session`; on `401`, redirect to `/login` without a
  flash. After session load, fetch `/v1/auth/csrf` and hold it in memory.
- Shell: collapsible sidebar (240/64), topbar, workspace badge, theme toggle, account
  menu, mobile sheet. Persist collapsed/theme preferences in localStorage; never store
  auth secrets there.
- Phase 1 nav: Dashboard and Members. Other destinations are omitted until their phase
  to avoid dead links.
- Feature folders and primitives:
  - `src/features/auth/`: `login-page.tsx`, `accept-invitation-page.tsx`,
    `session-gate.tsx`; primitives `button`, `input`, `label`, `card`, `alert`,
    `field`, `skeleton`; generated hooks `useLogin`, `useLogout`, `useGetSession`,
    `useGetCsrf`, `usePreviewInvitation`, `useAcceptInvitation`.
  - `src/features/members/`: `members-page.tsx`, `member-table.tsx`,
    `invite-member-dialog.tsx`, `member-access-dialog.tsx`; primitives `table`,
    `dialog`, `select`, `checkbox`, `badge`, `avatar`, `dropdown-menu`, `alert`,
    `skeleton`, `sonner`; generated hooks `useListMembers`, `useUpdateMember`,
    `useRemoveMember`, `useListInvitations`, `useCreateInvitation`,
    `useRevokeInvitation`, `useListAclLabels`, `useCreateAclLabel`.
  - `src/features/dashboard/`: `dashboard-page.tsx`; primitives `card`, `alert`;
    no API query until metrics exist.
  - `src/features/design/`: `design-page.tsx`; dev-only `/_design`, no router
    dependency for its content; renders tokens and primitive states.
  - `src/components/layout/`: `app-shell.tsx`, `sidebar.tsx`, `topbar.tsx`,
    `mobile-nav.tsx`; primitives `sheet`, `dropdown-menu`, `tooltip`, `button`.
- State handling follows `docs/state-matrix.md`: every data surface has loading,
  empty, filtered-empty where applicable, error/retry, forbidden, and mutation
  states. Login and invitation pages cover invalid, expired, rate-limited, and
  submitting states. Members covers owner-only empty, no matches, last-owner disabled
  action, invite secret-once reveal, and remove confirmation.
- Tests mock `@/api/generated` hooks and cover at least one loading, empty, and error
  path for login and members.

### 9. Development database and tests

- `compose.yaml` runs `pgvector/pgvector:pg16` on host port 5433 to avoid the existing
  host PostgreSQL on 5432.
- `.env.example` documents `DATABASE_URL=postgresql+psycopg://...@localhost:5433/...`.
- Backend tests use a dedicated test database on the same instance and run migrations
  before the suite. Tests never use the development database.
- Frontend tests use Vitest + Testing Library with the existing jsdom setup.

## Data Model / SQL Impact

All IDs are UUIDs generated by PostgreSQL `gen_random_uuid()`. Timestamps are
`timestamptz`. The initial migration creates `CREATE EXTENSION IF NOT EXISTS vector`.

| Table | Columns and constraints |
|---|---|
| `tenants` | `id` PK, `name` not null, `slug` not null unique, `created_at`, `updated_at` |
| `users` | `id` PK, `email` not null unique (stored lowercase), `display_name` not null, `password_hash` not null, `created_at`, `updated_at`; check `email = lower(email)` |
| `memberships` | `id` PK, `tenant_id` FK tenants cascade, `user_id` FK users cascade, `role` not null, `acl_roles text[]` not null, `created_at`, `updated_at`; unique `(tenant_id, user_id)`; check role in `owner/admin/editor/viewer`; check `cardinality(acl_roles) > 0`; index `(tenant_id, role)` |
| `sessions` | `id` PK, `user_id` FK users cascade, `tenant_id` FK tenants cascade, `token_hash char(64)` unique, `csrf_hash char(64)` not null, `created_at`, `last_seen_at`, `idle_expires_at`, `absolute_expires_at`, `revoked_at`, `ip inet`, `user_agent text`; index `(tenant_id, user_id)` |
| `invitations` | `id` PK, `tenant_id` FK tenants cascade, `email` not null lowercase, `token_hash char(64)` unique, `role` not null, `acl_roles text[]` not null, `expires_at` not null, `accepted_at`, `revoked_at`, `created_by` FK users, `created_at`; check role in `admin/editor/viewer`; check `cardinality(acl_roles) > 0`; partial unique `(tenant_id, email) WHERE accepted_at IS NULL AND revoked_at IS NULL`; index `(tenant_id, expires_at)` |
| `acl_labels` | `id` PK, `tenant_id` FK tenants cascade, `name` not null, `created_at`; unique `(tenant_id, name)`; check name regex `^[a-z0-9][a-z0-9_-]{0,63}$` |
| `audit_events` | `id` PK, nullable `tenant_id` FK tenants cascade for anonymous events, `actor_type` not null, `actor_id` not null, `action` not null, `resource_type`, `resource_id`, `result` not null, `request_id` not null, `ip inet`, `user_agent text`, `metadata jsonb` not null default `{}`, `created_at`; index `(tenant_id, created_at desc)` and `(tenant_id, action, created_at desc)` |

SQLAlchemy mapping note: the `audit_events.metadata` column is mapped to an attribute
named `event_metadata` because `metadata` is reserved by the declarative base.

pgvector:

- Phase 1 creates the `vector` extension only.
- No vector columns, embedding dimensions, HNSW indexes, operator classes, or distance
  operators are introduced in this change.
- The first retrieval migration will own dimension choice, `vector_cosine_ops`, HNSW
  parameters, and the `allowed_roles &&` prefilter index.

No `idempotency_keys` table is added in Phase 1. The partial unique pending-invite
index prevents duplicate pending invitations; generic idempotency arrives with
ingestion endpoints.

## RBAC / Security Check

| Surface | Owner | Admin | Editor | Viewer | Anonymous |
|---|---|---|---|---|---|
| `POST /v1/auth/login` | Allow | Allow | Allow | Allow | Allow |
| `GET /v1/auth/session`, `/csrf`, `POST /logout` | Own session | Own session | Own session | Own session | Deny |
| `GET /v1/invitations/{token}` | Public token preview | Same | Same | Same | Allow valid token only |
| `POST /v1/invitations/{token}/accept` | Public token + email | Same | Same | Same | Allow valid token only |
| `GET /v1/workspace` | Allow | Allow | Allow | Allow | Deny |
| `GET /v1/members` | Allow | Allow | Deny | Deny | Deny |
| `PATCH/DELETE /v1/members/{user_id}` | Allow, last-owner guard | Non-owner only; no equal/higher grant | Deny | Deny | Deny |
| `GET /v1/invitations` | Allow | Allow limited roles | Deny | Deny | Deny |
| `POST /v1/invitations` | Allow roles below owner | `editor`/`viewer` only | Deny | Deny | Deny |
| `DELETE /v1/invitations/{id}` | Allow | Only roles it may grant | Deny | Deny | Deny |
| `GET /v1/acl-labels` | Allow | Allow | Allow | Allow | Deny |
| `POST /v1/acl-labels` | Allow | Allow | Deny | Deny | Deny |
| `GET /v1/audit-events` | Allow | Allow | Deny | Deny | Deny |

Denied behavior:

- No session or invalid session: `401`.
- Authenticated but insufficient role: `403` with no protected data.
- Cross-tenant resource ID: `404`, indistinguishable from missing.
- Client-supplied tenant: ignored; the session tenant wins.
- CSRF missing/invalid: `403` and no state change.
- Invite token invalid/expired/used/revoked: generic `404`/`410`; no workspace details.
- Invite email mismatch: `403`/`422` without revealing the invited identity beyond the
  token preview the holder already has.

Secrets:

- Session and CSRF values are never logged or returned by `/auth/session`.
- Invite tokens are redacted from access logs.
- Audit metadata is redacted.
- Error responses do not include SQL, stack traces, or secrets.

## Verification

| Decision | Verification |
|---|---|
| Session lifecycle, rotation, CSRF, logout | `backend/tests/test_auth.py` API tests |
| Invite creation, email binding, replay, expiry, revocation | `backend/tests/test_invitations.py` |
| Role hierarchy, admin limits, last owner, member removal | `backend/tests/test_members.py` |
| Tenant isolation and cross-tenant `404` | `backend/tests/test_tenant_isolation.py` with two tenants |
| Audit required events, redaction, read access, atomicity | `backend/tests/test_audit.py` |
| Schema and pgvector extension | `alembic upgrade head`, `downgrade base`, `upgrade head`; query `pg_extension` |
| Contract and generated clients | `make generate`; Redocly lint; backend import; frontend typecheck |
| Frontend login/invite states | `frontend/src/features/auth/__tests__/login-page.test.tsx` |
| Frontend member states and last-owner action | `frontend/src/features/members/__tests__/members-page.test.tsx` |
| Frontend build and types | `cd frontend && npm run lint && npm run typecheck && npm run test && npm run build` |
| Backend quality | `cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest` |

## Risks / Trade-offs

- **In-process login rate limiting** → Phase 1 targets a single web process. Document
  that a shared store is required before horizontal scaling; keep the limiter behind a
  small interface so it can be replaced.
- **Synchronous DB access** → Simple and testable, but threadpool-bound under load.
  Revisit with async persistence before high-concurrency retrieval.
- **No owner transfer flow** → The bootstrap owner is the only owner path in Phase 1.
  This is safe but operationally limited; add a dedicated audited transfer flow next.
- **Invitation token in a URL** → Access logs and browser history can retain it. Redact
  request logs, keep the token single-use and short-lived, and avoid analytics.
- **Invite acceptance for an existing non-member user updates credentials** → This is
  effectively a controlled reset. It is bounded by email match and a valid invite;
  document it and audit acceptance.
- **Audit denial best-effort** → Denials do not mutate state, so their audit failure is
  logged rather than changing the denial. State-changing actions fail closed.
- **Cross-origin development** → Cookies and CSRF require an explicit CORS allowlist
  and `withCredentials`; production should serve the console and API same-origin.

## Migration Plan

1. Add the contract and run `make generate`; confirm generated clients compile.
2. Wire `alembic.ini` URL and file template, `alembic/env.py` metadata, and the
   pgvector import in `script.py.mako`.
3. Generate the initial timestamped migration; inspect constraints, indexes, and
   `CREATE EXTENSION IF NOT EXISTS vector` before applying.
4. Run `make db-up`, then `uv run alembic upgrade head`; verify tables and extension.
5. Run `uv run alembic downgrade base` and `upgrade head` once on the development
   database to verify the round-trip. The downgrade drops Phase 1 tables; it does not
   drop the `vector` extension.
6. Implement backend services/endpoints and tests; then frontend features and tests.
7. Rollback: stop the app, run `alembic downgrade base` only for a disposable
   environment. Production rollback uses a forward fix because the initial migration
   is the schema baseline.

## Open Questions

None that block implementation. Owner transfer, shared rate-limit storage, and generic
idempotency are explicitly deferred and do not change the Phase 1 specs, approach, or
task breakdown.
