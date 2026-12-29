# Spec Delta

## MODIFIED Requirements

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

- **WHEN** a client retries a committed document upload with the same key and multipart payload and the referenced document still exists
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

### Requirement: Idempotency reservations are transactionally safe

Concurrent identical requests SHALL serialize so one request owns the mutation and
later requests follow the committed-response replay rules, including the exception
for deleted documents. If the owning transaction rolls back, the reservation SHALL
not prevent a later request from executing.

#### Scenario: Concurrent identical uploads

- **WHEN** two requests with the same tenant, route, key, and payload arrive concurrently and the resulting document still exists at replay time
- **THEN** exactly one document and job are created and both callers receive the committed result

#### Scenario: Owning transaction fails

- **WHEN** the transaction holding an idempotency reservation fails before commit
- **THEN** the reservation is released by rollback and a later retry may execute normally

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
