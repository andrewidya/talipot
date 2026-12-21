# Spec Delta

## MODIFIED Requirements

### Requirement: Document and job state are durable and consistent

Documents and ingestion jobs SHALL persist only `queued`, `processing`, `ready`, or
`failed` statuses. New uploads SHALL start in `queued`; workers SHALL update both
records consistently, and a document MUST NOT be reported as ready until its full
chunk and embedding set is committed atomically.

#### Scenario: New document starts queued

- **WHEN** a new upload transaction commits
- **THEN** the document and its ingestion job both have status `queued`

#### Scenario: Worker marks processing

- **WHEN** a worker successfully claims a queued job
- **THEN** the document and job both have status `processing` with an active lease

#### Scenario: Successful processing becomes ready

- **WHEN** all chunks and embeddings commit successfully
- **THEN** the document and job both become `ready` in the same transaction

#### Scenario: Processing failure becomes failed or queued

- **WHEN** processing fails
- **THEN** the document and job become `failed` or are requeued according to the retry policy, with no partial ready state

#### Scenario: Upload transaction fails

- **WHEN** document, job, or required audit persistence fails before commit
- **THEN** the transaction rolls back and no document, job, or raw object remains authoritative

## ADDED Requirements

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
