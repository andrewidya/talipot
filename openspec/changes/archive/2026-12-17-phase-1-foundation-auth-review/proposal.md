# Proposal

## Why

The archived Phase 1 foundation reports successful implementation and verification,
but a focused security and contract review identified gaps in production fail-closed
configuration, secret exposure controls, abuse limits, session behavior, frontend
session transitions, and contract/runtime parity. These gaps must be reviewed against
the source implementation and fixed before the authentication foundation is treated as
ready for integration.

## What Changes

Change types: **Added** review evidence and security/regression tests. **Modified**
authentication, invitation, workspace-access, audit, contract, configuration,
backend, frontend, and migration behavior where a finding is confirmed. **Removed**:
none.

- Review the implementation at `HEAD` against the archived Phase 1 proposal, design,
  tasks, and the active authentication, workspace-access, and audit specifications.
- Produce `review-report.md` with findings ordered by severity and containing file,
  line, impact, remediation, and verification evidence.
- Apply confirmed fixes for production configuration validation, API origin trust,
  invitation token handling, authenticated `401` transitions, stale session cache,
  role-aware member controls, input/resource limits, session heartbeat behavior,
  audit failure observability, and other accepted security findings.
- Reconcile OpenAPI, generated clients, and runtime behavior for input limits,
  security/cache headers, pagination, and generic error responses.
- Resolve review questions about audit append-only enforcement, singleton workspace
  guarantees, audit action taxonomy, migration history, and configurable cookie names
  using repository and database evidence before changing behavior.
- Add or update tests for authentication, authorization failure, cross-tenant
  isolation, CSRF mutation safety, invitation abuse, secret redaction, production
  configuration, failure paths, frontend session transitions, and contract parity.
- Re-run the complete repository verification suite and record the evidence in the
  review report.

## In Scope

- The archived Phase 1 authentication and workspace foundation only.
- Backend and frontend security behavior required by the active repository
  constitutions.
- OpenAPI/generated-client parity and migration verification needed to close findings.
- Remediation of confirmed findings, including low-severity findings when they do not
  conflict with the active specifications.

## Out of Scope

- Document ingestion, parsing, chunking, embeddings, retrieval, collections, API keys,
  MCP, billing, or other Phase 2 functionality.
- OAuth, SSO, SAML, social login, MFA, password reset, email delivery, or owner
  transfer.
- Production deployment manifests, reverse proxy configuration, TLS termination, or
  external secret-manager integration beyond application fail-closed validation.
- Implementing a behavior change solely because it appears in a review question when
  source, contract, or database evidence does not establish a defect.

## Capabilities

### New Capabilities

None. This change hardens and verifies existing Phase 1 capabilities.

### Modified Capabilities

- `identity/authentication`: tighten production configuration, session lifecycle,
  CSRF/session transitions, login abuse controls, and invite acceptance safeguards.
- `identity/workspace-access`: preserve tenant/RBAC boundaries while correcting member
  administration UX, invitation limits, and workspace invariants where required.
- `audit/event-log`: strengthen append-only verification, failure observability,
  action coverage, redaction, and atomicity evidence where required.

## Impact

### Contract

- `contracts/openapi.yaml` — input bounds, security/cache headers, pagination/error
  parity, and any confirmed response contract corrections.
- `backend/app/schemas/generated/models.py` — regenerated only.
- `frontend/src/api/generated/index.ts` — regenerated only.

### Database / Migration

- `backend/alembic/versions/<timestamp>_phase1_auth_review.py` — added only if the
  review confirms a forward migration is required for an accepted database finding.
- Existing migration files and model metadata — reviewed; no historical migration will
  be rewritten to hide an incompatibility.

### Backend

- `backend/app/core/config.py`, `security.py`, `rate_limit.py`, `logging.py`.
- `backend/app/main.py`, `backend/app/api/deps.py`.
- `backend/app/api/v1/invitations.py`, `members.py`.
- `backend/app/services/auth.py`, `invitations.py`, `bootstrap.py`, `audit.py`.

### Frontend

- `frontend/src/lib/api-client.ts`.
- `frontend/src/features/auth/login-page.tsx`, `accept-invitation-page.tsx`,
  `session-gate.tsx`.
- `frontend/src/features/members/members-page.tsx`, `member-table.tsx`,
  `member-access-dialog.tsx`.

### Tests and Evidence

- Existing backend authentication, invitation, member, tenant-isolation, audit,
  logging, schema, and health tests.
- New or updated backend tests for production settings, abuse limits, CSRF mutation
  safety, session heartbeat, audit failure behavior, and migration evidence.
- Existing and new frontend tests for API configuration, interceptor behavior, cache
  invalidation, invitation token handling, and role-aware member controls.
- `review-report.md` with the final findings, remediation status, and command evidence.
