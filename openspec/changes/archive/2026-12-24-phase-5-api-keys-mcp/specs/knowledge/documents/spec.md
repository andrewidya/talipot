# Spec Delta

## ADDED Requirements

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
