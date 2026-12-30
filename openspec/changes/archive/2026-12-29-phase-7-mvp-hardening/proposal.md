# Proposal

## Why

Talipot's MVP features are implemented, but the repository does not yet prove the
full bootstrap-to-MCP journey, two-tenant isolation, migration round-trips,
failure behavior, performance targets, or release security gates in automation.
This change closes those verification and deployment-readiness gaps before the
MVP is declared releasable.

## What Changes

- **Added** repeatable end-to-end coverage for bootstrap, invitation acceptance,
  collection creation, upload, ingestion readiness, search, API-key creation,
  and MCP access, including denied-role paths.
- **Added** disposable PostgreSQL/pgvector migration upgrade, `alembic check`,
  index/extension, and downgrade verification.
- **Added** two-tenant security coverage across tenant-owned resources and
  failure-injection coverage for database, model, storage, parser, worker,
  API-key revocation, and audit failures.
- **Added** repeatable load/performance checks for five tenants, 1,000
  documents, and 10,000 chunks, including search p95 and query-plan evidence.
- **Added** production container hardening, dependency/secret/container scans,
  CI PR gates, nightly E2E/performance gates, and coverage thresholds.
- **Added** a time-bounded Pillow security exception record for
  `Pillow 13.0.0` / `CVE-2026-137940`, with scan visibility preserved.
- **Modified** release documentation and verification commands to distinguish
  passing, unavailable, and explicitly approved-exception results.
- No REST or MCP product endpoint is removed or changed by this proposal.

## In Scope

- Release-readiness tests and automation for the complete MVP surface.
- PostgreSQL-backed integration, migration, security, failure, and performance
  verification.
- E2E browser coverage using the repository's proposed Playwright strategy.
- Container and production-configuration hardening required by `docs/security.md`.
- CI enforcement for contract, lint, test, build, migration, dependency, secret,
  container, and coverage gates.
- Documentation of the approved Pillow exception and its review deadline.

## Out of Scope

- Chat, answer generation, LLM orchestration, SSO/SAML, billing, email, mobile
  clients, webhooks, public sharing, semantic chunking, custom parsers, or
  per-collection embedding models.
- New REST/MCP business capabilities or authorization policy changes.
- Replacing PostgreSQL/pgvector, FastEmbed, the worker architecture, or the
  current local-storage abstraction.
- Suppressing, hiding, or downgrading dependency/security scan findings.

## Compatibility Impact

- **Classification:** None.
- **Affected consumers:** Contributors, CI runners, release operators, and
  deployment environments; existing REST, MCP, database, and frontend clients
  retain their current behavior.
- **Old behavior:** Verification is primarily local/manual, and the unresolved
  Pillow finding keeps the release gate open.
- **New behavior:** The change adds release-process artifacts and reports the
  Pillow finding as an explicit, time-bounded exception while continuing to
  surface the original scan result; application consumers observe no changed
  API or persistence behavior.
- **Migration/deprecation plan:** No application-data migration is expected.
  CI/container configuration is additive. The Pillow exception must be reviewed
  by 2027-03-29 and removed when a fixed dependency is available.
- **Approval status:** Approved for implementation by the user on 2026-12-29.
- **Approver:** User/requester.
- **Rationale:** The user explicitly approved a 90-day exception owned by the
  Engineering Lead, without weakening scan visibility.

## Decisions Requiring User Approval

None. The user approved the complete Phase 7 scope and a 90-day Pillow
exception owned by the Engineering Lead, with review on 2027-03-29.

## Capabilities

### New Capabilities

- `operations/release-readiness`: Automated release gates, evidence
  classification, and safe exception handling for MVP verification.

### Modified Capabilities

- None. Existing runtime capabilities retain their product requirements; this
  change adds a release-process capability around them.

## Impact

### Contract

- `contracts/openapi.yaml` is expected to remain unchanged; generated clients
  must remain clean after `make generate`.

### Database/Migration

- `backend/alembic.ini` and `backend/alembic/env.py` may be adjusted only as
  required to make disposable-database checks deterministic.
- Existing timestamped migrations and PostgreSQL/pgvector extension/index
  definitions will be verified; no new application table is planned.

### Backend

- `backend/pyproject.toml`, `backend/uv.lock`, `backend/tests/conftest.py`,
  integration/security/failure/performance test modules, and migration test
  helpers.
- Test fixtures and scripts must use synthetic data and must not log secrets,
  document content, storage keys, or database credentials.

### Frontend

- `frontend/package.json`, `frontend/package-lock.json`, Playwright
  configuration, and E2E specs for the critical user journeys. Existing
  generated API hooks/types remain the only API client surface.

### Release and Documentation

- `.github/workflows/ci.yml`, `.github/workflows/nightly.yml`, container
  build/runtime files, release verification scripts, `docs/security.md`,
  `docs/testing-strategy.md`, `docs/mvp-roadmap.md`, and a new ADR documenting
  the Pillow exception.

### Verification

- PR gates: contract generation, backend/frontend lint and tests, frontend
  build, migration checks, dependency/secret scans, and coverage thresholds.
- Nightly/release gates: E2E, load/performance, query plans, model smoke,
  container scan, and full security scan.
