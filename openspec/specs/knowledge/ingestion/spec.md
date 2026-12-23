# ingestion Specification

## Purpose

Provides reliable asynchronous processing that converts tenant-owned source files
into deterministic, provenance-rich chunks and fixed-profile embeddings.

## Requirements

### Requirement: Queued jobs are claimed exclusively

The system SHALL allow only one worker lease for an eligible queued job at a time.
Claims MUST be tenant-safe and MUST fence stale workers before final state writes.

#### Scenario: Two workers claim one job

- **WHEN** two workers attempt to claim the same eligible job concurrently
- **THEN** exactly one worker receives the lease and the other receives no claim

#### Scenario: Stale lease is reclaimed

- **WHEN** a processing lease exceeds the configured stale timeout
- **THEN** a worker requeues it safely and the previous lease cannot finalize it

### Requirement: Processing transitions are durable

The system SHALL transition a document and its job together through `queued`,
`processing`, `ready`, and `failed` without exposing partial processing state.

#### Scenario: Successful processing becomes ready

- **WHEN** parsing, chunking, embedding, and chunk persistence all succeed
- **THEN** the document and job become `ready` in the same committed transaction

#### Scenario: Partial processing does not become ready

- **WHEN** a parser or embedding step fails before all chunks are persisted
- **THEN** the document is not `ready` and no partial new chunk set is committed

### Requirement: Retry policy distinguishes failures

The system SHALL classify parse failures as permanent and transient processing
failures as retryable with bounded exponential backoff and a maximum attempt count.

#### Scenario: Parse failure reaches failed state

- **WHEN** a supported file cannot be parsed safely
- **THEN** the job becomes `failed` with a sanitized failure code and no automatic retry

#### Scenario: Transient failure is retried

- **WHEN** storage or embedding fails transiently before the attempt limit
- **THEN** the job is requeued with a future `run_after` according to the backoff policy

#### Scenario: Retry limit is reached

- **WHEN** a retryable failure occurs at the maximum configured attempt count
- **THEN** the job and document become `failed` without another automatic attempt

### Requirement: Supported formats produce normalized blocks

The system SHALL parse PDF, DOCX, Markdown, HTML, and plain text into ordered,
normalized blocks while preserving available page and structural provenance.

#### Scenario: Structured document preserves provenance

- **WHEN** a DOCX, Markdown, or HTML document contains headings, lists, tables, or code
- **THEN** the parsed blocks retain their order, kind, heading path, and source text

#### Scenario: PDF preserves page ranges

- **WHEN** a PDF contains text on multiple pages
- **THEN** parsed blocks carry the page range from which their text originated

#### Scenario: Malformed input is rejected safely

- **WHEN** a supported file is malformed or exceeds parser resource limits
- **THEN** processing fails with a stable sanitized error and no raw parser details

### Requirement: Chunking is deterministic and metadata-aware

The system SHALL combine document-aware block packing with token-aware recursive
splitting using the collection size and overlap configuration.

#### Scenario: Blocks remain intact when they fit

- **WHEN** adjacent blocks fit within the configured chunk size
- **THEN** they are packed without splitting structural boundaries

#### Scenario: Oversized block is recursively split

- **WHEN** one block exceeds the configured chunk size
- **THEN** it is split at paragraph, sentence, and token boundaries until every chunk fits

#### Scenario: Chunk metadata is preserved

- **WHEN** a chunk is produced
- **THEN** it includes page range, heading path, source offsets, block types, token counts, and parser/chunker versions

#### Scenario: Repeated processing is stable

- **WHEN** the same document is processed with the same parser, chunker, and collection configuration
- **THEN** it produces the same ordered chunk content, metadata, and content hashes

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
