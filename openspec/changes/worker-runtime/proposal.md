# Proposal

## Why

Talipot currently runs an ingestion-oriented worker with a single process model,
while document deletion now needs durable asynchronous raw-object cleanup. Future
background capabilities should be independently scalable and observable without
turning each new capability into a separate deployment.

## What Changes

- Add a worker-runtime capability with one deployable worker service managed by an
  internal supervisor.
- Run ingestion and deletion-reconciler roles as separate child processes with
  independent capacity, leases, heartbeats, and failure handling.
- Add a durable cleanup outbox for document raw-object deletion with retry,
  backoff, idempotent completion, and stale-lease recovery.
- Extend worker observability to identify process roles, lifecycle state, capacity,
  heartbeat freshness, and bounded cleanup queue health.
- Define a queue-source boundary so the current database-backed implementation can
  later adopt Redis without changing worker role contracts.
- Preserve the existing ingestion worker behavior and keep Redis integration out
  of this change.

## Capabilities

### New Capabilities

- `operations/worker-runtime`: supervised multi-role worker processes and durable
  asynchronous cleanup processing.

### Modified Capabilities

- `operations/observability`: extend safe worker health reporting from ingestion
  workers to all supervised worker roles and expose bounded cleanup health.

## Impact

### Contract

- Update `contracts/openapi.yaml` operational schemas to include worker role and
  bounded cleanup queue health.
- Regenerate backend and frontend API artifacts with `make generate`.
- No public mutation endpoint is added.

### Database/migration

- Add a timestamped Alembic migration for a tenant-scoped cleanup outbox with
  durable status, retry, and lease fields.
- Verify foreign keys, indexes, bounded status values, and upgrade/downgrade
  behavior.

### Backend

- Add supervisor and child-process lifecycle code under `backend/talipot/workers/`.
- Add cleanup-intent model/service, queue-source abstraction, reconciler, retry
  policy, worker registration, and process-level observability.
- Keep ingestion and deletion process resources isolated.

### Frontend

- Consume generated operational types.
- Display worker roles and cleanup queue health in the existing operational
  dashboard without exposing storage keys or document content.

### Tests

- Add migration, outbox, lease/retry, supervisor lifecycle, process isolation,
  tenant-safety, observability, and frontend operational-state tests.

## In Scope

- One deployable worker service with an internal supervisor.
- Separate ingestion and deletion-reconciler child processes.
- Durable document raw-object cleanup outbox.
- Retry, backoff, leasing, idempotency, graceful shutdown, and stale-worker
  recovery.
- Safe owner/admin operational visibility for worker roles and cleanup health.
- Database-backed queue source with a replaceable queue interface.

## Out of Scope

- Redis deployment or Redis-specific implementation.
- New public REST mutation endpoints.
- Changes to document deletion authorization or UI confirmation.
- Search, embedding, parsing, or retrieval behavior changes.
- Arbitrary plugin loading or user-defined worker code.
- Cross-tenant queue access or storage-key exposure.

## Change Types

- Added
- Modified

## Decisions Requiring User Approval

None. The approved architecture is one deployable worker service with supervised
separate child processes, a durable database outbox, and future queue extensibility
without adding Redis in this change.
