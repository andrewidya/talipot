# release-readiness Specification

## Purpose

Provides an auditable release-readiness process that proves Talipot's MVP
security, reliability, performance, migration, and critical-user-flow gates
before a release is approved.

## Requirements

### Requirement: Critical MVP flows are verified end to end

The release process SHALL verify the bootstrap, invitation, collection, upload,
ingestion, search, API-key, and MCP flows against a disposable environment.

#### Scenario: Critical flow succeeds

- **WHEN** the end-to-end suite runs against a clean environment
- **THEN** it completes each supported critical flow and records a pass or
  actionable failure without exposing credentials or document content

#### Scenario: Critical authorization path is denied

- **WHEN** an unauthorized role or cross-tenant principal attempts a protected
  flow
- **THEN** the request is denied with the documented generic behavior and the
  suite records the denial as a security assertion

### Requirement: Tenant isolation is release-blocking

The release process SHALL test every tenant-owned resource family with at least
two tenants and SHALL fail when a principal can read or mutate another tenant's
resource.

#### Scenario: Cross-tenant identifier is used

- **WHEN** a tenant A principal supplies a tenant B resource identifier
- **THEN** the operation returns the documented not-found or empty-result
  behavior and no tenant B data is returned

#### Scenario: Cross-tenant list is requested

- **WHEN** a tenant A principal lists tenant-owned resources
- **THEN** the response contains no tenant B resources or aggregate counts

### Requirement: Migration integrity is verified on disposable PostgreSQL

The release process SHALL verify migration upgrade from an empty PostgreSQL
database, metadata synchronization, required extensions and indexes, and a
disposable downgrade without relying on SQLite.

#### Scenario: Empty database is upgraded

- **WHEN** the migration suite applies all revisions to an empty PostgreSQL
  database
- **THEN** the upgrade reaches head and required tables, constraints, the vector
  extension, HNSW, GIN, unique, and partial indexes are present

#### Scenario: Migration drift is introduced

- **WHEN** SQLAlchemy metadata differs from the migration state
- **THEN** `alembic check` fails and the release is not eligible

#### Scenario: Disposable downgrade is run

- **WHEN** the migration suite downgrades the disposable database to base
- **THEN** the downgrade completes without affecting any non-disposable database

### Requirement: Failure behavior is explicitly exercised

The release process SHALL inject failures at database, model, storage, parser,
worker, API-key revocation, and audit boundaries and SHALL verify safe outcomes.

#### Scenario: A dependency fails during a protected operation

- **WHEN** an injected dependency failure occurs during a request or worker
  operation
- **THEN** the system returns the documented stable error, preserves tenant and
  authorization boundaries, and does not expose internal details

#### Scenario: A worker fails mid-job

- **WHEN** a worker exits after claiming but before completing a job
- **THEN** the lease or fencing behavior permits safe recovery without partial
  ready content or duplicate authoritative completion

#### Scenario: Audit persistence fails

- **WHEN** an audited mutation cannot persist its required audit event
- **THEN** the operation follows the documented transaction policy and the test
  records whether the protected mutation committed or rolled back

### Requirement: Performance targets and query plans are evidenced

The release process SHALL exercise five tenants with 1,000 documents and 10,000
chunks and SHALL report p95 latency and query-plan evidence for bounded search.

#### Scenario: Search meets the no-rerank target

- **WHEN** top-20 search runs against the release-sized dataset without rerank
- **THEN** measured p95 is at most 800 milliseconds or the release is blocked

#### Scenario: Search meets the rerank target

- **WHEN** top-20 search runs against the release-sized dataset with rerank
- **THEN** measured p95 is at most 1.5 seconds or the release is blocked

#### Scenario: Selective ACL query plan is inspected

- **WHEN** vector, keyword, and selective ACL queries are analyzed
- **THEN** the evidence identifies tenant/ACL filtering and relevant index usage
  before ranking, or the release is blocked for investigation

### Requirement: Security and coverage gates preserve scan visibility

The release process SHALL run dependency, secret, container, and coverage scans
without suppressing findings, except for explicitly documented, time-bounded
exceptions.

#### Scenario: Approved Pillow exception is reported

- **WHEN** the dependency scan reports `Pillow 13.0.0` / `CVE-2026-137940`
  before 2027-03-29
- **THEN** the result remains visible and is classified as an exception owned by
  the Engineering Lead, with the review date and approval recorded

#### Scenario: Exception expires or a fix becomes available

- **WHEN** the exception reaches its review date or a fixed dependency version
  becomes available
- **THEN** the release gate blocks until the dependency is upgraded or a new
  explicitly approved exception is recorded

#### Scenario: Coverage is below threshold

- **WHEN** backend, security-critical backend, or frontend coverage is below
  its configured threshold
- **THEN** the CI gate fails and identifies the affected threshold

### Requirement: CI separates pull-request and nightly evidence

CI SHALL enforce fast correctness and security gates on pull requests and SHALL
run slow E2E, model, performance, container, and full security checks on a
nightly or release workflow.

#### Scenario: Pull request gate fails

- **WHEN** contract generation, lint, tests, build, migration, dependency,
  secret, or coverage verification fails
- **THEN** the pull request gate fails with the failing command and does not
  report the release as ready

#### Scenario: Nightly gate fails

- **WHEN** E2E, model smoke, performance, container, or full security checks
  fail
- **THEN** the nightly or release result is marked failed with retained evidence
  and no protected data in logs

#### Scenario: Generated artifacts drift

- **WHEN** contract generation changes a committed generated client or model
- **THEN** CI fails with the generated diff rather than accepting hand-edited
  generated output
