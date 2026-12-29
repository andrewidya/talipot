# Spec Delta

## MODIFIED Requirements

### Requirement: MVP tool fields are explicitly defined

The four tools SHALL use these JSON fields: search uses `query`, optional
`collection_ids`, `top_k`, and `rerank`; document uses `document_id`, `cursor`, and
`limit`; collections uses `cursor` and `limit`; ingestion uses `text`,
`collection_id`, optional `title`, `metadata`, `acl_roles`, and `idempotency_key`.
Ingestion retries SHALL follow `operations/idempotency`.

#### Scenario: Ingestion retry uses an idempotency key

- **WHEN** `ingest_text` is retried with the same unexpired tenant-scoped `idempotency_key` and identical payload, and the document referenced by the stored result still exists
- **THEN** the tool returns the original safe accepted result without creating a second document or job

#### Scenario: Ingestion retry references a hard-deleted document

- **WHEN** `ingest_text` is retried with the same unexpired tenant-scoped `idempotency_key` and identical payload after the document referenced by the stored result has been hard-deleted
- **THEN** the tool returns the generic `not_found` error without document or job data and creates no document, job, or raw object

#### Scenario: Tool omits a required field

- **WHEN** a tool request omits a required field such as `query`, `document_id`, or ingestion `text`
- **THEN** the tool returns a validation error and performs no protected work
