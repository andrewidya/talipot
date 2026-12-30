# Design

## Context

The current repository already has a PostgreSQL/pgvector Compose service,
session-scoped database fixtures, generated REST clients, frontend component
tests, and production configuration validation. There is no GitHub Actions
workflow, browser E2E harness, release-sized performance harness, container
image definition, or machine-readable security-exception record. See
`proposal.md` and `specs/operations/release-readiness/spec.md` for the
motivation and behavior contract.

The design must preserve the existing API and database behavior. It adds
verification and delivery infrastructure around the existing services rather
than adding product endpoints.

## Goals / Non-Goals

**Goals:**

- Make the critical MVP journey reproducible against disposable PostgreSQL and
  pgvector services.
- Make tenant/RBAC security assertions, migration integrity, failure behavior,
  performance targets, and scan results release-blocking and auditable.
- Keep fast PR feedback separate from slow nightly/release verification.
- Preserve scan visibility while allowing only the approved, expiring Pillow
  exception.
- Produce logs and reports that contain no credentials, API-key secrets,
  session/CSRF tokens, storage keys, or document content.

**Non-Goals:**

- No new REST or MCP operation, schema, table, migration, authorization rule,
  or client-facing product workflow.
- No replacement of the current PostgreSQL/pgvector, FastEmbed, worker, or
  storage architecture.
- No runtime support for chat, generation, SSO, billing, email, mobile, or
  post-MVP ingestion features.

## Decisions

### 1. Use GitHub Actions with PostgreSQL service containers

PR and nightly workflows will run from a pinned Python/Node environment and a
`pgvector/pgvector:pg16` service. The existing `compose.yaml` remains the local
developer path; CI will use an isolated database name and
`TEST_DATABASE_URL`.

**Why:** the repository already specifies PostgreSQL 16 + pgvector and uses
disposable databases in `backend/tests/conftest.py`. Service containers avoid
adding a testcontainers runtime dependency and make CI startup explicit.

**Alternative considered:** Testcontainers. Rejected for this change because it
would add another container lifecycle abstraction without changing the
database contract.

### 2. Use Playwright for browser E2E

Browser scenarios will live under `frontend/e2e/` and run against a seeded
backend and frontend. Test setup will create synthetic tenants, members,
collections, documents, and API keys through existing supported flows or
test-only bootstrap helpers; it will not add production bypass endpoints.

The E2E suite will cover loading, empty, error, forbidden, and mutation-pending
assertions where those states are part of the critical journey. Application
code will continue to use generated hooks/types from `@/api/generated`; E2E
helpers may use Playwright's browser/API primitives only for test orchestration.

**Why:** Playwright is already the named P1 strategy in
`docs/testing-strategy.md` and supports browser, API setup, screenshots, and
trace artifacts in one tool.

**Alternative considered:** Vitest browser mode or Cypress. Vitest remains the
component-test tool, while Cypress would introduce a second browser strategy
not present in the project guidance.

### 3. Keep performance tests isolated from PR correctness tests

A marked backend performance suite will generate deterministic synthetic data
for five tenants, 1,000 documents, and 10,000 chunks in a dedicated disposable
database. It will measure top-20 search with rerank disabled and enabled, record
p95 latency, and capture `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` for vector,
keyword, and selective ACL queries. The suite will fail on the roadmap
thresholds and preserve sanitized result summaries.

**Why:** release-size data and model inference are too slow and variable for
every pull request, but the thresholds must be executable rather than prose.

**Alternative considered:** a third-party benchmark service. Rejected because
the MVP requires local PostgreSQL/model behavior and no external customer data.

### 4. Treat security exceptions as structured, expiring records

The exception will be represented in a machine-readable
`security/dependency-exceptions.yaml` record and explained in
`docs/adr/0002-pillow-security-exception.md`. The record will contain the
package, vulnerability, affected version, owner, approver, approval date,
review/expiry date, rationale, compensating controls, and removal condition.

CI will run the dependency scan normally, retain the raw finding, and compare
the result only to the explicit exception record. It will fail if the record is
malformed, expired, broader than the finding, or used to hide a different
finding.

**Why:** a prose-only exception is auditable by humans but difficult to enforce
without accidentally suppressing unrelated vulnerabilities.

**Alternative considered:** an inline scanner ignore flag. Rejected because it
weakens scan visibility and can silently suppress future findings.

### 5. Add minimal hardened application images

The change will add separate backend and frontend production image definitions
with pinned base-image families, non-root runtime users, no development
credentials, read-only model/storage expectations where supported, explicit
health checks, and a narrow runtime file set. Trivy will scan the built images.
The database remains the existing pgvector service and is not rebuilt here.

**Why:** there are currently no application image definitions to scan, so a
container gate would otherwise be non-operative.

**Alternative considered:** scan only the development database image. Rejected
because it would not cover the application supply chain or runtime hardening.

### 6. Make generated artifacts and coverage explicit CI gates

The contract job will run `make generate` and fail if the working tree changes.
Backend coverage will enforce the overall 85% target and report the
auth/authorization, ingestion, and retrieval scopes against their 90% target.
Frontend will use Vitest coverage with a 75% component threshold. Existing
tests remain the source of behavior coverage; new tests are created alongside
each new failure, isolation, E2E, migration, and performance behavior.

**Why:** generated-client drift and unmeasured security-critical code are both
release risks already identified by repository guidance.

## Data, SQL, and pgvector Impact

**No DB/pgvector schema impact.** No tables, columns, constraints, migrations,
or indexes are added or changed. Existing migrations are exercised on a
disposable PostgreSQL database. Verification includes the `vector` extension,
HNSW `vector_cosine_ops`, GIN `tsvector`, unique/partial indexes, upgrade from
base, `alembic check`, and downgrade to base. Performance verification uses
`EXPLAIN ANALYZE` to confirm tenant/ACL predicates and index behavior before
ranking.

## Security and Authorization Check

- **Assets:** documents, chunks, embeddings, ACL labels, memberships, sessions,
  CSRF tokens, API keys, audit events, model artifacts, and storage objects.
- **Trust boundaries:** browser-to-API, MCP client-to-API, CI runner-to-service
  containers, API/worker-to-PostgreSQL, and API/worker-to-storage/model files.
- **Read/write authority:** E2E setup may bootstrap synthetic data; application
  mutations remain governed by existing session/CSRF/RBAC policy. Owners/admins,
  editors, viewers, and API keys are tested using their existing permissions.
- **Denied cases:** anonymous access, viewer/editor escalation, missing ACL
  labels, cross-tenant IDs/lists/search/delete, revoked/expired keys, invalid
  CSRF, and MCP tenant/ACL override attempts.
- **Limits:** reuse current upload, parser, chunk, query, top-k, candidate,
  worker, rate-limit, and pagination bounds; performance data generation is
  bounded to the release fixture size.
- **Secret handling:** CI secrets are environment-injected; no secret is placed
  in command arguments, fixtures, screenshots, traces, logs, artifacts, or
  browser storage. E2E uses synthetic credentials and redacts failure output.
- **Failure behavior:** injected failures must return stable errors, preserve
  rollback/fencing/audit policy, and avoid SQL, stack traces, content, paths,
  or credentials.

Verification methods are: pytest/API assertions for access decisions, migration
round-trip tests for schema state, `EXPLAIN ANALYZE` for query plans, Playwright
assertions for browser behavior, scanner output plus exception-record validation
for supply chain results, and CI artifact inspection for redaction.

## Compatibility Impact

- **Classification:** None.
- **Affected consumers:** CI runners, contributors, and release operators.
  Existing API, MCP, frontend, and persisted data consumers are unaffected.
- **Old behavior:** No standardized automated release gate or application image
  exists; dependency findings are reported manually.
- **New behavior:** CI runs the defined gates and produces explicit evidence;
  the approved Pillow finding remains visible as an expiring exception. No
  application API or persistence behavior changes.
- **Migration/deprecation plan:** No data migration. New CI/image files roll out
  with the feature branch. Remove the Pillow record after upgrading to a fixed
  Pillow release, or replace it only through a newly approved exception.
- **Approval status:** Approved by the user on 2026-12-29.
- **Approver:** User/requester.
- **Rationale:** Full Phase 7 scope and a 90-day Engineering Lead-owned Pillow
  exception were explicitly approved.

## Risks / Trade-offs

- **[Risk]** Performance tests are noisy on shared CI runners → run them nightly
  and on release, record environment metadata, and require repeated p95 samples
  before treating a regression as actionable.
- **[Risk]** E2E traces or screenshots could contain sensitive data → use only
  synthetic fixtures, redact output, and upload artifacts only on failure after
  a content-safe check.
- **[Risk]** Coverage thresholds encourage shallow tests → retain the RBAC
  matrix, two-tenant assertions, failure injection, and code review evidence as
  independent gates.
- **[Risk]** A malformed exception record could weaken dependency scanning →
  validate schema, package/version/CVE exactness, owner, approval, and expiry in
  CI; never pass unknown findings.
- **[Risk]** Container images drift from runtime assumptions → build from the
  same lockfiles used locally, run health checks, scan every image, and document
  required writable mounts explicitly.
- **[Risk]** Migration checks can destroy a developer database if misconfigured →
  require a disposable database URL in migration jobs and fail closed when the
  target does not have the test naming/connection marker.

## Migration Plan

1. Add test dependencies, CI workflow definitions, exception metadata, image
   definitions, and test harnesses on the feature branch.
2. Run the contract, lint, unit/integration, migration, frontend, scan, and
   coverage gates locally where tools and PostgreSQL are available.
3. Build the hardened images and run container scans in CI.
4. Run nightly E2E, model smoke, performance, query-plan, and full security
   gates; retain only sanitized reports.
5. Release only after all required gates pass or the explicitly approved Pillow
   exception is the sole known dependency finding and remains before
   2027-03-29.

Rollback is configuration-only: disable the new release workflow or revert the
feature branch. No application schema or persisted data rollback is required.
If an image is rejected, the previous image remains the deployment candidate
while the source branch is corrected; the security exception must not be
extended implicitly.

## Open Questions

None. Remaining implementation details are constrained by the existing
repository guidance and do not change the approved scope or observable product
behavior.
