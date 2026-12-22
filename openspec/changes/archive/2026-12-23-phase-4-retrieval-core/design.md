# Design

## Context

Phase 3 already stores fixed 384-dimensional chunk embeddings, generated
`content_tsv` values, copied ACL labels, document readiness state, and the HNSW,
GIN, ACL, and tenant-leading indexes. The existing chunk service demonstrates the
required SQL tenant/ACL predicates and the application currently has an empty API
lifespan for future model startup wiring.

The search contract must be added before generated clients are changed. The
contract declares both session and bearer API-key security for forward
compatibility, while Phase 4 activates session authorization and Phase 5 supplies
the API-key verifier and lifecycle without changing the search operation.

## Goals / Non-Goals

**Goals:**

- Provide deterministic, bounded vector, keyword, and hybrid retrieval over ready
  chunks.
- Make tenant, ACL, document-state, and collection predicates part of every SQL
  candidate query.
- Return content and citations only from rows admitted by those predicates.
- Keep reranking optional and preserve useful RRF results when reranking fails.
- Give the frontend a generated, typed Retrieval Playground surface.
- Make query plans and latency limits verifiable on PostgreSQL with pgvector.

**Non-Goals:**

- Implement API-key issuance, hashing, revocation, expiry, or bearer verification.
- Add MCP tools or any answer-generation/orchestration layer.
- Add tables, columns, or a second embedding model for retrieval.

## Decisions

### 1. One shared retrieval service

The REST adapter will validate generated request models and resolve the active
principal, then call a framework-independent retrieval service. The service owns
query embedding, SQL candidate construction, fusion, optional reranking, and safe
result mapping. This keeps the future MCP adapter on the same authorization and
ranking path rather than duplicating search logic.

An alternative was to implement vector and keyword logic in the route handler.
That was rejected because it would make authorization parity and the future MCP
integration harder to verify.

### 2. SQL pre-filtering before ranking

Both candidate queries will join `chunks` to `documents` on the tenant-paired
document identity and include, before ordering or limiting:

- `chunks.tenant_id = principal.tenant_id`;
- `chunks.allowed_roles && principal.acl_roles`;
- `documents.tenant_id = principal.tenant_id`;
- `documents.allowed_roles && principal.acl_roles`;
- `documents.status = 'ready'`; and
- an optional tenant-scoped collection predicate.

The vector query will order by cosine distance against the query vector and the
keyword query will rank `content_tsv` against a parameterized `websearch_to_tsquery`
using the `simple` configuration. No Python post-filtering is permitted. Tests
will inspect query behavior with disallowed rows and two tenants; PostgreSQL
integration verification will use `EXPLAIN ANALYZE` for vector, keyword, and
selective ACL cases.

An alternative was to fetch a broad candidate set and filter permissions after
ranking. It was rejected because it violates the repository security invariant and
can leak both content and ranking signals.

### 3. Fixed candidate pools, normalized scores, and RRF

The implementation will use the architecture's bounded defaults: vector pool 50,
keyword pool 50, RRF constant 60, rerank pool 30, default `top_k` 8, maximum
`top_k` 50, and at most 20 unique collection identifiers. The request query is
capped at 2,000 characters. Vector scores are cosine similarity normalized to
`[0, 1]` as `clamp(1 - cosine_distance, 0, 1)`. Keyword scores are normalized
`ts_rank_cd` values within the keyword pool, with zero when no keyword candidate
exists. RRF is `sum(1 / (60 + source_rank))` across available sources.

Without reranking, `final_score` is `rrf_score`. With reranking, the raw
cross-encoder output is sigmoid-normalized to `rerank_score` in `[0, 1]` and
`final_score` is `rerank_score`; raw model outputs are never serialized. Ties
are resolved by final score descending, RRF score descending, document ID
ascending, chunk index ascending, and chunk ID ascending.

When reranking succeeds, the response is capped at the rerank pool depth of 30 so
every returned result has a rerank score. The requested `top_k` remains the upper
bound for no-rerank and safe RRF-fallback responses.

The response will contain the stable citation format
`document:{document_id}#chunk:{chunk_index}`, plus document title, document and
collection identity, chunk index, page range, content, bounded `allowed_roles`,
final score, vector score when present, keyword score when present, RRF score,
and rerank score when applied.

An alternative was to return only document metadata and require a second chunk
request. It was rejected because the Retrieval Playground and downstream RAG
clients need authorized content in the retrieval response, and the same SQL
predicate protects that content.

### 4. Optional cross-encoder with explicit fallback

The request includes a boolean rerank option defaulting to disabled. When enabled,
the service scores only the bounded top rerank pool using a process-local,
startup-loaded `TextCrossEncoder` runtime. The approved profile is
`BAAI/bge-reranker-v2-m3-int8`, pinned to revision
`6f5ff65298512715a1e669753bc754d2bc8f367b` from
`onnx-community/bge-reranker-v2-m3-ONNX`. The verified local artifact directory
is `.data/models/bge-reranker-v2-m3-int8/` and its checksum manifest is
`.data/models/bge-reranker-v2-m3-int8/manifest.json`.

When reranking is enabled but the optional runtime is unavailable, or when a
request-time inference fails, the service logs only a sanitized error code and
returns the already-computed RRF results with `rerank_applied` false. It never
returns a model exception, path, or secret. Invalid profile settings or checksum
mismatches remain startup failures. Replacing the model requires a new immutable
revision, verified artifacts, process restart, and ranking regression checks;
the search contract does not change.

Invalid configured model profiles remain startup failures. A missing optional
runtime or a per-request inference failure is handled as the approved RRF
fallback, so basic search remains available.

An alternative was to make reranking mandatory or fail the entire request. It was
rejected because the MVP explicitly supports a faster no-rerank path and the user
approved graceful fallback.

### 5. Forward-compatible authentication declaration

The OpenAPI operation will declare both `sessionCookie` and `bearerApiKey`
security alternatives. Phase 4's route uses the existing session principal path;
the bearer declaration is a contract promise for Phase 5 and will not introduce a
new API-key storage or verification implementation in this change. The shared
service accepts the existing principal shape so the Phase 5 bearer verifier can
call it without changing retrieval behavior.

This boundary is documented in the contract examples and tests. A Phase 4 client
using a bearer key will not become authorized until Phase 5 is implemented; the
contract and generated client types remain stable across that transition.

### 6. Search abuse and cache controls

Authenticated search requests are limited to 30 requests per principal in a
shared fixed 60-second window. The limiter key includes the principal and tenant,
returns `429` with `Retry-After`, and runs before embedding or database retrieval.
Search responses and errors set `Cache-Control: no-store` because result content
is tenant-sensitive.

### 7. No schema migration

There is **No DB/pgvector impact**: no new tables, columns, constraints, or index
types are planned. The expected queries use the existing HNSW index with
`vector_cosine_ops`, the existing GIN index on `content_tsv`, the GIN ACL array
index, and tenant-leading document/chunk indexes.

Migration work is limited to inspection and verification. If an existing index
definition is missing or incorrect, the implementation must stop and update the
plan before creating a migration; it must not silently add duplicate indexes.

### 8. Frontend Playground

The page will live under `frontend/src/features/playground/` and use only the
generated search hook and types from `@/api/generated`. Query controls will use
the existing base-nova primitives where possible, with `react-hook-form` and
`zod` for bounded input validation. Results will render chunk content as escaped
text, show document/page/chunk citations, ACL role tags, and mono-spaced score
values with the existing relevance color thresholds.

Loading uses skeletons, no matches provides a clear empty state, and failures
provide an alert with retry. The page also handles forbidden, expired-session,
slow/loading, and rerank-fallback states without storing query content or secrets
in browser storage or logs.

## RBAC / Security

**Assets:** document content, chunk content, embeddings, ACL labels, tenant
identifiers, and search result metadata.

**Trust boundaries:** browser-to-REST session boundary, future API-key-to-REST
boundary, and REST service-to-PostgreSQL/model boundaries. The frontend is not an
authorization boundary.

**Allowed:** authenticated session principals may search content admitted by their
tenant and ACL roles. The future `read` API-key principal may use the same search
service after Phase 5 bearer verification is available.

**Denied:** unauthenticated callers, principals without read authorization,
cross-tenant rows, ACL-mismatched rows, non-ready documents, invalid or oversized
requests, and owner/admin requests that lack the document ACL label.

**Controls:** parameterized SQL, tenant and ACL predicates in both candidate
queries, ready-state filtering before ranking, bounded query/pool/top-k/rerank
work, per-principal rate limiting, `no-store` responses, generic errors, request
IDs, no embedding serialization, and sanitized runtime fallback logging. Security
verification uses two-tenant integration tests, ACL mismatch tests, owner/admin
no-bypass tests, SQL query assertions, rate-limit tests, cache-header tests, and
selective-filter `EXPLAIN ANALYZE`.

## Risks / Trade-offs

- **Selective ACL filters can under-fill filtered HNSW results** → Verify plans,
  use bounded candidate pools, and test selective ACL labels against real
  PostgreSQL/pgvector.
- **RRF score scales differ from reranker scores** → Keep component scores named
  and bounded, normalize reranker output with sigmoid, define final-score
  semantics in the contract, and test ordering independently for rerank on/off.
- **Reranking increases latency and memory use** → Cap rerank depth, default it
  off, load the model once per process, and measure both latency modes.
- **Returning content increases response sensitivity and size** → Serialize only
  SQL-authorized rows, cap result count/query size, render content as text, and
  never log result content.
- **Bearer security is declared before its verifier exists** → Document the
  Phase 4/Phase 5 activation boundary and add contract parity tests so the
  operation security declaration cannot drift.
- **Generated client drift** → Run `make generate`, verify generated imports and
  TypeScript types, and reject hand edits to generated files.

## Compatibility / Observability

- The additive `POST /v1/search` operation does not change existing endpoints or
  document/chunk schemas.
- Standard error envelopes, `X-Request-ID`, no-store behavior for tenant content,
  and redacted access logs remain in force.
- Search logs include route, request ID, status, latency, result count, and safe
  rerank-applied state, never query text, chunk content, vectors, or credentials.
- The contract tests verify operation security alternatives, bounds, examples,
  response fields, and error responses.

## Migration Plan

1. Add the OpenAPI search operation and schemas, then run `make generate`.
2. Verify existing chunk/vector/keyword/ACL indexes and query plans on a
   disposable PostgreSQL/pgvector database; create no migration unless a real
   schema gap is found and the plan is approved.
3. Add the shared retrieval service, session-backed REST endpoint, and optional
   model lifespan wiring with unit and integration tests.
4. Add and test the generated-hook Retrieval Playground.
5. Run contract, lint, backend/frontend tests, build, migration checks, and
   performance checks for both rerank modes.

Rollback is application-code rollback only when no migration is created. If a
future index correction becomes necessary, deploy the compatible migration before
the code and use a forward fix for production data; disposable downgrade testing
remains required.

## Open Questions

None. API-key lifecycle and bearer verification are intentionally deferred to
Phase 5 without changing the Phase 4 search contract.

## Decisions Requiring User Approval

None. Optional reranking, RRF fallback, authorized content responses, and the
forward-compatible API-key security declaration are approved.
