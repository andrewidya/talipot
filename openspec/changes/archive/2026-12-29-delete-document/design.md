# Design

## Context

The existing document routes support listing, metadata reads, upload, retry, and
reindex. `Document` owns cascading relationships to `IngestionJob` and `Chunk`, and
the raw object is addressed by a server-generated storage key through
`DocumentStorage`. The current ingestion worker fences completion by matching a
job lease and document row. The archived `worker-runtime` change has already
landed on `develop`; its durable cleanup outbox, reconciler, and worker
supervision are specified in `operations/worker-runtime`.

See `proposal.md` and the delta specs for the approved behavior. The implementation
must preserve tenant isolation, SQL-level ACL authorization, CSRF protection, audit
atomicity, and generated-client parity.

## Goals / Non-Goals

**Goals:**

- Add a session-only `DELETE /v1/documents/{document_id}` operation returning `204`.
- Enforce owner/admin tenant-wide deletion and editor ACL-subset deletion at the
  database query boundary.
- Delete database dependents and persist a durable cleanup intent for the private
  raw object for every ingestion state.
- Prevent an in-flight worker from committing results after its document is deleted.
- Keep successful and denied deletion actions observable without protected content.
- Expose a safe, confirmed delete action in the documents console.

**Non-Goals:**

- No soft-delete state, restore flow, retention policy, bulk operation, uploader
  ownership, or new collection permission model.
- No API-key deletion surface.
- No change to chunk ACL semantics, document upload deduplication, or collection
  deletion policy.

## Decisions

### Contract and authentication

- Add a `DELETE` operation beside the existing document detail route.
- Use the session-cookie security scheme and `CsrfToken`, matching collection,
  API-key management, and other browser mutation endpoints. A valid API key
  receives `403` even when it has `ingest` scope, unless the shared key or tenant
  rate limit rejects the request first with `429` and `Retry-After`.
- Return `204 No Content` on success, with standard `401`, `403`, `404`, `422`,
  `429`, and `500` error envelopes. Hidden and cross-tenant documents use the
  existing generic `404` behavior.
- Return `204` after the database deletion, audit event, and cleanup intent commit;
  physical raw-object removal is asynchronous.
- Add the operation to OpenAPI first and run `make generate`; generated Pydantic
  and Orval files remain untouched by hand.

### Authorization and query boundary

- Add a framework-independent `delete_document` service in
  `backend/talipot/services/documents.py`.
- Reject API-key principals and viewers before mutation.
- Query the document and its ingestion job using the principal tenant predicate.
  Owners/admins use tenant scope alone. Editors first query eligible documents
  with an SQL array-containment predicate equivalent to
  `document.allowed_roles <@ principal.acl_roles`, so every document label must be
  held by the editor.
- If no eligible row exists for an editor, run a second SQL existence query using
  the normal ACL-overlap visibility predicate. A visible but non-subset document
  returns `403`; a hidden or cross-tenant identifier returns `404`. Do not fetch
  a broader row and perform the authorization decision only in Python.
- Lock the document first, then lock its ingestion job when present. Worker and
  reprocessing queries that lock both rows use the same order, so deletion and
  ingestion state updates serialize without a lock-order deadlock.
- If another request already committed the deletion, return the same generic
  `404` as for a missing document. Concurrent requests must produce only one
  `204`, one success audit event, and one cleanup intent when a deletion commits.

### Deletion transaction and cleanup intent

- Capture the document identifier, collection identifier, and storage key before
  scheduling deletion.
- Lock the document and its ingestion job when present. Delete the document with
  a tenant-scoped SQL bulk `DELETE` and flush so the existing cascading foreign
  keys remove its ingestion job and chunks without loading dependent ORM
  collections into memory. Documents without an ingestion job are valid delete
  targets and follow the same transaction.
- Call `enqueue_cleanup_intent` from `talipot.services.cleanup_outbox` with the
  same database session and the captured tenant, document identifier, and
  server-generated storage key. The existing outbox lifecycle is defined by
  `operations/worker-runtime`.
- Add the successful audit event to the same database transaction.
- Commit only after database deletion, audit persistence, and cleanup-intent
  persistence have completed. Roll back on any failure and return a generic server
  error.
- The delete response does not wait for storage deletion. After `204`, the raw
  object has no readable document resource and the reconciler owns eventual,
  idempotent physical cleanup.

### Idempotent ingestion retries

- In REST document upload and MCP `ingest_text`, check that the original document
  ID belongs to an existing row in the authenticated tenant before returning a
  stored replay response. Use the ID in the stored result for both newly created
  and deduplicated documents.
- If the row is gone, return the existing REST `404` or MCP `not_found` error
  without the old payload or a REST `Location` header. Keep the existing
  reservation, request hash, and expiry so a retry cannot create a replacement
  and a changed payload still conflicts. Keep the existing configured retention
  period (24 hours by default). Ordinary processing can resume after the key
  expires, subject to current validation.

### Existing ingestion fencing

- Deletion is allowed for `queued`, `processing`, `ready`, and `failed` documents.
- A worker that already holds a lease may finish parsing, but its completion,
  failure, or finalization query must fail the existing document/job lease lookup
  after the row is deleted. It must not recreate the document or insert orphan
  chunks.
- Add regression coverage using the existing lease/finalization service behavior.
  Worker process supervision and cleanup-intent reconciliation are not part of this
  change.

### Audit behavior

- Successful deletion records `document.deleted` with tenant, actor, request,
  document resource ID, collection ID when available, and result `ok`.
- Authorization denials for session principals record a sanitized denied
  content-action event when the authenticated tenant and actor are safely known.
  The HTTP response remains generic and does not reveal hidden-resource existence.
- No audit metadata contains document content, storage keys, raw bytes, credentials,
  tokens, or authorization headers.
- Keep audit insertion in the mutation transaction for successful deletion; denied
  events follow the existing isolated denial-recording pattern so the denial
  remains enforced if the audit write fails.

### Frontend interaction

- Extend `src/features/documents/` with the generated `useDeleteDocument` mutation
  and a small confirmation dialog using the existing shadcn/ui `Dialog` and
  `Button` primitives; no new primitive is required.
- Show the delete action for owner/admin users and for editors only when the
  document ACL labels are a subset of the session ACL labels. This is UX filtering
  only; the backend remains authoritative.
- Require explicit confirmation with the document title, disable the destructive
  button while pending, and display safe status-specific errors for `401`, `403`,
  `404`, and generic failures.
- On success, close the confirmation dialog, clear a matching selected document,
  invalidate the document list and detail queries, and stop displaying the deleted
  row. Existing loading, empty, expired-session, and error states remain unchanged.
- Add `document.deleted` to the audit action catalog so authorized audit readers
  can filter the new event.
- Use generated hooks and types from `@/api/generated`; do not add manual HTTP
  calls or duplicate API interfaces.

### SQL/schema impact

No pgvector impact or new migration. This change uses the existing PostgreSQL
cleanup-outbox table from migration `f4a7b8c9d0e1`. Document foreign keys cascade
to chunks and ingestion jobs. Verification uses tenant/ACL authorization tests,
cascade assertions, cleanup-intent persistence tests, worker lease tests, and
contract tests.

### Baseline verification

Before implementing deletion, verify the migrated schema, PostgreSQL outbox,
and cleanup reconciler on the synchronized feature branch. Record passing
migration-check, outbox, and reconciler test results in task P.1 before enabling
document deletion.

## Risks / Trade-offs

- **[Risk]** An editor with broad ACL labels can delete many documents.
  **Mitigation:** enforce the complete ACL-subset predicate in SQL, keep owner/admin
  authority distinct, and add negative tests for one missing label.
- **[Risk]** Deleting while a worker is parsing can produce a late worker error.
  **Mitigation:** lock the job/document pair, rely on the existing lease fence, and
  test completion after deletion; do not leak the error to the delete response.
- **[Risk]** The raw object can remain temporarily after `204`.
  **Mitigation:** persist the cleanup intent atomically, make reconciliation
  retryable and idempotent, and expose no document resource after the transaction
  commits.
- **[Risk]** A shared storage key could be removed while another document references
  it. **Mitigation:** the reconciler checks remaining references before deleting
  the object, even though the current uniqueness constraint normally prevents
  sharing.
- **[Risk]** Generated client drift can hide contract mismatches.
  **Mitigation:** make `make generate` a contract task and run generated-client
  typecheck/build verification.

## Migration Plan

1. Verify the existing `worker-runtime` migration and cleanup tests.
2. Update the OpenAPI contract and regenerate backend/frontend artifacts.
3. Deploy backend route, deletion service, audit, and tests.
4. Deploy the console delete action after generated hooks are available.
5. If rollback is required, keep the outbox reconciler running until pending
   cleanup intents are drained, then revert the backend/frontend contract together.
   Previously deleted documents cannot be restored because this is hard delete.

## Open Questions

None.

## Decisions Requiring User Approval

None. Hard delete, ACL-subset editor scope, all-state deletion, session-only
mutation, and `204 No Content` have been approved.
