# collections Specification

## Purpose

Provides tenant-scoped knowledge collections with bounded chunking configuration
that documents can reference before asynchronous ingestion is introduced.

## Requirements

### Requirement: Collection lifecycle is tenant-scoped

The system SHALL allow authorized principals to list, create, read, update, and
delete collections belonging to the current tenant. Collection identifiers from
another tenant MUST behave as not found.

#### Scenario: Create a collection

- **WHEN** an owner, admin, or editor submits a valid collection name and chunking configuration
- **THEN** the system creates and returns a collection belonging to the authenticated tenant

#### Scenario: List collections

- **WHEN** an authenticated member requests the collection list
- **THEN** the response contains only collections belonging to the member's tenant

#### Scenario: Cross-tenant collection access

- **WHEN** a principal requests a collection identifier owned by another tenant
- **THEN** the system returns `404` without revealing whether the collection exists

### Requirement: Collection configuration is bounded

Collection names SHALL be non-empty and bounded. `chunk_size` SHALL default to 512
tokens and accept values from 128 through 2048. `chunk_overlap` SHALL default to 64
tokens, accept values from 0 through 512, and be lower than `chunk_size`.

#### Scenario: Defaults are applied

- **WHEN** a valid collection is created without chunking values
- **THEN** the collection uses `chunk_size` 512 and `chunk_overlap` 64

#### Scenario: Invalid chunking is rejected

- **WHEN** a collection request contains an out-of-range value or overlap greater than or equal to size
- **THEN** the system returns a validation error and creates or changes no collection

#### Scenario: Duplicate name is rejected

- **WHEN** a tenant creates a collection whose normalized name already exists in that tenant
- **THEN** the system returns a conflict and preserves the existing collection

### Requirement: Collection mutation authority is enforced

Owners, admins, and editors SHALL create and update collections. Only owners and
admins SHALL delete collections. Viewers MUST be denied all collection mutations.

#### Scenario: Viewer attempts to create a collection

- **WHEN** a viewer submits a collection creation request
- **THEN** the system returns `403` and creates no collection

#### Scenario: Editor deletes a collection

- **WHEN** an editor attempts to delete a collection
- **THEN** the system returns `403` and leaves the collection unchanged

### Requirement: Non-empty collections cannot be deleted

The system MUST reject deletion of a collection that contains documents rather than
cascading or orphaning those documents.

#### Scenario: Delete an empty collection

- **WHEN** an owner or admin deletes an empty collection in the current tenant
- **THEN** the collection is removed and the system returns a successful deletion response

#### Scenario: Delete a collection with documents

- **WHEN** an owner or admin deletes a collection containing one or more documents
- **THEN** the system returns a conflict and preserves the collection and its documents

### Requirement: Collection mutations are transactionally observable

A successful collection mutation SHALL return server-generated identifiers and
timestamps only after the database transaction commits. A failed mutation MUST leave
the collection state unchanged.

#### Scenario: Database failure during creation

- **WHEN** persistence fails while creating a collection
- **THEN** the request fails without exposing database details and no partial collection remains

### Requirement: Read-scoped API keys can read collections

A valid API key with effective `read` permission SHALL be able to list and read
collections within its tenant. Collection mutations SHALL remain unavailable to
API keys.

#### Scenario: Read key lists collections

- **WHEN** a valid effective-read key requests the collection list
- **THEN** the response contains only collections from the key's tenant

#### Scenario: Ingest key lists collections

- **WHEN** a key with only the persisted `ingest` scope requests the collection list
- **THEN** the response contains only collections from the key's tenant

#### Scenario: API key mutates a collection

- **WHEN** an API key attempts to create, update, or delete a collection
- **THEN** the system returns `403` and leaves collections unchanged

### Requirement: Collection reads preserve existing tenant isolation

Collection reads authorized by API keys SHALL use the key-derived tenant and return
the same not-found behavior for identifiers outside that tenant as session reads.

#### Scenario: Key requests another tenant's collection

- **WHEN** a key supplies a collection identifier outside its tenant
- **THEN** the system returns `404` without revealing collection data
