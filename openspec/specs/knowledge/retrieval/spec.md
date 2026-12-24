# Retrieval Specification

## Purpose

Provides bounded, tenant-scoped hybrid retrieval over ready document chunks,
returning ranked content and citations without bypassing ACL authorization.

## Requirements

### Requirement: The search contract supports authorized principals

The system SHALL expose `POST /v1/search` with session and bearer API-key security
declarations and bounded query, collection, top-k, and rerank inputs. Both session
and effective-read API-key authorization SHALL resolve tenant and ACL context before
retrieval.

#### Scenario: Valid search request
- **WHEN** an authenticated principal submits a non-empty query with valid filters
- **THEN** the system returns a search response containing zero or more ranked results

#### Scenario: Query exceeds the limit
- **WHEN** a request contains a query longer than the documented maximum
- **THEN** the system returns a validation error and performs no retrieval

#### Scenario: Unauthenticated request
- **WHEN** a client submits a search without a valid session or read authorization
- **THEN** the system returns `401` without returning search results

### Requirement: Retrieval is tenant and ACL pre-filtered

Every vector and keyword candidate query MUST apply the principal tenant, ACL

#### Scenario: ACL mismatch is excluded
- **WHEN** a chunk has no allowed-role overlap with the principal
- **THEN** the chunk is absent from all candidate pools and response results

#### Scenario: Owner lacks content ACL
- **WHEN** an owner or admin searches for a chunk outside its ACL labels
- **THEN** the chunk content is not returned despite metadata authority

#### Scenario: Cross-tenant chunk is excluded
- **WHEN** a chunk belongs to a different tenant than the authenticated principal
- **THEN** the chunk is absent from candidate pools and response results

#### Scenario: Non-ready document is excluded
- **WHEN** a chunk belongs to a queued, processing, or failed document
- **THEN** the chunk is not searchable and no partial content is returned

### Requirement: Collection filtering is enforced during retrieval

When collection identifiers are supplied, retrieval SHALL restrict both vector and
keyword candidates to those collections in the principal's tenant. The filter
MUST contain no more than 20 unique identifiers.

#### Scenario: Search is limited to selected collections
- **WHEN** a principal submits a search with one or more collection identifiers
- **THEN** results contain chunks only from the selected collections

#### Scenario: Unknown or cross-tenant collection is supplied
- **WHEN** a search contains a collection identifier that is not available in the
  principal's tenant
- **THEN** the request returns `404` without exposing collection data or running
  embedding or retrieval work

### Requirement: Search combines vector and keyword candidates

The system SHALL embed the query with the approved `query: ` prefix, obtain
bounded vector and keyword candidate pools, and fuse their ranks with Reciprocal
Rank Fusion using constant 60. Vector scores SHALL be normalized to `[0, 1]` as
`clamp(1 - cosine_distance, 0, 1)`, keyword scores SHALL be normalized within the
keyword pool, and RRF SHALL be `sum(1 / (60 + source_rank))`.

#### Scenario: Hybrid candidates are available
- **WHEN** a query produces vector and keyword candidates
- **THEN** the response ranks the fused candidates using both candidate rankings

#### Scenario: Only one candidate source matches
- **WHEN** a query produces candidates from only vector or keyword search
- **THEN** the system returns the matching candidates without failing the search

#### Scenario: No candidate matches
- **WHEN** neither candidate source finds an authorized chunk
- **THEN** the system returns an empty result list and no protected content

### Requirement: Query embedding uses the verified profile

The query embedding runtime SHALL use the same verified `multilingual-e5-small`
profile and dimension `384` as ingestion.

#### Scenario: Query embedding uses the verified profile

- **WHEN** a search request creates a query vector
- **THEN** the runtime uses the verified `multilingual-e5-small` artifact with dimension `384` and the `query: ` prefix

### Requirement: Top-k and candidate work are bounded

The system SHALL enforce default `top_k` 8, maximum `top_k` 50, vector and
keyword candidate pools of 50, rerank depth of 30, query length of 2,000
characters, and collection filter size of 20 for every request.

#### Scenario: Default top-k is applied
- **WHEN** a valid search omits `top_k`
- **THEN** the response contains no more than the documented default number of results

#### Scenario: Top-k exceeds the maximum
- **WHEN** a request supplies a `top_k` above the documented maximum
- **THEN** the system returns a validation error before expensive retrieval work

### Requirement: Reranking is optional and falls back safely

The system SHALL run cross-encoder reranking only when requested and available. If
runtime reranking fails, it MUST return the RRF ordering and indicate that reranking
was not applied without exposing model or internal failure details.

#### Scenario: Reranking is disabled
- **WHEN** a search omits or disables the rerank option
- **THEN** results use RRF ordering and report that reranking was not applied

#### Scenario: Reranking succeeds
- **WHEN** a search requests reranking and the reranker completes successfully
- **THEN** results use the reranked ordering, include rerank component scores, and
  contain no more than 30 results

#### Scenario: Reranking fails at runtime
- **WHEN** a requested reranking operation fails after retrieval has produced candidates
- **THEN** the system returns safe RRF results, marks reranking as not applied, and
  records no model exception in the response

### Requirement: Reranking uses the approved immutable profile

The reranker SHALL use `BAAI/bge-reranker-v2-m3-int8` at immutable revision
`6f5ff65298512715a1e669753bc754d2bc8f367b`, with verified local artifacts and a
checksum manifest.

#### Scenario: Reranker profile is loaded
- **WHEN** the application starts with reranking enabled
- **THEN** it verifies the artifact directory
  `.data/models/bge-reranker-v2-m3-int8/` against
  `.data/models/bge-reranker-v2-m3-int8/manifest.json` before loading the model

### Requirement: Results include authorized content and citations

Each result SHALL include only SQL-authorized chunk content and shall identify its
document, collection, chunk position, page range when available, citation, bounded
ACL labels, final score, and component scores. The citation format SHALL be
`document:{document_id}#chunk:{chunk_index}`. Without reranking, `final_score`
SHALL equal `rrf_score`; with reranking, `final_score` SHALL equal the sigmoid-
normalized `rerank_score`.

#### Scenario: Result contains citation data
- **WHEN** an authorized chunk is returned
- **THEN** the result includes document title, document identifier, chunk index, page range, and a stable citation that resolves to that chunk

#### Scenario: Result contains score components
- **WHEN** a result is returned from vector, keyword, or hybrid retrieval
- **THEN** the result exposes bounded final and component scores without exposing embeddings

#### Scenario: Result content is ACL-authorized
- **WHEN** a result is serialized
- **THEN** its content is present only because the tenant and ACL predicates matched in SQL

### Requirement: Search errors are stable and non-sensitive

The search endpoint SHALL use the standard error envelope and MUST NOT expose SQL,
stack traces, model paths, credentials, document content from excluded chunks, or
other internal failure details.

#### Scenario: Retrieval dependency fails
- **WHEN** query embedding or database retrieval cannot complete
- **THEN** the system returns `503` with code `service_unavailable`, a request
  identifier, and no protected data

#### Scenario: Invalid collection filter
- **WHEN** collection filtering fails validation
- **THEN** the system returns a validation error with field-level details and performs no retrieval

### Requirement: Search work is rate-limited and non-cacheable

Authenticated principals SHALL be limited to 30 search requests per fixed 60-second
window. The limit key SHALL include both principal and tenant, and an exceeded
request SHALL return `429` with `Retry-After` before embedding or database work.
Search responses and errors SHALL include `Cache-Control: no-store`.

#### Scenario: Search rate limit is exceeded
- **WHEN** a principal exceeds 30 search requests within 60 seconds
- **THEN** the system returns `429` with `Retry-After` and performs no retrieval

#### Scenario: Search response is not cacheable
- **WHEN** a search response or search error is returned
- **THEN** the response includes `Cache-Control: no-store`

### Requirement: API-key search preserves SQL tenant and ACL filtering

Search requests authenticated by API keys SHALL apply the key-derived tenant and
ACL predicates in SQL before vector or keyword ranking, with no post-fetch bypass.
The request SHALL not accept client-supplied tenant or ACL overrides.

#### Scenario: Key lacks content ACL

- **WHEN** an effective-read key searches for a chunk outside its ACL roles
- **THEN** the chunk is absent from candidate pools and response results

#### Scenario: Key searches another tenant

- **WHEN** an effective-read key searches with a collection identifier outside its tenant
- **THEN** the system returns the existing not-found behavior before retrieval work

#### Scenario: Search receives an authorization override

- **WHEN** a key includes a tenant or ACL override in the search request
- **THEN** the system returns a validation error and performs no retrieval

### Requirement: Search scope and rate limits apply to API keys

API-key search SHALL require the `read` scope and SHALL use the existing bounded
search limits plus per-key and per-tenant rate-limit identity.

#### Scenario: Ingest-only key searches

- **WHEN** an ingest-scoped key without an explicit read scope submits a search
- **THEN** the system treats the key's inherited read permission as authorized and applies ACL filtering

#### Scenario: API key exceeds search limit

- **WHEN** a key or its tenant exceeds the search request limit
- **THEN** the system returns `429` with `Retry-After` before embedding or database work
