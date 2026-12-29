# documents Specification

## Purpose

Provides secure tenant-scoped document intake and metadata visibility, establishing
the durable upload, ACL, deduplication, and private-storage contract for ingestion.

## Requirements

### Requirement: Supported documents can be uploaded asynchronously

The system SHALL accept multipart uploads for PDF, DOCX, Markdown, HTML, and plain
text files up to 25 MiB. A new accepted upload SHALL return `202` with document
status `queued` and an associated queued ingestion job.

#### Scenario: Upload a supported document

- **WHEN** an authorized principal uploads a valid supported file to an existing collection
- **THEN** the system creates the document and queued job atomically and returns the queued document

#### Scenario: Unsupported media is rejected

- **WHEN** an upload has an unsupported extension or MIME content that fails the allowlist and sniffing checks
- **THEN** the system returns `415` and persists neither a document nor an ingestion job

#### Scenario: Oversized upload is rejected

- **WHEN** an upload exceeds 25 MiB
- **THEN** the system returns `413` before persistence and does not retain the raw file

### Requirement: Upload metadata is validated and bounded

The system SHALL sanitize client filenames, compute the content hash from received
bytes, bound titles and JSON metadata, and reject empty files or malformed metadata.
Clients MUST NOT supply or override the stored content hash or storage key.

#### Scenario: Unsafe filename is normalized

- **WHEN** a valid upload contains path separators or traversal segments in its filename
- **THEN** the stored metadata contains a safe display filename and the generated storage key contains no client path

#### Scenario: Malformed metadata is rejected

- **WHEN** an upload supplies invalid JSON metadata or metadata exceeding the documented serialized limit
- **THEN** the system returns a validation error and creates no document or job

#### Scenario: Client hash is ignored

- **WHEN** a client attempts to provide a content hash or storage key in the request
- **THEN** the system rejects the unknown field or ignores no client-controlled value in favor of the server-computed hash and key

### Requirement: Document content-hash deduplication is tenant and collection scoped

The system SHALL deduplicate uploads by `(tenant_id, collection_id, content_hash)`.
A duplicate SHALL return the existing document with `deduplicated: true` and MUST
NOT create another document, raw object, or ingestion job.

#### Scenario: Duplicate upload returns the existing document

- **WHEN** the same bytes are uploaded to the same collection in the same tenant
- **THEN** the system returns the existing document, marks the response as deduplicated, and creates no new job

#### Scenario: Same bytes in another collection are accepted

- **WHEN** identical bytes are uploaded to a different collection in the same tenant
- **THEN** the system creates a separate document and queued ingestion job

#### Scenario: Same bytes in another tenant are isolated

- **WHEN** identical bytes are uploaded by a principal in another tenant
- **THEN** the system creates or resolves only a document in that other tenant and exposes no first-tenant resource

### Requirement: Document metadata visibility follows ACL and role policy

Owners and admins MAY list and read all document metadata in their tenant, with the
access audited. Editors and viewers SHALL only see documents whose `allowed_roles`
overlap their ACL roles. Metadata visibility MUST NOT grant access to raw content or
future chunks.

#### Scenario: Viewer lists only visible metadata

- **WHEN** a viewer lists documents with ACL roles that do not include one document's labels
- **THEN** the hidden document is omitted without a hidden-resource indicator

#### Scenario: Viewer reads a hidden document

- **WHEN** a viewer requests metadata for a document with no ACL overlap
- **THEN** the system returns `404` without document metadata or content

#### Scenario: Admin metadata access is audited

- **WHEN** an admin reads metadata for a document outside the admin's ACL roles
- **THEN** the system returns metadata but records a tenant-scoped audit event

### Requirement: Upload ACL labels are validated at the write boundary

Every document SHALL have a non-empty `allowed_roles` array. Labels MUST exist in the
current tenant. Editors may assign only labels they hold; owners and admins may assign
any existing tenant label. No upload may supply tenant identity or bypass tenant scope.

#### Scenario: Editor assigns held labels

- **WHEN** an editor uploads a document using labels held by that editor
- **THEN** the upload is accepted with those labels

#### Scenario: Editor assigns an unheld label

- **WHEN** an editor uploads a document using a valid tenant label not held by the editor
- **THEN** the system returns `403` and creates no document or job

#### Scenario: Unknown label is rejected

- **WHEN** any principal uploads a document with a label absent from the current tenant registry
- **THEN** the system returns a validation error and creates no document or job

### Requirement: Document and job state are durable and consistent

Documents and ingestion jobs SHALL persist only `queued`, `processing`, `ready`, or
`failed` statuses. New uploads SHALL start in `queued`; workers SHALL update both
records consistently, and a document MUST NOT be reported as ready until its full
chunk and embedding set is committed atomically.

#### Scenario: New document starts queued

- **WHEN** a new upload transaction commits
- **THEN** the document and its ingestion job both have status `queued`

#### Scenario: Upload transaction fails

- **WHEN** document, job, or required audit persistence fails before commit
- **THEN** the transaction rolls back and no document, job, or raw object remains authoritative

### Requirement: Document processing details are safe to inspect

Document detail SHALL expose bounded failure and processing metadata without stack
traces, raw content, filesystem paths, storage keys, or secrets.

#### Scenario: Failed document exposes safe failure details

- **WHEN** an authorized principal reads a failed document it can see
- **THEN** the response includes a stable error code, sanitized message, and attempt count

#### Scenario: Processing provenance is available

- **WHEN** a document has completed or attempted processing
- **THEN** its detail includes safe parser, chunker, embedding profile, and ready-time metadata

### Requirement: Authorized clients can retry and reindex documents

The system SHALL provide CSRF-protected retry and reindex mutations that reuse the
existing document job and return `202` with the queued or active state.

#### Scenario: Failed document is retried

- **WHEN** an owner, admin, or visible editor retries a failed document
- **THEN** the existing job is reset to `queued` without creating a second job

#### Scenario: Ready document is reindexed

- **WHEN** an owner, admin, or visible editor reindexes a ready document
- **THEN** the existing job is reset to `queued` and old chunks are not exposed as ready during processing

#### Scenario: Viewer is denied reprocessing

- **WHEN** a viewer attempts retry or reindex
- **THEN** the system returns `403` and preserves document and job state

#### Scenario: Hidden document is not enumerable

- **WHEN** an editor requests retry or reindex for a document outside its ACL
- **THEN** the system returns `404` without changing state

### Requirement: Visible documents expose ACL-filtered chunks

The system SHALL provide a bounded, cursor-paginated chunk read surface that applies
tenant and ACL predicates in SQL before returning content.

#### Scenario: Ready document chunks are listed

- **WHEN** a principal requests chunks for a visible ready document
- **THEN** the response returns ordered chunks with provenance and embedding metadata

#### Scenario: Non-ready document has no content chunks

- **WHEN** a principal requests chunks for a visible queued, processing, or failed document
- **THEN** the response returns an empty chunk list without partial content

#### Scenario: Owner cannot bypass chunk ACL

- **WHEN** an owner requests chunks for a document whose labels do not overlap the owner's ACL labels
- **THEN** the system returns no protected chunk content

### Requirement: Raw document objects are private

Raw files SHALL be stored under server-generated tenant-prefixed keys through the
storage contract. The HTTP API MUST NOT expose a public path or unauthenticated raw
file access, and storage failures MUST not produce a committed document without a
corresponding stored object.

#### Scenario: Unauthenticated raw-file access

- **WHEN** an unauthenticated client guesses a storage path
- **THEN** the request cannot retrieve the raw file

#### Scenario: Storage write fails

- **WHEN** the storage backend cannot persist the uploaded bytes
- **THEN** the request fails generically and no document or queued job is committed

### Requirement: Effective-read API keys can read visible document data

A valid API key with effective `read` permission SHALL list and read only document
metadata and chunks visible through the key's tenant and ACL roles. It SHALL NOT
read raw files.

#### Scenario: Read key reads a visible document

- **WHEN** an effective-read key requests a visible ready document and its chunks
- **THEN** the system returns only tenant- and ACL-authorized metadata and chunk content

#### Scenario: Read key requests a hidden document

- **WHEN** an effective-read key requests a document without ACL overlap
- **THEN** the system returns the existing hidden-resource response and no protected content

### Requirement: Ingest-scoped API keys can perform bounded document ingestion

A valid API key with the `ingest` scope SHALL create documents through the existing
asynchronous ingestion contract, subject to collection, input, tenant, and ACL
validation. It SHALL also be able to reindex a visible document, but shall not
delete documents, retry failed ingestion, PATCH documents, or change document ACLs.

#### Scenario: Ingest key creates a document

- **WHEN** an ingest-scoped key submits a valid supported document with held ACL labels
- **THEN** the system creates the document and job atomically and returns `202` with status `queued`

#### Scenario: Ingest key reindexes a visible document

- **WHEN** an ingest-scoped key calls `POST /v1/documents/{document_id}/reindex` for a tenant- and ACL-visible document
- **THEN** the system queues reindexing and returns the existing `202` accepted response

#### Scenario: Ingest key attempts document deletion

- **WHEN** an ingest-scoped key calls the document deletion operation
- **THEN** the system returns `403` and preserves the document and raw object

#### Scenario: Ingest key retries or patches a document

- **WHEN** an ingest-scoped key calls document retry or PATCH
- **THEN** the system returns `403` and leaves document state unchanged

#### Scenario: Ingest key assigns an unheld label

- **WHEN** an ingest-scoped key submits a label outside its ACL roles
- **THEN** the system returns `403` and creates no document, job, or raw object

### Requirement: API-key document operations remain tenant-isolated

Document and chunk operations authorized by API keys SHALL derive tenant identity
from the key and return the existing cross-tenant `404` behavior.

#### Scenario: Key requests a cross-tenant document

- **WHEN** a key supplies a document identifier owned by another tenant
- **THEN** the system returns `404` without metadata, chunks, or storage content

### Requirement: Authorized principals can hard-delete documents

The system SHALL provide a CSRF-protected document deletion operation that removes
the document and dependent ingestion data, records a durable raw-object cleanup
intent, and returns `204 No Content` after the transaction commits. After deletion
commits, ingestion retries MUST NOT replay metadata for that document.

#### Scenario: Owner or admin deletes a tenant document

- **WHEN** an owner or admin deletes any document belonging to the current tenant
- **THEN** the system removes the document, its ingestion job, and its chunks, records a durable cleanup intent for the raw object, and returns `204`

#### Scenario: An authorized caller retries a committed deletion

- **WHEN** a caller otherwise permitted to delete documents retries deletion after the original deletion committed
- **THEN** the system returns the generic `404` and records no additional success audit event or cleanup intent

#### Scenario: Concurrent deletions target the same document

- **WHEN** two authorized requests target the same document concurrently and the first deletion commits
- **THEN** one request returns `204` and the other returns the generic `404`, with exactly one success audit event and one cleanup intent in total

#### Scenario: Editor deletes a document within its ACL scope

- **WHEN** an editor deletes a document whose complete `allowed_roles` set is a subset of the editor's ACL roles
- **THEN** the system removes the document and its dependent data, records a durable cleanup intent, and returns `204`

#### Scenario: Editor deletes a visible document outside its ACL scope

- **WHEN** an editor attempts to delete a document visible under the existing ACL-overlap rule that also has an `allowed_roles` label the editor does not hold
- **THEN** the system returns `403` and preserves the document, ingestion job, chunks, and raw object

#### Scenario: Viewer attempts document deletion

- **WHEN** a viewer attempts to delete a document
- **THEN** the system returns `403` and performs no deletion

#### Scenario: Editor cannot delete a hidden document

- **WHEN** an editor attempts to delete a document in the current tenant that is outside the editor's ACL visibility
- **THEN** the system returns `404` without revealing whether the document exists

### Requirement: Deletion supports every ingestion state

The system SHALL allow an authorized principal to hard-delete a document in `queued`,
`processing`, `ready`, or `failed` state.

#### Scenario: Active ingestion is deleted

- **WHEN** an authorized principal deletes a queued or processing document
- **THEN** the system returns `204` and a later worker completion cannot recreate the document, job, or chunks

#### Scenario: Completed or failed ingestion is deleted

- **WHEN** an authorized principal deletes a ready or failed document
- **THEN** the system returns `204` and no document metadata or chunk content remains readable

### Requirement: Deletion failures preserve authoritative document state

The system MUST not commit a document deletion when database deletion, audit
persistence, or durable cleanup-intent persistence fails before commit.

#### Scenario: Cleanup-intent persistence fails

- **WHEN** the system cannot persist the raw-object cleanup intent
- **THEN** the system returns a generic server error and preserves the document and its dependent database records

#### Scenario: Database deletion fails

- **WHEN** the database cannot commit the document deletion
- **THEN** the system returns a generic server error and does not expose database details

#### Scenario: Asynchronous raw-object cleanup fails

- **WHEN** the cleanup worker cannot delete the raw object after the document transaction has committed
- **THEN** the document remains deleted, the cleanup intent remains retryable, and no document metadata or chunk content becomes readable again

### Requirement: Document deletion remains tenant-isolated and CSRF-protected

The deletion operation SHALL derive tenant identity from the authenticated session,
enforce authorization at the database query boundary, and require a valid CSRF token
and a console session.

#### Scenario: Missing or invalid CSRF token

- **WHEN** a browser session submits a document deletion without a valid CSRF token
- **THEN** the system returns `403` and preserves all document data

#### Scenario: Cross-tenant identifier

- **WHEN** an owner, admin, or editor submits a document identifier owned by another tenant for deletion
- **THEN** the system returns `404` and performs no cross-tenant query result or deletion

#### Scenario: Unauthenticated deletion

- **WHEN** an unauthenticated client submits a document deletion request
- **THEN** the system returns `401` and performs no deletion

#### Scenario: API key attempts document deletion

- **WHEN** a caller authenticates with a valid API key, including one with the `ingest` scope, and requests document deletion within the applicable key and tenant rate limits
- **THEN** the system returns `403` and preserves the document, ingestion job, chunks, and raw object without enqueuing cleanup

#### Scenario: API key exceeds its rate limit when attempting deletion

- **WHEN** a caller authenticates with a valid API key and requests document deletion after exceeding the applicable key or tenant rate limit
- **THEN** the system returns `429` with `Retry-After` and performs no deletion or cleanup
