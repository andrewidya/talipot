# Spec Delta

## ADDED Requirements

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
