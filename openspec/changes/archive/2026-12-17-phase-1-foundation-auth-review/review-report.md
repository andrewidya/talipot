# Phase 1 Foundation Auth Review

## Review Scope

Reviewed the implementation at `HEAD` against:

- `openspec/changes/archive/2026-12-16-phase-1-foundation-auth/`
- Active specs under `openspec/specs/identity/` and `openspec/specs/audit/`
- `contracts/openapi.yaml`
- Backend and frontend constitutions
- Runtime source, migrations, and existing tests

This is the baseline report. Findings remain open until remediation and verification
evidence are recorded below.

## Findings

### High

#### H-1 Production configuration fails open

- **Location:** `backend/app/core/config.py:7-22,37-43`; `frontend/src/lib/api-client.ts:3-6`
- **Impact:** Production can use development defaults for database, session secret, CORS,
  and frontend API origin. A missing frontend origin silently falls back to localhost,
  and arbitrary API origins are accepted.
- **Remediation:** Validate production settings before startup/build; require explicit
  secrets, database URL, trusted HTTPS API origin, and credentialed CORS allowlist.
- **Verification:** Add invalid-production-settings tests and verify startup/build fail
  closed without sending credentials to an untrusted origin.
- **Status:** Resolved. Production settings/API origin validation and startup fail-closed checks were added; tests pass.

#### H-2 Invitation tokens can reach access logs and browser infrastructure

- **Location:** `backend/app/main.py:44-52`; `backend/Makefile:56-57`;
  `frontend/src/features/auth/accept-invitation-page.tsx:24-35`
- **Impact:** Application path redaction does not guarantee that Uvicorn's default
  access logger redacts the bearer token. Invitation preview/accept responses and the
  invitation page do not establish complete no-store/referrer/history protection.
- **Remediation:** Configure the actual server access logger, emit no-store and
  referrer-policy headers, and replace the consumed invitation URL.
- **Verification:** Capture application and Uvicorn access logs and assert token absence;
  test sensitive response headers and post-accept URL state.
- **Status:** Resolved. Uvicorn access logging is disabled in favor of redacted application logging; invitation responses use `no-store` and `no-referrer`, the frontend document declares `no-referrer`, and the consumed URL is replaced.

### Medium

#### M-1 Public authentication work is insufficiently bounded

- **Location:** `contracts/openapi.yaml` authentication/invitation schemas;
  `backend/app/services/invitations.py:128-154`; `backend/app/api/v1/invitations.py:54-95`
- **Impact:** Password/body limits and invitation acceptance throttling are incomplete;
  repeated valid-token acceptance attempts can trigger expensive password hashing.
- **Remediation:** Add contract limits, request-size guards, acceptance throttling, and
  bounded limiter storage while preserving generic public errors.
- **Verification:** Oversized input, retry, repeated acceptance, and limiter eviction tests.
- **Status:** Resolved. Contract bounds, a 64 KiB application request-body limit, bounded limiter storage, and invitation acceptance throttling were added; tests pass.

#### M-2 Login timing can distinguish unknown accounts

- **Location:** `backend/app/services/auth.py:71-87`
- **Impact:** Existing users invoke Argon2 verification while unknown emails return
  earlier, creating a timing signal despite a generic response.
- **Remediation:** Perform equivalent dummy password verification for unknown users.
- **Verification:** Security tests cover both response shape and constant-work path.
- **Status:** Resolved. Unknown accounts perform dummy Argon2 verification before returning the generic failure.

#### M-3 Session heartbeat behavior diverges from the design

- **Location:** `backend/app/services/auth.py:176-185`; `backend/app/db/session.py:13-18`
- **Impact:** Read requests update expiry in memory but the request session is not always
  committed, and the documented five-minute heartbeat limit is not enforced.
- **Remediation:** Persist heartbeat updates at a bounded interval using controlled
  transaction behavior.
- **Verification:** Active-read, idle-expiry, absolute-expiry, and write-frequency tests.
- **Status:** Resolved. Session heartbeat persistence is bounded to the configured five-minute interval and cookie reads use the configured cookie name.

#### M-4 Bootstrap password is exposed through process arguments

- **Location:** `backend/app/services/bootstrap.py:84-99`
- **Impact:** `--password` can appear in process listings and shell history.
- **Remediation:** Read the password from a secure prompt or stdin and avoid argv secrets.
- **Verification:** CLI tests assert secure input behavior and absence of password argv.
- **Status:** Resolved. Bootstrap now reads the password using `getpass` rather than argv.

#### M-5 Frontend does not handle authenticated invitation revoke `401`

- **Location:** `frontend/src/lib/api-client.ts:29-38`
- **Impact:** All invitation URLs are excluded from session-expiry handling, including
  authenticated revoke. Expired sessions can leave stale CSRF and query state.
- **Remediation:** Exclude only public preview/accept routes and handle revoke as a
  protected mutation.
- **Verification:** Interceptor tests cover revoke, member mutations, and session expiry.
- **Status:** Resolved. Protected invitation revocation now triggers the same session-expiry handling as other authenticated mutations; public preview/accept remain exempt.

#### M-6 Tenant-sensitive frontend cache can survive identity changes

- **Location:** `frontend/src/features/auth/login-page.tsx:39-44`;
  `frontend/src/features/members/members-page.tsx:26-32`
- **Impact:** Cached members and authorization controls can be rendered while a new
  identity is loading.
- **Remediation:** Clear or namespace session-sensitive query state on login, invite
  acceptance, and expiry.
- **Verification:** Identity-switch tests assert no prior tenant data is rendered.
- **Status:** Resolved. Login, invitation acceptance, and session expiry clear session-sensitive query state before the next identity loads.

#### M-7 Member UI is not fully role-aware

- **Location:** `frontend/src/features/members/member-table.tsx:31-69`;
  `frontend/src/features/members/member-access-dialog.tsx:41-49`
- **Impact:** ACL-only edits on the only owner are disabled, while admins can see role
  choices the backend will reject.
- **Remediation:** Disable only unsafe owner role/removal actions and filter grants by
  the current principal's effective authority.
- **Verification:** Add owner/admin/editor/viewer and last-owner UI tests.
- **Status:** Resolved. Last-owner ACL editing remains available, unsafe removal remains disabled, admin role choices are filtered, and admin-to-admin ACL-only edits omit the forbidden role mutation.

#### M-8 OpenAPI and runtime pagination/error behavior diverge

- **Location:** `contracts/openapi.yaml:489-501`; `backend/app/api/v1/members.py:37-50`;
  `backend/app/api/v1/invitations.py:98-122`; `backend/app/main.py:67-135`
- **Impact:** Contracted cursor/default behavior is not implemented, and unexpected
  failures have no declared generic error response.
- **Remediation:** Implement the declared pagination/error behavior or update the
  contract first, then regenerate clients and add runtime parity tests.
- **Verification:** Contract tests assert parameters, responses, headers, and runtime
  status behavior.
- **Status:** Resolved. Member/invitation cursor pagination and bounded limits now match the contract; unexpected failures return the generic error envelope.

### Low

#### L-1 Denial audit-write failures are silent

- **Location:** `backend/app/main.py:90-108`
- **Impact:** Denials remain enforced, but operational diagnosis loses evidence when the
  best-effort audit write fails.
- **Remediation:** Emit sanitized logging/metrics without secrets.
- **Verification:** Inject audit failure and assert denial plus sanitized failure signal.
- **Status:** Resolved. Denial and mutation audit-write failures emit sanitized operational warnings without exception details.

## Review Question Resolutions

- Audit append-only behavior was absent at the database boundary; migration
  `20261217_1719_audit_events_append_only.py` now adds a rejecting trigger.
- One-workspace enforcement remains bootstrap-only with the existing transaction
  advisory lock; database-level singleton enforcement is deferred because operator
  access is the current threat model and no contract requires arbitrary direct inserts.
- Role-only and ACL-only member changes now emit `member.role_changed` and
  `member.acl_changed`; combined changes retain `member.access_changed`.
- The existing anonymous-audit migration was verified through downgrade/upgrade
  round-trip and was not rewritten; its data-safe no-op downgrade remains historical.
- All backend cookie reads and writes now use the configured `session_cookie_name`.

## Verification Record

| Check | Status | Evidence |
|---|---|---|
| Static contract/runtime review | Complete | Findings H-1 through L-1 above |
| Contract lint and generation | Complete | `make generate` and `npx @redocly/cli lint contracts/openapi.yaml` passed; generated backend/frontend clients were regenerated |
| Lint | Complete | `make lint` passed Ruff check/format, ESLint, and TypeScript |
| Backend tests | Complete | `uv run pytest` passed: 46 backend tests, including oversized-body and sanitized audit-failure coverage |
| Frontend tests/build | Complete | `npm run test -- --run` passed: 23 frontend tests; `npm run build` passed with no build errors |
| Migration/schema verification | Complete | `alembic check`, downgrade/upgrade round-trip, and pgvector extension query passed; append-only trigger migration is at head |
| Dependency/secret scanning | Complete | `npm audit` and `pip-audit` found no known vulnerabilities; manual secret scan and `git diff --check` passed |

## Disposition Log

All findings are resolved in the current worktree. Final verification commands and
their results are recorded above; the remaining integration decision is whether to
archive this OpenSpec change after review.
