# idempotency Specification

## Purpose

Provides reliable replay protection for content-foundation mutations when clients
retry collection creation or multipart document uploads.

## Requirements

### Requirement: Idempotency keys are tenant and route scoped

The system SHALL scope each idempotency record by authenticated tenant, route, and
client key. A client-supplied key MUST NOT select or replay a result from another
tenant or endpoint.

#### Scenario: Same key on different routes

- **WHEN** a client reuses one key on collection creation and document upload
- **THEN** the system treats the requests as separate idempotency scopes

#### Scenario: Cross-tenant key reuse

- **WHEN** the same key is used by principals in two tenants
- **THEN** each tenant receives only the result created within its own tenant scope

### Requirement: Identical retries replay the committed response

Identical retries with the same scoped key SHALL replay the stored status and body
without re-executing the mutation. Records SHALL expire after
`IDEMPOTENCY_TTL_HOURS` (default 24; range 1–168 hours). REST upload and MCP
`ingest_text` retries SHALL return not found if the referenced document was
hard-deleted. They MUST NOT return the stored payload, recreate the document, or
change the key's original expiry.

#### Scenario: Collection creation is retried

- **WHEN** a client retries a committed collection creation with the same key and payload
- **THEN** the system returns the original response and creates only one collection

#### Scenario: Upload is retried

- **WHEN** a client retries a committed document upload with the same key and multipart payload
- **THEN** the system returns the original response and creates no second document or job

#### Scenario: REST upload replay references a deleted document

- **WHEN** a client retries a committed REST upload with the same unexpired key and identical multipart payload after the document in the stored response has been hard-deleted
- **THEN** the system returns a generic `404` without document metadata or a document `Location` header and creates no document, job, or raw object

#### Scenario: MCP ingestion replay references a deleted document

- **WHEN** a client retries MCP `ingest_text` with the same unexpired key and identical payload after the document in the stored result has been hard-deleted
- **THEN** the tool returns a generic `not_found` error without document or job data and creates no document, job, or raw object

#### Scenario: Expired key is reused

- **WHEN** a client reuses a key after the retention period recorded when the key was reserved
- **THEN** the system treats the request as a new operation subject to current validation

### Requirement: Payload mismatch returns a conflict

The system MUST compare a repeated request's canonical request hash with the stored
hash. Reusing a scoped key with a different payload SHALL return `409 conflict` and
MUST NOT mutate any resource.

#### Scenario: Key is reused with changed collection data

- **WHEN** a client changes the collection name while reusing an existing key
- **THEN** the system returns `409` and creates no additional collection

#### Scenario: Key is reused with changed file bytes

- **WHEN** a client changes uploaded bytes or relevant multipart fields while reusing an existing key
- **THEN** the system returns `409` and creates no additional document or job

### Requirement: Idempotency reservations are transactionally safe

Concurrent identical requests SHALL serialize so one request owns the mutation and
later requests replay its committed result, including the deleted-document
exception. If the owning transaction rolls back, the reservation SHALL not
prevent a later request from executing.

#### Scenario: Concurrent identical uploads

- **WHEN** two requests with the same tenant, route, key, and payload arrive concurrently
- **THEN** exactly one document and job are created and both callers receive the committed result

#### Scenario: Owning transaction fails

- **WHEN** the transaction holding an idempotency reservation fails before commit
- **THEN** the reservation is released by rollback and a later retry may execute normally

### Requirement: Idempotency records do not retain sensitive upload content

Stored idempotency data SHALL contain only the request hash, response status, response
body, scope, and expiry. It MUST NOT contain raw file bytes, secrets, authorization
headers, or full document content.

#### Scenario: Upload replay data is inspected

- **WHEN** an idempotency record exists for a document upload
- **THEN** its persisted fields contain no raw bytes, bearer/session credentials, or document body

### Requirement: API-key creation supports tenant-scoped idempotency

API-key creation SHALL support the existing `Idempotency-Key` semantics, scoped by
tenant and route, with the same configured retention period as other supported
mutations. The idempotency record MUST NOT store the returned API-key secret.

#### Scenario: API-key creation is retried

- **WHEN** an authorized creator retries an identical key-creation request with the same idempotency key
- **THEN** the system returns the original creation response without creating another active key

#### Scenario: API-key response is replayed

- **WHEN** a committed key creation is replayed during its retention period
- **THEN** the response follows the approved one-time secret policy and does not disclose the secret a second time

#### Scenario: Idempotency storage is inspected

- **WHEN** an operator reads the committed idempotency record for a key creation
- **THEN** it contains only safe response metadata and no full token, secret, hash, or authorization header

#### Scenario: Creation is retried while in flight

- **WHEN** an identical request arrives before the first creation transaction commits
- **THEN** the retry waits for or receives the committed safe response and never receives a second secret

### Requirement: API-key idempotency rejects payload changes

Reusing an API-key creation idempotency key with a different canonical payload SHALL
return `409 conflict` and SHALL NOT create or revoke any key.

#### Scenario: Key scope changes on retry

- **WHEN** a client reuses a creation idempotency key with different scopes or ACL roles
- **THEN** the system returns `409` and leaves key state unchanged
