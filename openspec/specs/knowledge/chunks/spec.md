# chunks Specification

## Purpose

Provides tenant-owned chunk storage and inspection with complete source provenance,
ACL labels, and fixed-profile embeddings for later retrieval.

## Requirements

### Requirement: Chunks are tenant-owned and ordered

Every chunk SHALL belong to exactly one tenant and document, and chunk indexes
SHALL be unique and ordered within that document.

#### Scenario: Chunk set is persisted

- **WHEN** a processing attempt succeeds
- **THEN** all chunks reference the document tenant and have unique sequential indexes

#### Scenario: Tenant mismatch is rejected

- **WHEN** a chunk write pairs a document with a different tenant
- **THEN** the database rejects the write and no chunk set is committed

### Requirement: Chunk ACL is explicit and non-empty

Each chunk SHALL carry the document's non-empty `allowed_roles` labels, and the
labels SHALL remain available as SQL data for overlap filtering.

#### Scenario: Document ACL is copied to chunks

- **WHEN** a document is chunked
- **THEN** each committed chunk has the same allowed labels as the document

#### Scenario: Empty chunk ACL is rejected

- **WHEN** a chunk write contains no allowed labels
- **THEN** persistence fails and the document cannot become ready

### Requirement: Chunk provenance is inspectable

Each chunk SHALL expose source location, structural context, token accounting,
parser/chunker versions, and content identity without exposing storage secrets.

#### Scenario: Chunk inspector returns provenance

- **WHEN** an authorized principal reads a visible chunk
- **THEN** the response includes page range, heading path, source offsets, block types, token counts, versions, and content

#### Scenario: Chunk does not expose storage secrets

- **WHEN** a chunk is inspected
- **THEN** the response contains no storage key, raw file path, session secret, or authorization token

### Requirement: Chunk reads enforce tenant and ACL in SQL

Chunk list and detail reads MUST filter by the authenticated tenant and ACL overlap
before returning chunk rows. Owner and admin roles MUST NOT bypass content ACLs.

#### Scenario: ACL mismatch returns no chunk content

- **WHEN** a principal requests chunks whose labels do not overlap its ACL labels
- **THEN** the system returns no protected chunk content

#### Scenario: Cross-tenant chunk access is hidden

- **WHEN** a principal requests a chunk or document identifier from another tenant
- **THEN** the system returns `404` without revealing chunk data

#### Scenario: Admin lacks the document ACL

- **WHEN** an admin requests chunks for a metadata-visible document without ACL overlap
- **THEN** the system returns no chunk content

### Requirement: Chunk embeddings are fixed and traceable

Each committed embedding SHALL have dimension `384` and provenance for the model
profile, prefix, token count, and deterministic embedding input hash.

#### Scenario: Wrong embedding dimension is rejected

- **WHEN** an embedding does not have the configured dimension
- **THEN** the processing attempt fails and no incomplete chunk set becomes ready

#### Scenario: Embedding provenance is returned

- **WHEN** a chunk is inspected
- **THEN** the response includes the approved model profile and embedding token accounting

### Requirement: Chunk replacement is atomic

Replacing a document's chunks SHALL commit the complete replacement atomically and
MUST NOT expose a partially replaced set.

#### Scenario: Reindex succeeds

- **WHEN** a reindex attempt produces all chunks and embeddings
- **THEN** the old set is replaced in one commit and the document becomes ready

#### Scenario: Reindex fails

- **WHEN** parsing or embedding fails during reindex
- **THEN** no partial replacement is committed and the document is not reported ready
