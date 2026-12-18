# Proposal

## Why

The Phase 1 foundation can authenticate users and enforce workspace access, but it
cannot persist knowledge sources. Phase 2 adds the tenant-scoped collection and
document foundation required for safe ingestion without prematurely coupling the
admin console to workers, parsers, embeddings, or retrieval.

## What Changes

Change types: **Added** (collections, document upload and metadata, storage
abstraction, idempotency, contract, schema, UI, and tests). **Modified** (audit
event requirements and existing API/client routing). **Removed**: none.

- Add tenant-scoped collection CRUD with validated chunking configuration:
  `chunk_size` defaults to `512` tokens and `chunk_overlap` defaults to `64` tokens.
- Add multipart document upload, document listing, and document metadata detail.
  New documents are returned with `202 Accepted` and status `queued`.
- Add upload safety controls: 25 MiB limit, extension allowlist, MIME sniffing,
  filename sanitization, metadata bounds, server-side SHA-256, and no URL ingestion.
- Add tenant and collection scoped content-hash deduplication. A duplicate upload
  returns the existing document with `deduplicated: true` and does not create a job.
- Add PostgreSQL models and migration support for `collections`, `documents`,
  `ingestion_jobs`, and `idempotency_keys`. Jobs are persisted for Phase 3 workers;
  this change only creates them in `queued` state.
- Add a storage port and local filesystem adapter. Storage keys are server-generated,
  content-addressed, tenant-prefixed, and never publicly served. The port remains the
  boundary for a future S3-compatible adapter; no cloud adapter is implemented now.
- Add 24-hour idempotency for collection creation and document upload using the
  tenant/route/key scope, exact replay for the same request hash, and `409 conflict`
  for payload mismatches.
- Enforce collection, tenant, role, ACL-label, and resource limits before mutation;
  cross-tenant resources remain indistinguishable from missing resources.
- Add audit events for collection creation/update/deletion, accepted uploads,
  duplicate uploads, and denied content mutations without storing document content
  or upload secrets.
- Add Collections and Documents frontend surfaces with generated hooks, upload
  progress, status badges, metadata detail, and explicit loading, empty, error,
  forbidden, duplicate, and mutation states.
- Update the OpenAPI contract and regenerate backend/frontend clients. Generated
  files remain derived artifacts and are not hand-edited.

## In Scope

- Collection list, create, detail, update, and delete. Deleting a non-empty collection
  is rejected with a conflict; no document cascade is performed.
- Document multipart upload, list, and detail metadata endpoints.
- Document statuses `queued`, `processing`, `ready`, and `failed` as persisted values;
  Phase 2 creates `queued` jobs but does not process them.
- Supported upload formats: PDF, DOCX, Markdown, HTML, and plain text.
- ACL assignment at upload using tenant labels. The default is `['public']`; labels
  must exist and be held by the principal unless the principal is an owner/admin.
- Local private storage, content-hash deduplication, idempotency, audit events, and
  two-tenant/security test coverage.
- Collections and Documents admin-console pages and their non-happy-path states.

## Out of Scope

- Worker claiming, parsing, normalization, chunking, embedding, vector columns,
  keyword indexes, or `ready` transition processing.
- Retry, reindex, cancellation, stale-job reclaim, chunk inspection, and failure
  detail mutation endpoints.
- Document metadata patching, document deletion, and post-upload ACL mutation.
- S3-compatible storage implementation, malware scanning, URL ingestion, archive
  expansion, and production object-store deployment configuration.
- Retrieval/search, API keys, MCP, workspace switching, and collection-scoped ACL
  registries.

## Capabilities

### New Capabilities

- `knowledge/collections`: Tenant-scoped collection lifecycle and chunking configuration.
- `knowledge/documents`: Secure document upload, metadata visibility, ACL assignment,
  content-hash deduplication, and private raw-file storage.
- `operations/idempotency`: Tenant/route/key request reservation, replay, mismatch,
  expiry, and transaction behavior for supported mutations.

### Modified Capabilities

- `audit/event-log`: Extend the required audit taxonomy to cover collection and
  document content-foundation mutations and denied content operations.

## Impact

### Contract

- `contracts/openapi.yaml` — add collection and document paths, multipart upload
  schemas, status enums, idempotency headers, upload errors, pagination, and examples.
- `backend/app/schemas/generated/models.py` — regenerated from the contract only.
- `frontend/src/api/generated/index.ts` — regenerated from the contract only.

### Database / Migration

- `backend/app/models/collection.py`, `document.py`, `ingestion_job.py`,
  `idempotency_key.py` — SQLAlchemy models and constraints.
- `backend/app/models/tenant.py`, `backend/app/models/__init__.py` — relationships
  and exports for the new tenant-owned tables.
- `backend/alembic/versions/YYYYMMDD_HHMM_<revision>_phase2_content_foundation.py` —
  timestamped tables, constraints, indexes, and idempotency expiry support.
- `.env.example`, `backend/app/core/config.py` — storage path, upload, metadata,
  idempotency, and collection configuration settings.

### Backend

- `backend/app/api/v1/router.py`, `collections.py`, `documents.py` — HTTP routes,
  request parsing, response mapping, and standard errors.
- `backend/app/services/collections.py`, `documents.py`, `idempotency.py`,
  `storage.py` — domain services, transaction boundaries, and storage port/adapter.
- `backend/app/core/errors.py`, `backend/app/core/logging.py` — content-specific
  errors and upload/secret redaction where required.

### Frontend

- `frontend/src/app/router.tsx`, `frontend/src/components/layout/sidebar.tsx` —
  authenticated routes and navigation entries.
- `frontend/src/features/collections/` — collection page, form, and tests.
- `frontend/src/features/documents/` — document table, upload dialog, metadata detail,
  status presentation, and tests.
- `frontend/src/components/rag/` — reusable ingestion status and metadata primitives.
- `frontend/src/components/ui/` — any missing shadcn/base-nova primitives installed
  through the project CLI.

### Tests

- `backend/tests/test_collections.py`, `test_documents.py`, `test_upload_security.py`,
  `test_idempotency.py`, `test_storage.py`, and `test_content_tenant_isolation.py` —
  behavior, security, storage, and transaction coverage.
- `backend/tests/test_audit.py`, `test_schema.py`, and `test_contract.py` — extend
  audit, migration/schema, and contract assertions.
- `frontend/src/features/collections/collections-page.test.tsx` and
  `frontend/src/features/documents/documents-page.test.tsx` — loading, empty, error,
  forbidden, duplicate, upload-progress, and mutation state coverage.
