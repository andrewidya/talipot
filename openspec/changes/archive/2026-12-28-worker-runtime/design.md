# Design

## Context

The current `IngestionWorker` loads the embedding runtime, registers one worker
heartbeat, and starts ingestion polling threads. It has no durable work source for
post-transaction cleanup and no process-role distinction. The operational contract
currently reports ingestion worker health without identifying a worker role.

See `proposal.md` and the delta specs for the behavior being added. This design
creates the runtime boundary consumed by `delete-document`; it does not change
document authorization or the public delete API.

## Goals / Non-Goals

**Goals:**

- Keep one deployable worker service while isolating ingestion and cleanup into
  separate child processes.
- Persist cleanup intent durably with the document deletion transaction.
- Provide leased, retryable, idempotent raw-object cleanup.
- Expose safe worker-role and cleanup health to owner/admin operations views.
- Keep queue-source replacement possible without changing role behavior.

**Non-Goals:**

- No Redis dependency or Redis deployment in this change.
- No new public worker-control endpoint.
- No arbitrary plugin execution, cross-tenant queue access, or document-content
  processing in the cleanup role.

## Decisions

### One deployable service with a supervisor

The worker entrypoint becomes a supervisor process. It starts configured child
processes for the `ingestion` and `document_cleanup` roles, monitors their exit
status, and restarts a failed child with bounded backoff. Each child has its own
database sessions, role-specific resource limits, and heartbeat identity.

The supervisor itself does not claim jobs. This keeps role ownership explicit and
prevents a cleanup failure from consuming ingestion capacity. The existing
ingestion worker can retain its internal bounded concurrency within its child
process; cleanup gets a separate process and bounded cleanup concurrency.

Alternative considered: one process with a shared sequential loop. Rejected because
long parsing/embedding work could starve cleanup and role health would be
ambiguous.

### Worker heartbeat role identity

Add a bounded `role` value to `worker_heartbeats`, defaulting existing rows to
`ingestion` during migration. Values are controlled by the application, beginning
with `ingestion` and `document_cleanup`. The operational `WorkerStatus` contract
returns this role with worker ID, lifecycle status, timestamps, capacity, stale
state, restart count, last failure code, and last failure timestamp.

Add bounded `restart_count`, `last_failure_code`, and `last_failure_at` fields.
The supervisor increments the restart count and records a stable failure code when
it restarts a child. Existing rows default to zero/null values.

The child, not only the supervisor, publishes heartbeats. A dead child therefore
becomes stale even while the supervisor remains alive. Supervisor restart
backoff and child failures are logged with stable role and failure codes, never
storage keys or document content.

### Durable cleanup outbox

Add a tenant-scoped `document_cleanup_outbox` table with:

- UUID primary key.
- `tenant_id` for isolation and tenant lifecycle cleanup.
- `document_id` as an immutable correlation identifier without a foreign key,
  because the document is deleted before cleanup runs.
- Server-generated `storage_key`.
- `status` constrained to `pending`, `processing`, or `completed`.
- `attempts`, `run_after`, `lease_token`, `lease_expires_at`.
- Bounded `failure_code`, `failure_message`, `created_at`, `updated_at`, and
  `completed_at` fields.

Create one outbox row in the same transaction that deletes the document and
records `document.deleted`. A uniqueness constraint on `(tenant_id, document_id)`
prevents duplicate intents from retries. Index pending work by `(status,
run_after)` and leased work by `(status, lease_expires_at)`.

No storage path or document content is returned through the API or audit log.
The storage key is internal worker data and is never logged.

### Cleanup claiming and reconciliation

The cleanup process claims eligible rows with a tenant-scoped
`FOR UPDATE SKIP LOCKED` query. It sets a lease token and expiry before touching
storage. It then verifies that no remaining document in the same tenant references
the storage key. If no reference exists, it calls the idempotent storage delete;
an already-missing object is success. If another document references the key, the
intent is completed without deleting the shared object.

Success marks the outbox row `completed`. Storage failures store a stable bounded
failure code, return the row to `pending`, clear or expire the lease, and set
`run_after` using bounded exponential backoff. A later claim retries the same row.
Cleanup failure metrics count pending rows with a non-null latest failure code.
Completion updates are fenced by the lease token, so an old process cannot
overwrite a newer claim.

### Queue-source boundary

Define a framework-independent queue-source interface for claim, heartbeat,
completion, and retry operations. The initial implementation is PostgreSQL-backed
and uses the outbox table. Redis is intentionally not added now; a later
`RedisQueueSource` can implement the same lease and retry semantics without
changing ingestion, cleanup, or supervisor contracts.

Alternative considered: use Redis as the source of truth immediately. Rejected
because document deletion and outbox creation must share the database transaction
and the project does not yet operate Redis.

### Operational summary

Extend the OpenAPI operational schemas and backend summary service:

- `WorkerStatus` includes `role`.
- `WorkerStatus` includes bounded `restart_count`, `last_failure_code`, and
  `last_failure_at` fields.
- ingestion health includes bounded `cleanup_pending_count`,
  `cleanup_failed_count` (pending intents with a latest failure), and
  `oldest_cleanup_at` for owner/admin responses.
- editor/viewer responses continue to exclude tenant-wide queue and worker data.
- cleanup failures expose stable codes and counts only, never storage keys,
  exception text, document content, or raw authorization data.

The frontend consumes generated types and renders these fields in the existing
operational dashboard. Loading, unavailable, and empty queue states remain
explicit.

### Security and trust boundaries

- Only worker child processes launched by the supervisor can claim outbox work.
- Outbox queries always include `tenant_id`; storage keys come from trusted
  server-persisted rows and are validated by the storage abstraction.
- Cleanup workers never accept tenant IDs, storage keys, or document content from
  external requests.
- Worker management is process-local; no public endpoint can start, stop, or
  reassign a worker.
- Operational reads remain owner/admin-only for worker and cleanup details.

Verification uses tenant-scoped outbox tests, stale-lease tests, storage traversal
tests, audit-redaction tests, and operational response tests.

### SQL/schema and migration impact

This change adds the `document_cleanup_outbox` table and `role`,
`restart_count`, `last_failure_code`, and `last_failure_at` columns to
`worker_heartbeats`. It adds only B-tree indexes for status/run scheduling and
lease expiry. There is no pgvector or retrieval query change.

Because Alembic metadata is currently unwired in the repository, migration work
must first wire the existing metadata/DB URL prerequisites, then create a
timestamped migration and verify upgrade/downgrade on a disposable PostgreSQL
database.

## Risks / Trade-offs

- **[Risk]** The supervisor becomes a single failure boundary for all child roles.
  **Mitigation:** keep child work durable and leased; let the deployment
  orchestrator restart the service; test supervisor restart and stale recovery.
- **[Risk]** Separate ingestion processes can duplicate embedding model memory.
  **Mitigation:** configure bounded ingestion process count and capacity; keep
  cleanup processes model-free.
- **[Risk]** A cleanup worker can fail repeatedly and leave raw objects pending.
  **Mitigation:** bounded backoff, visible pending/failed counts, stable failure
  codes, and lease recovery.
- **[Risk]** A stale process may finish after another process claims the item.
  **Mitigation:** fence completion with lease tokens and test stale completion.
- **[Risk]** Future Redis semantics may diverge from PostgreSQL semantics.
  **Mitigation:** require every queue source to preserve claim leases, retry
  scheduling, idempotency, tenant scope, and stale-owner fencing.
- **[Risk]** Storage keys are sensitive internal metadata.
  **Mitigation:** keep them out of API responses, audit metadata, logs, and
  operational summaries.

## Migration Plan

1. Wire the existing Alembic metadata and database URL prerequisites.
2. Add the outbox table, indexes, constraints, and heartbeat role column with
   existing heartbeat rows defaulted to `ingestion`.
3. Deploy code that understands both existing and role-aware heartbeat rows.
4. Start the single worker service with ingestion and cleanup roles; verify
   heartbeats, queue depth, and retry behavior.
5. Enable the `delete-document` change only after the outbox table and reconciler
   are healthy.
6. Roll back by stopping new cleanup claims, draining or preserving pending
   intents, reverting worker code, and downgrading only after no pending intents
   depend on the removed schema.

## Open Questions

None.

## Decisions Requiring User Approval

None. The one-service supervisor, separate child processes, PostgreSQL outbox,
future queue-source boundary, and no immediate Redis dependency are approved.
