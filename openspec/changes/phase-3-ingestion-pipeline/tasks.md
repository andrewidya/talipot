# Tasks

## 1. Contract

- [ ] 1.1 Extend `contracts/openapi.yaml` with safe document processing fields, retry/reindex operations, chunk list schemas, provenance fields, cursor pagination, CSRF/security declarations, and standard errors; extend `backend/tests/test_contract.py` for operation IDs, bounds, status codes, and ACL-sensitive response shapes.
- [ ] 1.2 Define and test the public `Chunk`, processing metadata, failure detail, retry, and reindex schemas in the OpenAPI contract; verify unknown fields, token/provenance bounds, and no storage-secret fields with `cd backend && uv run pytest tests/test_contract.py -q`.
- [x] 1.3 Run `make generate` and verify generated backend models import, generated frontend hooks/types expose retry, reindex, and chunks, and the generated diff is derived only from the contract.

## 2. Database / Alembic

- [ ] 2.1 Add SQLAlchemy models for chunks and processing provenance, lease fencing, failure timestamps, and relationships using `Mapped[...]`; extend `backend/tests/test_schema.py` for columns, constraints, foreign keys, tenant pairing, and fixed vector dimension.
- [ ] 2.2 Add bounded worker, parser, chunker, embedding, lease, retry, and model-profile settings to `backend/app/core/config.py` and `.env.example`; add configuration tests for defaults, invalid values, production rejection, and the pinned embedding profile.
- [ ] 2.3 Create the timestamped Phase 3 migration for chunk storage, `Vector(384)`, `content_tsv`, provenance fields, lease fencing, HNSW `vector_cosine_ops`, GIN indexes, ACL overlap indexes, and tenant-leading indexes; manually review all index definitions.
- [ ] 2.4 Verify the migration with `cd backend && uv run alembic upgrade head`, `cd backend && uv run alembic check`, disposable `downgrade base && upgrade head`, and schema tests covering chunk replacement constraints and the absence of mismatched tenant foreign keys.

## 3. Backend

- [ ] 3.1 Add the framework-independent block model and parser adapters for PDF, DOCX, Markdown, HTML, and plain text with normalization, page ranges, heading paths, block types, source offsets, parser versions, and bounded failure mapping; add `backend/tests/test_parsers.py` and verify supported fixtures plus malformed/resource-limited inputs.
- [ ] 3.2 Implement the deterministic hybrid chunker that packs document-aware blocks, recursively splits oversized blocks at token-safe boundaries, applies bounded overlap, and emits token/provenance/content-hash metadata; add `backend/tests/test_chunking.py` for structure, tables, lists, code, Unicode, page boundaries, limits, and repeated-run determinism.
- [ ] 3.3 Implement the singleton embedding runtime and batch embedder for the pinned E5 profile with `passage: ` context, model revision validation, dimension checks, input hashing, and resource bounds; add `backend/tests/test_embeddings.py` for prefix/context exclusion, batching, provenance, failure, and wrong-dimension behavior.
- [ ] 3.4 Implement PostgreSQL job claiming, lease renewal, stale reclaim, retry/backoff, maximum attempts, and conditional lease-fenced transitions in `backend/app/services/ingestion.py` and `backend/app/workers/`; add `backend/tests/test_worker_queue.py` for concurrent claims, stale workers, retries, and permanent failures.
- [ ] 3.5 Implement atomic ingestion orchestration that reads private storage, parses, chunks, embeds, replaces chunks in one final transaction, copies document ACL labels, and transitions document/job state only after complete success; add `backend/tests/test_ingestion.py` for every supported format, duplicate/reindex replacement, rollback, partial failure, and orphan-safe behavior.
- [ ] 3.6 Add framework-independent authorization and chunk query services with tenant and ACL predicates in SQL, bounded cursor pagination, ready-state filtering, safe provenance mapping, and no post-fetch permission filtering; add `backend/tests/test_chunks.py` and `test_ingestion_security.py` for cross-tenant, ACL mismatch, owner/admin no-bypass, empty, and failure paths.
- [ ] 3.7 Add retry, reindex, failure-detail, and chunk-list endpoints with CSRF, role policy, generic errors, request limits, audit events, and response mapping; extend `backend/tests/test_ingestion_api.py` and `test_audit.py` for `401`/`403`/`404`/`409`/`422`, state transitions, redaction, audit failures, and cross-tenant behavior.
- [ ] 3.8 Add the worker process entrypoint and lifecycle handling so models load before claims, shutdown stops new claims, and worker errors are sanitized; add a worker startup/readiness test and verify `cd backend && uv run python -m app.workers.main --help` exits without claiming jobs.

## 4. Frontend

- [ ] 4.1 Extend `frontend/src/features/documents/` with generated status polling, safe failure details, retry/reindex mutations, role/status action visibility, refresh behavior, and mutation/session error handling; extend document tests for queued, processing, failed, retry, reindex, loading, error, forbidden, and expired-session states.
- [ ] 4.2 Add the chunk inspector and provenance presentation under `frontend/src/features/documents/` and `frontend/src/components/rag/` using the existing `Sheet` and base-nova primitives; render chunk content as text with page, heading, token, parser, and embedding metadata and test empty, loading, error, ACL-hidden, and populated states.
- [ ] 4.3 Verify frontend contract consumption uses only generated hooks/types and complete `cd frontend && npm run lint && npm run typecheck && npm run test && npm run build` with no manual API interfaces or transport calls.

## 5. Verification

- [ ] 5.1 Run `make generate` and `npx @redocly/cli lint contracts/openapi.yaml`; record contract lint, generated import, generated hook, and client typecheck evidence.
- [ ] 5.2 Run `make lint` and `make test`; record backend parser/chunker/embedding/worker/security/audit coverage and frontend state coverage.
- [ ] 5.3 Run migration verification with `cd backend && uv run alembic check`, disposable `upgrade head`, `downgrade base`, `upgrade head`, and index/schema inspection; record HNSW, GIN, ACL, tenant, and vector-dimension evidence.
- [ ] 5.4 Run frontend production verification with `cd frontend && npm run build` and record the result.
- [ ] 5.5 Run dependency and secret scans with `cd backend && uv run pip-audit`, `cd frontend && npm audit --audit-level=high`, and `gitleaks detect --no-banner`; record availability, findings, and remediation.
- [ ] 5.6 Review the complete diff against the Phase 3 exit criteria, confirm no generated files were hand-edited, and record unresolved environment gaps before requesting review.

## Workflow follow-up

- Archive the change after implementation review and all available verification gates pass.
- Integrate `feature/ingestion-pipeline` into `develop` through the repository workflow.
- Remove the dedicated worktree and local feature branch after integration.
