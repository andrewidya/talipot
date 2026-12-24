# Spec Delta

## MODIFIED Requirements

### Requirement: The search contract supports authorized principals
The system SHALL expose `POST /v1/search` with session and bearer API-key security
declarations and bounded query, collection, top-k, and rerank inputs. Both session
and effective-read API-key authorization SHALL resolve tenant and ACL context before
retrieval.

#### Scenario: Valid search request
- **WHEN** an authenticated session or effective-read API key submits a non-empty query with valid filters
- **THEN** the system returns a search response containing zero or more ranked results

#### Scenario: Query exceeds the limit
- **WHEN** a request contains a query longer than the documented maximum
- **THEN** the system returns a validation error and performs no retrieval

#### Scenario: Unauthenticated request
- **WHEN** a client submits a search without a valid session or read authorization
- **THEN** the system returns `401` without returning search results

## ADDED Requirements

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
