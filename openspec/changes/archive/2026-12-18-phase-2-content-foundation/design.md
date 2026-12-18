# Design

## Context

See `proposal.md` for motivation and scope. Phase 1 already provides synchronous
SQLAlchemy sessions, tenant-derived session principals, ACL label records, append-only
auditing, generated OpenAPI clients, and the timestamped Alembic baseline. It has no
content models, storage port, upload routes, or worker behavior.

The implementation must preserve the existing contract-first workflow, keep services
free of FastAPI types, and keep tenant and ACL predicates at the database query
boundary. Phase 2 prepares queued jobs for Phase 3 but must not claim or process them.

## Goals / Non-Goals

**Goals:**

- Provide a complete, session-authenticated collection and document foundation.
- Make upload, deduplication, idempotency, storage, audit, and rollback behavior
  explicit and testable.
- Keep the Phase 3 worker boundary stable without adding parser or model runtime work.
- Give the admin console useful collection and queued-document management surfaces.

**Non-Goals:**

- Processing queued jobs, parsing files, chunking, embeddings, retrieval, or vectors.
- Cloud storage implementation, public downloads, document deletion, metadata patching,
  or post-upload ACL mutation.
- API-key authentication, MCP, workspace switching, or a second ACL registry.

## Decisions

### 1. Contract-first HTTP surface

Add session-authenticated routes to `contracts/openapi.yaml`:

| Method | Path | Behavior |
|---|---|---|
| GET | `/v1/collections` | Tenant-scoped collection list |
| POST | `/v1/collections` | Create collection; supports idempotency |
| GET | `/v1/collections/{collection_id}` | Read collection metadata |
| PATCH | `/v1/collections/{collection_id}` | Update name/chunking configuration |
| DELETE | `/v1/collections/{collection_id}` | Delete only an empty collection |
| GET | `/v1/documents` | Tenant- and ACL-scoped metadata list |
| POST | `/v1/documents` | Multipart upload; returns `202` for a new document |
| GET | `/v1/documents/{document_id}` | Tenant- and ACL-scoped metadata detail |

Collection list/detail and document list/detail use the existing bounded cursor
envelope. Upload uses `multipart/form-data` with `file`, `collection_id`, optional
`title`, repeated `acl_roles`, and optional JSON `metadata`. The response contains
metadata and status, never raw file bytes or a public storage URL. A duplicate upload
uses `200` because no asynchronous work is created; a new upload uses `202` and a
`Location` header. All operations use the existing error envelope and request ID.

The API will not expose document patch, delete, ACL update, reindex, retry, chunk, or
raw-file routes in this change. These omissions make the Phase 2/3 boundary explicit.

### 2. SQLAlchemy models and migration

Add these tenant-owned tables using UUID primary keys, `timestamptz` timestamps, and
SQLAlchemy 2.0 `Mapped` declarations:

| Table | Columns and constraints |
|---|---|
| `collections` | `id`, `tenant_id`, `name`, `chunk_size`, `chunk_overlap`, `created_at`, `updated_at`; foreign key to `tenants` with cascade; unique normalized name per tenant; bounds checks for chunking |
| `documents` | `id`, `tenant_id`, `collection_id`, `title`, `original_filename`, `mime_type`, `size_bytes`, `content_hash`, `storage_key`, `status`, `allowed_roles`, `metadata`, `created_at`, `updated_at`; tenant/collection foreign keys; non-empty ACL check; status check; unique `(tenant_id, collection_id, content_hash)` |
| `ingestion_jobs` | `id`, `tenant_id`, `document_id`, `status`, `attempts`, `run_after`, `locked_at`, `last_error`, `created_at`, `updated_at`; tenant/document foreign keys; queued-state-compatible job uniqueness per document |
| `idempotency_keys` | `id`, `tenant_id`, `route`, `key`, `request_hash`, `response_status`, `response_body`, `expires_at`, `created_at`; unique `(tenant_id, route, key)` |

Collection deletion uses a restrictive document foreign key and service-level
preflight so a non-empty collection returns conflict without cascading. Document and
job records are tenant-scoped even though no document deletion route is exposed yet.
The document content hash is fixed-length lowercase hexadecimal SHA-256. `metadata`
is JSONB; its serialized 8 KiB limit is enforced before persistence.

Indexes lead with tenant scope: collection normalized name, document collection/hash,
document status/created time, document ACL overlap support, queued job scheduling, and
idempotency expiry. The migration must preserve the existing vector extension but adds
**no DB/pgvector impact**: no vector columns, HNSW indexes, vector operator classes,
or distance queries are introduced in Phase 2.

Verification: `test_schema.py` checks tables, constraints, foreign keys, indexes,
status/ACL checks, and absence of vector columns; the disposable database runs
`alembic upgrade head`, `alembic check`, `alembic downgrade base`, and `upgrade head`.

### 3. Storage and upload transaction

Define a framework-independent storage port with a local filesystem implementation.
The local root is configured by `STORAGE_PATH`; object keys are generated as
`<tenant_id>/<sha256>` with no user filename component. The adapter writes through a
temporary file and atomic rename, creates no public route, and returns whether an
object was newly created.

The upload service validates the request and ACL labels, streams bytes while enforcing
25 MiB, computes SHA-256, and performs content-hash lookup before creating a new
object. New objects are written before the database commit, then the document, queued
job, and required audit event are committed together. On rollback, a newly-created
unreferenced object is removed; cleanup rechecks committed references so a concurrent
successful deduplicated request cannot lose its object. A storage write failure or
database failure returns a generic error and leaves no authoritative document/job.

The storage port deliberately has no S3 dependency. A future S3-compatible adapter
can implement the same put, existence, and cleanup semantics without changing the
document service or HTTP contract.

Verification: unit tests exercise filename normalization, key generation, atomic
local writes, storage failure cleanup, and no public path. Integration tests cover
database rollback, duplicate races, and document/job atomicity.

### 4. Authorization, ACL, and audit

Use the existing session principal for tenant identity; ignore any client tenant
field. Collection reads are allowed to all workspace roles. Owners, admins, and
editors may create/update collections; only owners/admins may delete; viewers cannot
mutate. Document upload is allowed for owners/admins/editors, while viewers are
denied.

Every document list/detail query includes `documents.tenant_id = principal.tenant_id`.
For editors/viewers it also includes `documents.allowed_roles && principal.acl_roles`
in SQL. Owners/admins may see all metadata for administration, but this is metadata
only and is audited; it does not grant raw-file or future chunk access. Cross-tenant
and ACL-hidden document/collection identifiers return `404`, while role-denied
collection mutations return `403`.

Upload ACL labels default to `public`, must be non-empty and tenant-known, and must
be held by editors. Owners/admins may choose any existing label in the tenant. No
post-upload ACL mutation is exposed. Content mutations and authorization denials
write sanitized audit events in the same transaction where state changes; audit
metadata contains identifiers and outcomes, never bytes, document body, credentials,
or storage secrets.

Verification: parametrized role tests cover every collection/document action, two-
tenant tests cover lists and direct IDs, ACL tests cover owner/admin no-bypass for
content metadata policy, and audit tests assert event taxonomy and redaction.

### 5. Idempotency

Support the existing optional `Idempotency-Key` header on collection creation and
document upload. The service canonicalizes all semantically relevant fields; for
multipart upload this includes the collection ID, title, ACL labels, metadata, and
file bytes. It stores only the resulting request hash and replay response, never
the raw multipart body.

Reserve `(tenant_id, route, key)` in PostgreSQL with a unique constraint and a
transaction-safe conflict path. Same-hash requests replay the committed status and
body for 24 hours. Different hashes return `409`. A reservation rolls back with its
owning transaction, and expired records are eligible for replacement. The response
body is JSONB and must be bounded by the existing request/response limits.

Verification: unit tests cover canonical hashing and secret exclusion; PostgreSQL
integration tests cover replay, mismatch, expiry, rollback, and concurrent identical
requests for both supported routes.

### 6. Frontend surfaces

Add `src/features/collections/` and `src/features/documents/` pages under the existing
authenticated shell. All server data uses generated hooks and types from
`@/api/generated`; no manual transport or duplicate interfaces are allowed.

Collections use existing `Card`, `Table`, `Dialog`, `Field`, `Input`, `Label`,
`Button`, `Badge`, `Alert`, and `Skeleton` primitives. Documents use those primitives
plus `Sheet` for metadata detail and a file input/upload dialog. Add `src/components/rag/`
status presentation with icon-and-text badges: queued uses a neutral clock,
processing uses a spinner, ready uses a check, and failed uses an alert. Phase 2 will
normally show queued documents, but the full persisted status vocabulary remains
renderable for forward compatibility.

Each page implements initial loading, refreshing, empty, filtered-empty where filters
exist, error/retry, forbidden, not-found, and mutation-pending states. Upload progress
is client-side progress only; the UI never claims completion until the server confirms
the response. Duplicate responses show the existing document and explain that no new
job was created. Technical IDs, hashes, sizes, and statuses use the established
monospace treatment. Document and metadata values render as text, never HTML.

Verification: co-located Vitest/Testing Library tests mock generated hooks and cover
loading, empty, error, forbidden, duplicate, progress, and successful refresh states;
the frontend lint, typecheck, test, and build commands verify contract parity.

### 7. Compatibility and observability

The OpenAPI additions are additive to `/v1`; existing auth and workspace paths remain
unchanged. Generated Python and TypeScript clients are regenerated only through
`make generate`. Pagination uses the existing opaque cursor contract and bounded
limits. Error mapping uses `not_found`, `forbidden`, `conflict`, `payload_too_large`,
`unsupported_media_type`, and `validation_error` without SQL, filesystem paths, or
stack traces.

Structured request logs include request ID, tenant, actor, route, status, latency, and
error code. They exclude cookies, authorization headers, filenames when sensitive,
raw content, and storage keys. Audit failures fail closed for state-changing content
mutations, following the existing audit policy.

Verification: contract tests assert operation IDs, security schemes, examples,
standard errors, multipart limits, and generated client compilation; logging tests
assert redaction and audit tests assert failure behavior.

## Risks / Trade-offs

- **Filesystem/database atomicity is cross-system** -> Use temporary atomic writes,
  commit-aware cleanup, reference rechecks, and orphan cleanup tests; keep the storage
  port replaceable for the production adapter.
- **Large multipart hashing consumes request time and disk** -> Enforce the 25 MiB
  limit while streaming, bound metadata, and rate-limit the authenticated upload path.
- **Phase 2 persists jobs without a worker** -> Keep job state queued only, do not expose
  false readiness, and make the Phase 3 claim contract explicit in the schema.
- **ACL metadata filtering can diverge from future chunk filtering** -> Use the same
  tenant and overlap policy helper/query shape and add two-tenant plus ACL regression
  tests before retrieval is implemented.
- **Optional idempotency leaves clients able to submit non-keyed retries** -> Preserve
  content-hash deduplication as an independent safety net and document the header on
  create/upload operations.
- **Collection deletion is blocked by retained documents** -> Return a stable conflict
  and defer destructive document lifecycle behavior to a later phase.

## Migration Plan

1. Extend the OpenAPI contract, lint it, and run `make generate`; verify generated
   clients import and typecheck.
2. Add settings, models, exports, and the timestamped Phase 2 migration. Review foreign
   keys, checks, tenant-leading indexes, idempotency uniqueness, and absence of vector
   columns before applying it.
3. Run the migration from an empty disposable database, run `alembic check`, then
   perform a disposable downgrade/upgrade round-trip.
4. Implement storage, idempotency, collection, and document services with unit and
   integration/security tests before exposing routes.
5. Add the generated-hook frontend pages and state tests, then run the complete lint,
   test, and build gates.
6. Deploy the migration before web traffic. Phase 2 can be rolled back only in a
   disposable environment because downgrade removes tenant content-foundation tables;
   production rollback uses a forward-compatible application rollback or fix.

## Open Questions

None. S3 implementation, worker processing, document deletion, and post-upload ACL
mutation are explicitly deferred and do not block this design.
