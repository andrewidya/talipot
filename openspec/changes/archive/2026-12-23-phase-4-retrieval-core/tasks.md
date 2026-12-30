# Tasks

## 1. Contract

- [x] 1.1 Add `POST /v1/search` to `contracts/openapi.yaml` with session and bearer API-key security alternatives, query length 1-2,000, at most 20 unique collection IDs, default/max `top_k` 8/50, rerank disabled by default, result content/citation/allowed-role/normalized-score schemas, `503` and `429` errors, `Cache-Control: no-store`, examples, and standard errors; extend `backend/tests/test_contract.py` for operation IDs, security declarations, bounds, response fields, score semantics, cache headers, and excluded embedding fields; verify with `cd backend && uv run pytest tests/test_contract.py -q`.
- [x] 1.2 Run `make generate` and verify the generated Pydantic models expose the search request/response and the generated TypeScript client exposes the search hook/types without hand edits; verify with a clean generated diff and `cd frontend && npm run typecheck`.

## 2. Database / Alembic

- [x] 2.1 Add PostgreSQL retrieval schema and query-plan tests that verify the existing `Vector(384)` HNSW `vector_cosine_ops`, `content_tsv` GIN, ACL overlap GIN, and tenant-leading indexes support the planned candidate queries without adding duplicate indexes; verify with `cd backend && uv run pytest tests/test_schema.py tests/test_retrieval_security.py -q` against disposable PostgreSQL/pgvector and recorded `EXPLAIN ANALYZE` output.
- [x] 2.2 Verify that the retrieval change requires no new table, column, or migration and that the current migration chain remains clean; verify with `cd backend && uv run alembic check` and disposable `upgrade head`, `downgrade base`, `upgrade head` evidence.

## 3. Backend

- [x] 3.1 Implement query embedding through the approved fixed embedding runtime with the `query: ` prefix, bounded input, and safe dependency failures; add unit tests for prefix discipline, dimensions, input limits, and sanitized failures in `backend/tests/test_retrieval.py`; verify with `cd backend && uv run pytest tests/test_retrieval.py -q`.
- [x] 3.2 Implement tenant-, ACL-, ready-state-, and collection-prefiltered vector and keyword candidate queries with parameterized SQL and no post-fetch authorization filtering; add two-tenant, ACL mismatch, owner/admin no-bypass, non-ready, and collection-isolation tests in `backend/tests/test_retrieval_security.py`; verify with `cd backend && uv run pytest tests/test_retrieval_security.py -q` against PostgreSQL/pgvector.
- [x] 3.3 Implement bounded vector/keyword candidate pools, normalized component scores, RRF fusion with constant 60, deterministic tie-breaking, stable chunk citations, allowed-role mapping, and top-k validation; add deterministic vector-only, keyword-only, hybrid, empty, ordering, score, citation, and bound tests in `backend/tests/test_retrieval.py`; verify with `cd backend && uv run pytest tests/test_retrieval.py -q`.
- [x] 3.4 Add optional process-local `TextCrossEncoder` loading for `BAAI/bge-reranker-v2-m3-int8` at pinned revision `6f5ff65298512715a1e669753bc754d2bc8f367b`, verify artifacts under `.data/models/bge-reranker-v2-m3-int8/` against `manifest.json`, and apply sigmoid-normalized reranking with a bounded pool, `rerank_applied` response state, sanitized runtime failure logging, and RRF fallback; add rerank-disabled, success, unavailable, invalid-profile, checksum, and failure tests in `backend/tests/test_retrieval.py`; verify with `cd backend && uv run pytest tests/test_retrieval.py -q`.
- [x] 3.5 Add the framework adapter for `POST /v1/search`, session authorization, generated request validation, standard `503 service_unavailable` mapping, request IDs, `Cache-Control: no-store`, and a 30-per-60-second per-principal-and-tenant rate limiter that runs before embedding; preserve the forward-compatible bearer security declaration; add endpoint authentication, validation, error, redaction, cache-header, and rate-limit tests in `backend/tests/test_search_api.py`; verify with `cd backend && uv run pytest tests/test_search_api.py -q`.

## 4. Frontend

- [x] 4.1 Add `frontend/src/features/playground/` with generated search hooks/types, a `react-hook-form`/`zod` query form, collection filter, top-k control, rerank toggle, session-expiry handling, and loading/empty/error/forbidden/slow states; add co-located Testing Library tests using mocked generated hooks; verify with `cd frontend && npm run test -- src/features/playground`.
- [x] 4.2 Add retrieval result cards under `frontend/src/features/playground/` or `frontend/src/components/rag/` that render content as text, document title, page/chunk citation, ACL tags, and mono-spaced relevance/component scores with rerank fallback indication; extend tests for populated, empty, and fallback results; verify with `cd frontend && npm run test -- src/features/playground`.
- [x] 4.3 Add the `/playground` route and sidebar/mobile navigation entry using existing base-nova primitives and generated client types only; verify route rendering, keyboard-accessible controls, and frontend production output with `cd frontend && npm run lint && npm run typecheck && npm run build`.

## 5. Verification

- [x] 5.1 Run `make generate` and `npx @redocly/cli lint contracts/openapi.yaml`; record contract lint, generated backend import, generated hook, security declaration, and frontend typecheck evidence.
- [x] 5.2 Run `make lint` and `make test`; record backend retrieval/authz/error coverage and frontend Playground state coverage.
- [x] 5.3 Run `cd backend && uv run alembic check`, disposable `upgrade head`, `downgrade base`, `upgrade head`, and retrieval `EXPLAIN ANALYZE`; record HNSW, GIN, ACL, tenant, and no-migration evidence.
- [x] 5.4 Run `cd frontend && npm run lint && npm run typecheck && npm run test && npm run build`; record the production Playground build result.
- [x] 5.5 Run `cd backend && uv run pip-audit`, `cd frontend && npm audit --audit-level=high`, and `gitleaks detect --no-banner`; record tool availability, findings, and remediation.
- [x] 5.6 Review the complete diff against the retrieval exit criteria, confirm generated files were produced only by `make generate`, confirm no query text/content/credentials are logged, and record any environment gaps before requesting review.

## Workflow follow-up

- Archive the change after implementation review and all available verification gates pass.
- Integrate `feature/retrieval-core` into `develop` through the repository workflow.
- Remove the dedicated worktree and local feature branch after integration.
