# Design

## Context

See `proposal.md` for the motivation and scope. The current console already has
generated hooks for the tenant-scoped audit list, while the backend has
tenant-leading tables for documents, collections, ingestion jobs, API keys, and
audit events. The dashboard is static, workspace settings are read-only, and the
worker has no persisted process heartbeat.

The implementation remains contract-first and uses the existing session/RBAC
dependencies, database-backed services, PostgreSQL queue, and generated frontend
hooks. Prometheus and external telemetry are intentionally not introduced in this
phase.

## Goals / Non-Goals

**Goals:**

- Add a single tenant-scoped summary contract for dashboard snapshot and activity
  data.
- Make ingestion backlog and worker availability diagnosable without exposing
  document content or search queries.
- Add safe workspace metadata settings with the existing CSRF and audit policy.
- Provide a complete Audit page using the existing cursor API.
- Keep all authorization, tenant predicates, bounds, redaction, and failure
  behavior testable at the backend boundary.

**Non-Goals:**

- Replace request logs with a metrics platform or add distributed tracing.
- Persist historical rollups or introduce a scheduled aggregation process.
- Allow the console to mutate environment-controlled deployment configuration.
- Add document cancellation, progress percentages, or tenant switching.

## Decisions

### Contract surfaces

Add these session-authenticated REST surfaces:

- `GET /v1/observability/summary?window=24h`: session-authenticated,
  role-scoped operational summary. Owners/admins receive the full summary;
  editors/viewers receive only ACL-visible collection/document counts and
  ingestion statuses. The `window` enum is `1h`, `24h`, `7d`, or `30d`; omitted
  means `24h`.
- `GET /v1/workspace/settings`: authenticated-member read of safe workspace and
  deployment settings.
- `PATCH /v1/workspace/settings`: CSRF-protected owner/admin mutation of editable
  workspace metadata.

The settings response exposes the workspace name as editable and the workspace
slug plus an explicit allowlist of bounded, non-secret deployment values as
read-only: model identifiers and revisions, embedding dimension, worker
concurrency, upload/parser limits, ingestion retry limits, and retrieval
rate-limit values. It omits database URLs, storage paths, model paths,
credentials, authorization values, and all other fields. The mutation schema
rejects deployment fields and unknown fields. All three surfaces use no-store
responses and the standard error envelope.

**Alternative considered:** Add independent metrics endpoints for each page.
Rejected because it would duplicate authorization and produce inconsistent
timestamps or counts across the dashboard.

### Tenant and role enforcement

The observability service receives the resolved session principal and applies the
principal tenant to every tenant-owned query. No request field can select a
tenant. Owners/admins receive the full operational summary, matching the RBAC
matrix's usage-metrics rule. Editors/viewers receive a read-only subset derived
from ACL-visible collections and documents only; activity, worker, member,
API-key, queue-age, retry, and tenant-wide counts are omitted. Settings reads use
the current session tenant; settings writes require `owner` or `admin` plus the
existing CSRF validation.

Verification uses owner/admin full-summary tests, editor/viewer limited-summary
tests, API-key denials, ACL-visible content tests, and two-tenant list/count
isolation tests.

### Metrics source and aggregation

Snapshot metrics are derived from current PostgreSQL state using tenant-scoped
aggregate queries over memberships, collections, documents, chunks, ingestion
jobs, and API keys. Activity metrics are derived from bounded audit events over
the selected UTC window. The service returns safe counts and latency aggregates,
not event metadata wholesale. Editor/viewer content metrics use tenant and ACL
predicates at the query boundary and exclude all activity and deployment-level
operational aggregates.

REST search records `search.completed` or `search.failed` for every authenticated
request outcome, including validation, authorization, not-found, rate-limit, and
dependency failures. Metadata contains only result count when available, latency
milliseconds, rerank-applied flag when available, HTTP outcome, and stable error
code. MCP search activity remains available through its existing sanitized
`mcp.*` audit events. Query text, chunk text, vectors, authorization headers,
storage keys, and API-key secrets are never passed to the audit writer.

Read-only search telemetry is best-effort: an audit write failure emits the
existing sanitized operational log signal and does not turn the read request
into a failure. The handler records the final outcome in a `finally`-equivalent
path after authentication, including early validation, authorization, not-found,
rate-limit, and dependency failures. Settings mutations retain required audit
atomicity and roll back when their audit event cannot be persisted.

Pre-handler request validation uses the search-specific validation/error path. It
records an event only after a valid session or bearer principal has been resolved;
anonymous validation failures remain unscoped and are not attributed to a tenant.
The same path records API-key scope denials before the session-only/role denial is
returned.

**Alternative considered:** Count searches from request logs. Rejected because
logs are not a tenant-scoped product contract and may not be retained or
structured consistently.

### Worker heartbeat and liveness

Add a deployment-owned `worker_heartbeats` table. It is not tenant-owned because
the deployment has one workspace and workers process jobs for all tenants. Each
worker process creates a unique row on startup and updates it at a bounded
interval. The row stores:

- `id` UUID primary key and unique `worker_id`.
- `started_at`, `last_heartbeat_at`, and nullable `stopped_at` timestamps.
- bounded `capacity` and a status limited to `starting`, `ready`, `stopping`, or
  `stopped`.

The worker marks the row `ready` after model startup, refreshes the heartbeat
while running, and marks it `stopped` during graceful shutdown. If the process
cannot update the row, it logs only the request-free worker error and continues
its existing failure behavior. The summary derives `stale` when a non-stopped
worker's last heartbeat is older than the configured liveness timeout.

The worker ID is a process-generated UUID, so each process restart creates a new
heartbeat row. Startup cleanup removes stopped or stale rows older than seven
days; the summary includes current and recently stale rows only. The default
heartbeat interval is 15 seconds and the default liveness timeout is 60 seconds.
Both are bounded environment settings and are not editable in the console. A
tenant-leading index is not applicable; the table receives indexes on `status`
and `last_heartbeat_at` for deployment-level status queries.

**Alternative considered:** Infer liveness from active ingestion leases.
Rejected because an idle but healthy worker has no lease, while a dead worker can
leave a lease that is later reclaimed.

### Database and migration impact

Add `worker_heartbeats` with the columns and constraints above, including a
unique `worker_id`, bounded status check, positive capacity check, and timestamp
indexes. No tenant columns are added to this deployment-owned table. No existing
tenant table requires new settings columns because editable workspace metadata
uses the existing `tenants.name`; `tenants.slug` remains read-only.

There is **No DB/pgvector impact** beyond the new non-vector heartbeat table and
operational indexes. No vector column, HNSW index, GIN vector/tsvector index, or
distance operator changes are needed.

Verification consists of model constraint tests, a timestamped Alembic migration,
empty-database upgrade, `alembic check`, disposable downgrade, and heartbeat
concurrency/update tests.

### Audit filters and pagination

The existing audit endpoint remains the source for the Audit page. Add contract
bounds for filter lengths and date-range validation without changing its opaque
cursor format or tenant predicate. The frontend uses `useListAuditEvents` from
`@/api/generated`, preserves filters while fetching the next cursor, and never
polls in the background.

Session-only settings denials resolve the generic authentication context before
rejecting the route. API-key principals, editors, and viewers are audited as
denied before the generic `403` response is returned; no protected settings data
is read. Audit metadata is rendered as bounded key/value text with no HTML interpretation.
Secret-like keys remain redacted by the backend; the frontend does not attempt to
reconstruct or display them.

### Frontend integration

Add `src/features/audit/` and `src/features/settings/` and register both routes in
the router and sidebar. Dashboard data uses generated observability hooks and
renders the full or visible-content-only response according to the current role,
while settings uses generated workspace-settings hooks. No manual fetch calls or
duplicated TypeScript interfaces are permitted.

Use existing shadcn/ui `Card`, `Table`, `Badge`, `Alert`, `Button`, `Input`,
`Select`, `Skeleton`, and `Sheet` primitives. Dashboard and Audit implement
loading, refreshing, empty, filtered-empty, partial, error, forbidden, stale,
and retry states. Settings implements loading, read-only fields, validation,
mutation pending, success refresh, forbidden, expired-session, and server-error
states. Technical IDs, timestamps, latency, counts, and status values use the
established monospace treatment where appropriate.

Existing Documents, Collections, Playground, API Keys, and MCP pages receive
small status/last-updated or partial-unavailable surfaces rather than separate
data-fetching architectures.

### Security, limits, and failure behavior

The protected assets are workspace metadata, operational counts, audit events,
worker state, and search usage metadata. Trust boundaries remain browser-to-REST
and worker-to-PostgreSQL. The backend enforces full metric access for owner/admin,
ACL-visible content-only metrics for editor/viewer, owner/admin writes for
settings, current-tenant predicates for all tenant data, CSRF for cookie
mutations, and generic errors for dependency failures.

The contract bounds activity windows, audit filters, pagination, metric result
sets, worker identifiers, and settings fields before expensive work. Responses
are `no-store`. No new secret is introduced, and search telemetry is redacted
before persistence. Failed summary sections are represented as unavailable only
when safe partial data remains; database failures return `503` with a request ID.

### Compatibility and transaction behavior

Existing audit, workspace summary, search, and resource endpoints retain their
current response behavior. New audit events extend the action taxonomy without
changing existing event fields. Workspace name updates and their audit event are
committed in one transaction. Worker heartbeat updates are independent short
transactions and do not participate in document ingestion transactions. Generated
clients are regenerated after the OpenAPI contract changes.

## Risks / Trade-offs

- [Audit-derived activity can be incomplete when telemetry writes fail] -> Keep
  search reads available, emit sanitized failure evidence, and display metric
  freshness/partial state in the dashboard.
- [Heartbeat rows can become stale during a database outage] -> Treat stale as
  an availability signal rather than proof of process death and show the last
  heartbeat timestamp.
- [Aggregate queries can become expensive for large tenants] -> Bound windows,
  use tenant-leading/status/date indexes, inspect representative `EXPLAIN`
  plans, and keep the summary payload small.
- [Operational settings may expose deployment topology] -> Allowlist only safe
  values, omit credentials and paths, and keep all deployment mutations outside
  the console.
- [Generated contract drift can break both clients] -> Run Redocly, `make
  generate`, backend contract tests, frontend typecheck, and a clean generated
  diff check.

## Migration Plan

1. Add the OpenAPI schemas, route contracts, bounds, security declarations, and
   no-store headers.
2. Run `make generate` and verify generated backend and frontend clients.
3. Add and verify the timestamped `worker_heartbeats` migration from an empty
   database, with `alembic check` and disposable downgrade coverage.
4. Deploy backend observability, settings, search telemetry, and worker heartbeat
   behavior before enabling the new console routes.
5. Deploy Dashboard, Audit, Settings, and cross-page operational state updates.
6. Verify owner/admin full summary, editor/viewer visible-content summary,
   API-key, two-tenant, stale-worker, audit redaction, and failure-path behavior
   before integration.

Rollback disables the new console routes and summary/settings calls while leaving
existing resource and audit routes available. Do not downgrade the heartbeat
migration while workers are running; stop workers first, then remove heartbeat
rows or roll back the migration on a disposable deployment.

## Open Questions

None. Remaining implementation choices are bounded by the approved scope and do
not change the observable requirements.

## Decisions Requiring User Approval

None. The design follows the approved 24-hour default window, read-only
deployment configuration, owner/admin workspace metadata updates, persisted
worker liveness, and redacted REST search telemetry.
