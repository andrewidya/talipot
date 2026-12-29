# Proposal

## Why

The console can upload, inspect, retry, and reindex documents, but it cannot remove
documents that are no longer needed. This leaves stale source material, ingestion
jobs, chunks, and private raw files in the tenant and prevents administrators from
maintaining the knowledge base.

## What Changes

- Add a CSRF-protected hard-delete operation for documents with a `204 No Content`
  response after database deletion and durable cleanup-intent persistence.
- Allow owners and admins to delete any document in their tenant.
- Allow editors to delete only documents whose complete ACL label set is contained
  within the editor's ACL labels.
- Allow deletion for documents in every persisted ingestion state, including
  `queued` and `processing`.
- Remove the document's metadata, ingestion job, and chunks transactionally, then
  let a durable cleanup intent remove the private raw object asynchronously.
- Return not found when a REST upload or MCP `ingest_text` retry matches an
  unexpired idempotency record for a deleted document.
- Add a `document.deleted` audit event without document content, storage paths, or
  secrets.
- Add a delete action and confirmation flow to the documents console.
- Add contract, backend, frontend, authorization, tenant-isolation, cleanup-intent,
  and audit tests.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `knowledge/documents`: add hard-delete lifecycle behavior and editor ACL-subset
  authorization.
- `audit/event-log`: require successful document deletion to be audited.
- `operations/idempotency`: prevent REST and MCP ingestion retries from replaying
  deleted document metadata or recreating the document.
- `mcp/access-surface`: align the `ingest_text` retry contract with the
  `operations/idempotency` exception for hard-deleted documents.

## Impact

### Contract

- `contracts/openapi.yaml`: add `DELETE /v1/documents/{document_id}` with `204`,
  CSRF, authorization, not-found, and failure responses.
- REST upload uses its existing `404` response for a deleted replay target; MCP
  `ingest_text` uses the existing `not_found` error format.
- Generated backend and frontend API artifacts will be regenerated with `make generate`.

### Database/migration

- The cleanup-intent schema and reconciler are already available on `develop`
  through `operations/worker-runtime`. Document deletion reuses the existing
  PostgreSQL outbox through `enqueue_cleanup_intent`; no new queue or migration
  is needed for deletion.
- Existing cascading foreign keys remove chunks and ingestion jobs when the
  document is deleted.

### Backend

- Add document deletion service and endpoint authorization.
- Persist a raw-object cleanup intent in the same database transaction as the
  document deletion.
- Preserve audit events after document deletion.

### Frontend

- Add a generated delete mutation to `src/features/documents/`.
- Add a destructive confirmation dialog, pending state, safe error messages, and
  document-list/detail invalidation.
- Add `document.deleted` to the audit action catalog.

### Tests

- Extend document API/service tests for authorization, tenant isolation, ACL subset
  checks, active ingestion, cleanup-intent persistence, cascades, and audit records.
- Extend documents page tests for role-based visibility, confirmation, pending,
  success, and error states.

## In Scope

- Hard deletion from the document console and session-authenticated REST API.
- Owner/admin tenant-wide deletion.
- Editor deletion constrained by the document ACL subset rule.
- Deletion of queued, processing, ready, and failed documents.
- Transactional cleanup of database records and durable asynchronous cleanup of
  private raw storage.
- Auditability and security tests.

## Out of Scope

- Soft-delete, restore, trash, or retention-period behavior.
- Document ownership/uploader tracking.
- New collection-level editor permissions.
- API-key document deletion.
- Bulk document deletion.
- Changes to document ACL editing or collection deletion.
- Changes to worker process supervision, worker scaling, queue adapters, Redis
  integration, or cleanup-intent reconciliation.

## Change Types

- Added
- Modified

## Decisions Requiring User Approval

None. The approved decisions are: hard delete, `204 No Content`, owner/admin
tenant-wide authority, editor ACL-subset authority, deletion of documents in all
ingestion states, and asynchronous raw-object cleanup through a durable outbox.
