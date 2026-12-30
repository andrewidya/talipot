# Design

## Context

Phase 2 persists private raw files, documents, and one queued ingestion job per
document. There is no worker runtime, parser boundary, chunk table, embedding
loader, or processing API. The implementation must preserve the contract-first
workflow, keep services independent of FastAPI, and enforce tenant and ACL rules
at the SQL boundary.

## Goals / Non-Goals

**Goals:**

- Process queued jobs safely with horizontally scalable PostgreSQL workers.
- Produce deterministic, provenance-rich chunks for every supported format.
- Keep document readiness atomic: no document is `ready` with partial chunks.
- Make retries, reindexing, failures, and chunk inspection observable and safe.
- Keep embedding inputs reproducible and tied to the accepted model profile.

**Non-Goals:**

- Retrieval, query embeddings, keyword/vector ranking, RRF, and reranking.
- Semantic or LLM-based chunking.
- Destructive document lifecycle changes or cloud storage implementation.

## Decisions

### 1. Job queue and lease fencing

Workers claim one eligible queued job using `SELECT ... FOR UPDATE SKIP LOCKED`,
set the job and document to `processing`, and commit the lease before reading the
raw object. A lease token and `locked_at` timestamp fence stale workers. A stale
processing job is reclaimed only when its lease has expired; final state updates
must match the lease token. Workers renew the lease while processing.

The existing one-job-per-document constraint is retained. Retry and reindex reset
the same job to `queued`, clear failure state, and set `run_after`. Retryable
failures use bounded exponential backoff; permanent parse failures become
`failed` immediately. The default maximum is three attempts, configurable with
safe bounds.

This uses PostgreSQL instead of Redis because the architecture already treats the
database as the MVP queue and it keeps job state transactional with document
state. Queue claiming, stale reclaim, duplicate claims, and lease fencing are
verified with PostgreSQL integration tests using multiple sessions.

### 2. Document-aware block extraction

Each parser returns an internal ordered block stream rather than an unstructured
string. A block contains its kind, normalized text, page range when available,
source character offsets, source order, heading path, and parser version.

PDF preserves page ranges and text blocks; DOCX preserves headings, paragraphs,
lists, and tables; Markdown and HTML preserve heading hierarchy, paragraphs,
lists, code, and tables; plain text uses paragraphs and sentence boundaries.
Malformed or resource-limit failures are classified without exposing parser
exceptions to clients. Parser fixtures verify page and structural provenance.

### 3. Hybrid deterministic chunking

The chunker packs adjacent blocks up to the collection `chunk_size` and avoids
splitting a block that fits. Oversized blocks recurse through paragraph, sentence,
and whitespace/token boundaries until they fit. Tables preserve row boundaries
when possible; lists and code blocks remain coherent when possible.

The configured `chunk_overlap` is copied from safe token boundaries and does not
duplicate whole headings or tables unnecessarily. The chunk content remains
normalized source text. Heading and document-title context is included in the
embedding input, while page and authorization metadata remain separate.

Every chunk records `content_token_count`, `embedding_token_count`, page range,
heading path, source offsets, block types, parser version, chunker version, and a
canonical content hash. Tests assert deterministic output, size bounds, overlap,
Unicode handling, empty input behavior, and structural boundary preservation.

### 4. Chunk storage and pgvector schema

Add tenant-owned `chunks` with UUID identity, document identity, ordered
`chunk_index`, normalized `content`, provenance fields, non-empty `allowed_roles`,
`embedding Vector(384)`, and a `content_tsv` value for Phase 4 keyword search.
The schema uses a unique `(tenant_id, document_id, chunk_index)` constraint and
tenant-leading indexes. Add a GIN index for `allowed_roles`, a GIN index for
`content_tsv`, and an HNSW index using `vector_cosine_ops` with the architecture's
MVP parameters (`m=16`, `ef_construction=64`).

Authorization metadata is explicit SQL data, never only JSON or embedding input.
Chunk reads include `tenant_id = principal.tenant_id` and ACL overlap in the same
query before any rows are returned. Owners and admins do not bypass chunk ACLs.
Migration tests inspect columns, constraints, index operator classes, and the
absence of cross-tenant foreign-key mismatches.

### 5. Atomic attempt finalization

Parsing and embedding happen outside the final database transaction. Once all
chunks are prepared, one transaction deletes the document's prior chunks, inserts
the complete new set, records provenance, marks the job and document `ready`, and
commits. The previous chunks remain until this transaction commits, so a failed
reindex cannot expose a partial replacement. A failed attempt marks the document
`failed` with a sanitized error and leaves no newly inserted partial chunks.

The document is searchable by future retrieval only when its status is `ready`;
Phase 3 does not add a search endpoint. Chunk inspection returns only ACL-visible
chunks and reports an empty result for a visible document that is not ready.
Atomicity and failure injection are verified with committed PostgreSQL tests.

### 6. Embedding runtime and provenance

The embedding profile is deployment-controlled and allowlisted: fastembed
`intfloat/multilingual-e5-small`, pinned revision
`614241f622f53c4eeff9890bdc4f31cfecc418b3`, dimension `384`, cosine distance,
and `passage: ` input prefix. The model is loaded once per worker process through
the shared model runtime and never instantiated per job.

The embedding input is deterministic:

```text
passage: Title: <document title>
Section: <heading path>

<normalized chunk content>
```

The stored chunk does not include tenant IDs, ACL labels, storage keys, content
hashes, worker details, or arbitrary user metadata in the embedding input. The
chunk stores model name, revision, dimension, prefix, embedding token count, and
embedding-input hash so an operator can verify reproducibility. Batch size and
model resource limits are configured and bounded. Fake embeddings cover unit and
integration tests; one explicitly marked real-model smoke test is optional when
the model cache is available.

### 7. API, authorization, and audit

Add retry and reindex mutations with CSRF protection, status-aware validation,
bounded input, and `202` responses containing the active document/job state. Add a
cursor-paginated chunk endpoint. Document detail exposes safe failure code/message,
attempt count, ready timestamp, and processing provenance without stack traces,
filesystem paths, or raw document bytes.

Owners and admins may operate any document in their tenant; editors may retry or
reindex only documents visible through ACL; viewers are denied. Chunk inspection
always applies tenant and ACL overlap in SQL, including for owners/admins. Hidden
resources return `404`, while visible non-ready documents return an empty chunk
list. Every mutation, processing failure, retry, reindex, and denied access emits
sanitized audit data without document content or secrets.

Endpoint, RBAC, two-tenant, ACL, error-envelope, audit, and redaction tests verify
these rules.

### 8. Frontend behavior

The existing Documents feature uses generated hooks and types only. It polls
visible queued/processing documents with bounded refresh behavior, shows safe
failure details, and offers retry/reindex actions based on status and role. A
Sheet-based chunk inspector presents content as text plus page range, heading path,
token counts, parser/chunker versions, ACL labels, and embedding provenance.

Loading, empty, error, forbidden, not-found, expired-session, and mutation-pending
states are explicit. Existing status badges remain the semantic representation of
pipeline state. Co-located Testing Library tests mock generated hooks and cover
each non-happy state.

## Risks / Trade-offs

- **Parser behavior differs by format** → Use one block contract, format fixtures,
  parser versions, and deterministic failure tests.
- **Large documents consume memory during embedding** → Bound extracted text,
  chunk count, batch size, parser time, and worker concurrency.
- **Stale workers can race with reclaimed jobs** → Use lease tokens, conditional
  finalization, and lease renewal tests.
- **Filesystem/database work is not one transaction** → Read only committed raw
  objects, keep the Phase 2 storage contract, and fail safely without committing
  document readiness.
- **Selective ACL filters can reduce future retrieval recall** → Keep ACL labels
  denormalized on chunks and verify future query plans before retrieval launch.
- **Repeated provenance fields increase storage** → Store only bounded, explicit
  fields required for citation, debugging, authorization, and reproducibility.
- **Model revision changes invalidate vectors** → Reject unallowlisted profiles,
  record provenance, and require full reindex for profile changes.

## Migration Plan

1. Add the contract and regenerate clients before exposing new endpoints.
2. Add model/configuration changes and a timestamped migration for chunks, vector
   indexes, provenance fields, and lease fencing.
3. Run upgrade from an empty disposable database, `alembic check`, downgrade, and
   upgrade again; inspect HNSW and GIN definitions.
4. Deploy the migration before starting workers. Existing Phase 2 queued jobs are
   eligible for processing after the worker is deployed.
5. Start workers with the pinned embedding profile and bounded concurrency.
6. Roll back application code only while the migration remains compatible; use a
   forward fix for processed data. Downgrade is disposable-environment only because
   it removes chunks and ingestion provenance.

## Open Questions

None. Phase 3 embeds document title and heading context by default and excludes
arbitrary user metadata, ACL data, and operational metadata from embedding input.
