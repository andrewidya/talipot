# Spec Delta

## ADDED Requirements

### Requirement: Authorized principals can hard-delete documents

The system SHALL provide a CSRF-protected document deletion operation that removes
the document and dependent ingestion data, records a durable raw-object cleanup
intent, and returns `204 No Content` after the transaction commits.
After deletion commits, REST upload and MCP ingestion retries MUST NOT replay
metadata for that document, as specified by `operations/idempotency`.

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
- **THEN** the system returns `429` with `Retry-After` as specified by `identity/api-keys` and performs no deletion or cleanup
