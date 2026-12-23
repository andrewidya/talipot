# Spec Delta

## MODIFIED Requirements

### Requirement: Embeddings use the pinned profile

The system SHALL embed each chunk with the allowlisted `multilingual-e5-small`
profile, dimension `384`, and the `passage: ` prefix loaded once per worker
process. The profile SHALL be registered as a custom runtime model when the
pinned FastEmbed version does not provide it as a built-in model.

#### Scenario: Embedding input includes approved context

- **WHEN** a chunk is embedded
- **THEN** the input contains the passage prefix, document title, heading context, and normalized chunk text

#### Scenario: Authorization metadata is excluded

- **WHEN** an embedding input is built
- **THEN** tenant IDs, ACL labels, storage keys, content hashes, secrets, and arbitrary user metadata are excluded

#### Scenario: Embedding provenance is recorded

- **WHEN** a chunk embedding is committed
- **THEN** model name, revision, dimension, prefix, token count, and input hash are available for inspection

#### Scenario: Custom embedding artifact is verified

- **WHEN** the worker loads the pinned embedding profile
- **THEN** it verifies the local artifact files against the manifest before creating the runtime

### Requirement: Processing is resource bounded

The system SHALL bound parser input, extraction time, chunk count, embedding batch
size, worker concurrency, and model resource use with configuration validation.

#### Scenario: Resource limit is exceeded

- **WHEN** a document exceeds a configured parser, chunk, or embedding limit
- **THEN** processing fails safely with a sanitized resource-limit error

#### Scenario: Model loading fails

- **WHEN** the pinned embedding model cannot load at worker startup
- **THEN** the worker is not considered ready and does not claim ingestion jobs

#### Scenario: Artifact is missing or corrupted

- **WHEN** the embedding artifact directory or manifest is missing, mismatched, or corrupted
- **THEN** worker startup fails without claiming queued jobs or exposing model internals in the worker error

### Requirement: Manual retry and reindex preserve state rules

The system SHALL allow authorized clients to requeue failed documents for retry and
ready or failed documents for reindex without creating a second active job. A new
processing cycle SHALL reset the job attempt counter.

#### Scenario: Failed document is manually retried

- **WHEN** an authorized client retries a failed document
- **THEN** its job is reset to `queued`, its attempt counter is reset, and the response is `202` with the active state

#### Scenario: Ready document is reindexed

- **WHEN** an authorized client reindexes a ready document
- **THEN** the existing job is reset to `queued` with a fresh attempt counter and the response is `202`

#### Scenario: Viewer attempts reprocessing

- **WHEN** a viewer requests retry or reindex
- **THEN** the system returns `403` and does not change document or job state
