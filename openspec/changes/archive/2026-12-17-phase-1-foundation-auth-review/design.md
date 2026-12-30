# Design

## Context

See `proposal.md` for motivation. The implementation is already present on the
feature worktree, and the archived Phase 1 change records successful verification.
This change adds a review gate followed by targeted remediation; it is not a new
authentication architecture.

The review must use the active specs, backend/frontend constitutions, OpenAPI contract,
runtime source, migrations, tests, and reproducible command evidence. Generated files
remain outputs of `make generate` and are never hand-edited.

## Goals / Non-Goals

**Goals:**

- Establish a severity-ordered review report before closing the change.
- Fix confirmed security, correctness, contract, and verification gaps without changing
  unrelated Phase 2 scope.
- Make production authentication fail closed and keep bearer values out of logs,
  referrers, caches, browser storage, and stale client state.
- Preserve tenant-scoped RBAC and transaction boundaries while improving failure-path
  evidence.
- End with reproducible contract, migration, backend, frontend, security, and test
  evidence.

**Non-Goals:**

- Replacing cookie sessions, introducing OAuth/MFA, or redesigning the Phase 1 domain.
- Adding RLS, vector columns, vector indexes, retrieval queries, or ingestion behavior.
- Treating an unconfirmed review question as a defect without source or database
  evidence.

## Decisions

### 1. Review first, then remediate confirmed findings

The review report is the decision record. Each finding must include severity, file and
line, impact, remediation, and verification evidence. Findings that cannot be
reproduced or contradicted by the active contract are recorded as rejected or deferred
rather than implemented speculatively.

Alternative: apply every review suggestion immediately. Rejected because it could
change externally visible behavior without evidence and would make the review
non-auditable.

### 2. Keep contract, runtime, and generated clients synchronized

Any externally visible input, header, pagination, or error change starts in
`contracts/openapi.yaml`. `make generate` then regenerates Pydantic and TypeScript
outputs. Contract tests check more than path existence: limits, security declarations,
headers, response shapes, and runtime status behavior must agree.

Alternative: patch backend or frontend independently. Rejected because it recreates
the parity gap under review.

### 3. Fail closed at production settings construction

Production settings validate explicit database/API configuration, trusted origins,
credentialed CORS, secure cookies, and non-development secrets before the app serves
requests. Development defaults remain available only outside production. The review
will determine whether `SESSION_SECRET` is required for token derivation or should be
removed as misleading configuration; it will not silently leave an unused security
setting.

Verification: settings unit tests for valid production configuration and each invalid
configuration, plus an application startup test that fails before serving requests.

### 4. Bound public authentication work and preserve generic failures

Login and invitation acceptance validate body and field limits before Argon2 or other
expensive work. Unknown-login verification uses equivalent password work where needed
to avoid a simple account-existence timing distinction. Invitation acceptance gets
bounded abuse controls, and the limiter uses bounded key cleanup. All public failures
remain generic and do not reveal account, tenant, or invitation state.

Verification: invalid/unknown login tests, oversized-body tests, repeated acceptance
tests, retry behavior tests, and limiter eviction/concurrency tests.

### 5. Protect session and invitation state across server and client boundaries

The server will redact invitation paths from the actual deployed access-log path,
return `no-store` for session, CSRF, and invitation-sensitive responses, and emit a
referrer policy suitable for one-time bearer URLs. The frontend keeps CSRF only in
memory, treats authenticated invitation revocation like every other protected
mutation, clears session-sensitive query state on identity changes, and replaces the
invitation URL after successful consumption.

Verification: middleware/header tests, log-capture tests including Uvicorn access-log
configuration, frontend interceptor tests, browser-history/referrer assertions where
available, and stale-cache identity-switch tests.

### 6. Preserve authorization at the database query boundary

Every member, invitation, workspace, and audit query remains constrained by the
principal tenant. Owner/admin authority is enforced server-side; editor/viewer
requests receive `403` with no protected data. Admin controls cannot grant or manage
owners. The last-owner lock remains serialized on the tenant row, while ACL-only
updates remain possible when no owner role change occurs.

Verification: two-tenant API tests, forged-request tests for each role, last-owner
concurrency tests, and SQL/query inspection confirming tenant predicates precede result
exposure.

### 7. Keep audit actions atomic and observable

State-changing operations and required audit inserts commit together. A required audit
failure rolls back the mutation and emits sanitized operational evidence. A denied
operation remains denied if its best-effort audit write fails, but the failure is
observable. Role-only and ACL-only member changes use distinguishable action values.

The database append-only question is resolved from the actual deployment privilege
model. If application privileges or a trigger are required, add a forward timestamped
migration; never rewrite an applied migration or use a data-unsafe downgrade.

Verification: injected audit failure tests, redaction tests, action taxonomy tests,
database privilege/trigger inspection, and disposable-database migration round-trip.

### 8. Use generated hooks and explicit frontend state handling

Frontend changes stay in `src/features/auth/` and `src/features/members/`, use the
existing generated hooks and types from `@/api/generated`, and preserve the installed
base-nova primitives. Loading, empty, error, forbidden, expired-session, and
mutation-pending states remain explicit. No manual fetch/axios calls or duplicated API
types are added.

Verification: colocated Vitest/Testing Library tests for security and state
transitions, followed by lint, typecheck, test, and production build.

## SQL / Schema Impact

Default outcome: **No DB/pgvector impact**. Existing Phase 1 tables, columns, foreign
keys, constraints, indexes, and the `vector` extension are reviewed but not rewritten.
No vector column, HNSW index, operator class, distance operator, or retrieval query is
introduced.

If append-only enforcement is proven absent at the database boundary, add one
timestamped forward migration containing only the required audit privilege or trigger
constraint. Verify with `alembic check`, upgrade/downgrade/upgrade on a disposable
PostgreSQL + pgvector database, and a direct denied mutation test. The migration must
not drop the `vector` extension or rewrite historical migrations.

## RBAC / Security Check

The browser, invitation URL, session cookie, CSRF token, generated client, application
logs, database audit rows, and production configuration are the protected assets.
Trust boundaries are the public API, cookie-authenticated API, frontend runtime,
database session, and operational log pipeline.

- Anonymous users may log in or use a valid invitation only; they cannot read or mutate workspace data.
- Owners may administer all Phase 1 workspace actions subject to last-owner protection.
- Admins may administer non-owner members and only grant/revoke roles they are allowed to grant.
- Editors and viewers may not administer members, invitations, labels, or audit events.
- Every protected query uses the authenticated tenant; client-supplied tenant IDs are ignored.
- Cross-tenant identifiers return `404`; insufficient roles return `403` without protected data.
- Missing/invalid CSRF or untrusted origin causes `403` before mutation.
- Session, CSRF, invitation, password, and API-key secrets are hashed or kept in memory only and never logged.
- Oversized, repeated, or expensive public requests are bounded and fail without state mutation.
- Unexpected failures use a generic error envelope with a request ID and no SQL, stack trace, or secret.

## Frontend Design

Auth changes use `src/features/auth/` and existing `src/components/ui/` primitives;
member changes use `src/features/members/` with the existing dialog, select, checkbox,
alert, skeleton, badge, and table primitives. Data access remains through generated
hooks/types only. Each affected surface explicitly handles Loading, Empty, Error,
Forbidden, expired-session, and mutation-pending states.

## Risks / Trade-offs

- **Stricter production startup** → Misconfigured deployments fail early instead of serving insecure defaults; development behavior remains unchanged.
- **More aggressive cache clearing** → A login or expiry may refetch visible data; stale tenant data is safer than preserving cache warmth across identities.
- **Additional public throttling** → Legitimate invite retries may be delayed; return retry guidance and keep limits configurable.
- **Access-log changes depend on deployment** → Test the application logger and Uvicorn command/configuration, and document any reverse-proxy responsibility.
- **Audit privilege enforcement may require deployment-specific grants** → Keep the application behavior correct and make the database boundary explicit rather than claiming trigger enforcement without evidence.
- **Pagination parity may change response volume** → Follow the contract and add cursor tests before changing frontend rendering.

## Migration Plan

1. Record the baseline review findings and evidence in `review-report.md`.
2. Update the OpenAPI contract first when an external behavior changes, then run `make generate`.
3. Add a forward migration only if the database review confirms a schema or privilege requirement; inspect and validate it before application.
4. Apply backend remediation and security tests, then frontend remediation and state tests.
5. Run contract lint/generation, migration checks, backend/frontend lint and tests, frontend build, dependency scanning, and secret scanning.
6. For rollback, revert application code through a normal feature commit. Do not downgrade the baseline in production; use a forward migration for deployed schema changes.

## Open Questions

None block the design. The audit privilege model, singleton workspace invariant,
action taxonomy, migration history, and cookie-name behavior are review decisions with
explicit evidence and verification tasks, not unresolved implementation choices.
