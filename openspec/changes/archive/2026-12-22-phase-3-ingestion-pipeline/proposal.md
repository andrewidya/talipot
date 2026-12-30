# Proposal

## Why

Phase 2 accepts documents but leaves every job queued, so uploaded knowledge is
not searchable and failures cannot be diagnosed or recovered. Phase 3 adds the
durable worker pipeline needed to turn private source files into deterministic,
ACL-safe chunks and fixed-dimension embeddings.

## What Changes

Change types: **Added** and **Modified**. Nothing is removed.

- Add a PostgreSQL-backed worker queue with `SKIP LOCKED`, lease fencing, stale
  job reclaim, retry/backoff, and bounded attempts.
- Add document adapters for PDF, DOCX, Markdown, HTML, and plain text, with
  normalization, page provenance, parser versions, and deterministic failure
  classification.
- Add document-aware block extraction followed by token-aware recursive chunking.
  Preserve headings, tables, lists, code blocks, page ranges, source offsets,
  chunker versions, and token accounting.
- Add the `chunks` table with ACL labels, `Vector(384)` embeddings, PostgreSQL
  keyword vectors, and tenant/ACL/vector indexes.
- Load the pinned `multilingual-e5-small` embedding profile once per worker
  process, use the `passage: ` prefix, batch embeddings, and record provenance.
- Add retry, reindex, failure-detail, and chunk-inspection API behavior while
  preserving tenant and SQL-level ACL filtering.
- Add document status polling, failure details, retry/reindex controls, and a
  chunk inspector to the Documents frontend.
- Add parser, chunker, worker, migration, authorization, contract, frontend, and
  failure-path tests.

## In Scope

- Processing the existing `queued` document jobs into `ready` or `failed`.
- The persisted states `queued`, `processing`, `ready`, and `failed`.
- Manual retry for failed jobs and reindex for ready or failed documents.
- Atomic replacement of a document's chunks per successful processing attempt.
- Document-aware and token-aware chunking with collection size and overlap.
- Provenance metadata required for citation, debugging, and embedding reproducibility.
- SQL tenant and ACL filtering for chunk reads and all future retrieval paths.

## Out of Scope

- Hybrid search, ranking, RRF, query embeddings, or cross-encoder reranking.
- Chat, answer generation, LLM orchestration, and semantic/LLM-based chunking.
- Document deletion, post-upload ACL mutation, URL ingestion, malware scanning,
  archive expansion, and custom parser plugins.
- API keys, MCP, webhooks, real-time notifications, and cloud storage adapters.
- Embedding model selection by users or collections.

## Capabilities

### New Capabilities

- `knowledge/ingestion`: asynchronous job claiming, parsing, chunking, embedding,
  transitions, retries, reindexing, and failure behavior.
- `knowledge/chunks`: tenant/ACL-scoped chunk storage, provenance, inspection,
  and fixed-dimension embedding metadata.

### Modified Capabilities

- `knowledge/documents`: document lifecycle now reaches `processing`, `ready`, or
  `failed`, exposes safe processing metadata, and supports retry/reindex/chunk reads.
- `audit/event-log`: add ingestion processing, failure, retry, reindex, and denied
  chunk-access events without storing document content or secrets.

## Impact

### Contract

- `contracts/openapi.yaml` — document failure/progress fields, retry/reindex paths,
  chunk list/detail schemas, pagination, security, and error responses.
- `backend/app/schemas/generated/models.py` — regenerated only by `make generate`.
- `frontend/src/api/generated/index.ts` — regenerated only by `make generate`.

### Database / Migration

- `backend/app/models/document.py`, `ingestion_job.py`, and new `chunk.py`.
- `backend/app/models/__init__.py` and tenant/document relationships.
- `backend/alembic/versions/YYYYMMDD_HHMM_<revision>_phase3_ingestion_pipeline.py`.
- `backend/app/core/config.py` and `.env.example` for worker, parser, and model limits.

### Backend

- `backend/app/core/ml_models.py`, `backend/app/workers/`, and worker entrypoint.
- `backend/app/services/parsers.py`, `normalization.py`, `chunking.py`,
  `embeddings.py`, and `ingestion.py`.
- `backend/app/api/v1/documents.py`, `router.py`, and shared error/audit handling.
- `backend/pyproject.toml`, `Makefile`, and parser/model dependency lockfiles.

### Frontend

- `frontend/src/features/documents/` for status polling, failure actions, and chunks.
- `frontend/src/components/rag/` for chunk/provenance presentation.
- `frontend/src/components/ui/` only when a required base-nova primitive is missing.

### Tests

- `backend/tests/test_parsers.py`, `test_normalization.py`, `test_chunking.py`,
  `test_embeddings.py`, `test_worker_queue.py`, `test_ingestion.py`,
  `test_chunks.py`, `test_ingestion_api.py`, `test_ingestion_security.py`,
  `test_schema.py`, `test_contract.py`, and `test_audit.py`.
- `frontend/src/features/documents/*.test.tsx` and
  `frontend/src/components/rag/*.test.tsx` for status, failure, retry, reindex,
  chunk inspection, loading, empty, error, and permission states.
