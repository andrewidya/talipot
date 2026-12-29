# Talipot RAG MVP Roadmap

This roadmap is the implementation sequence for the MVP. It turns the product,
architecture, security, and testing requirements into an executable plan. The
latest completed work includes hard-delete document lifecycle integration.

## Current State

Phase 1, `phase-1-foundation-auth`, is complete:

- OpenAPI contract and generated backend/frontend clients.
- Workspace, memberships, invitations, roles, ACL labels, and audit events.
- Server-side sessions, CSRF protection, login rate limiting, and bootstrap.
- Frontend shell, login, invitation acceptance, members, dashboard, and design preview.
- PostgreSQL + pgvector development database and migration baseline.

Phase 2, `phase-2-content-foundation`, is complete and archived:

- Tenant-scoped collections and documents with chunking configuration, multipart
  upload, metadata, ACL assignment, and audit events.
- Upload safety, private local storage abstraction, SHA-256 deduplication, and
  configurable idempotency (24-hour default).
- Collections and Documents frontend pages with upload progress, duplicate, error,
  forbidden, and metadata states.
- OpenAPI contract updates, migrations, generated clients, and backend/frontend tests.

Phase 3, `phase-3-ingestion-pipeline`, is complete and archived:

- PostgreSQL worker queue with lease renewal, stale reclaim, fencing, retry/backoff,
  bounded concurrency, and maximum attempts.
- PDF, DOCX, Markdown, HTML, and plain-text parsing with normalization, bounded
  parser execution, structural/page provenance, and sanitized failures.
- Deterministic token-aware chunking, atomic chunk replacement, fixed-dimension
  embeddings, pinned artifact verification, and embedding provenance.
- Retry, reindex, failure-detail, cursor-paginated chunk inspection, SQL tenant/ACL
  enforcement, and bounded/redacted ingestion audit metadata.
- Documents frontend status polling, failure actions, provenance display, and
  cursor-based chunk inspection.
- Contract, migration, worker, parser, ingestion, authorization, audit, frontend,
  and failure-path coverage.

Primary references: `openspec/changes/archive/2026-12-16-phase-1-foundation-auth/`,
`openspec/changes/archive/2026-12-18-phase-2-content-foundation/`,
`docs/product.md`, `docs/architecture.md`, `docs/security.md`, and
`docs/rbac-matrix.md`.

Phase 3 is archived at
`openspec/changes/archive/2026-12-22-phase-3-ingestion-pipeline/`.
Active feature work starts from `develop` in a dedicated sibling worktree.

Phase 4, `phase-4-retrieval-core`, is complete and archived:

- Bounded tenant- and ACL-scoped hybrid retrieval over ready chunks using pgvector,
  PostgreSQL keyword search, normalized scores, and Reciprocal Rank Fusion.
- SQL pre-filtering for tenant, ACL overlap, collection scope, and document readiness
  before ranking or returning content.
- Optional pinned cross-encoder reranking with verified local artifacts and safe RRF
  fallback when the optional runtime is unavailable or inference fails.
- `POST /v1/search` with session authorization, bounded inputs, stable citations,
  component scores, generic errors, 30-per-60-second rate limiting, and no-store
  responses.
- Retrieval Playground with collection filtering, top-k and rerank controls, score
  presentation, citations, and loading, empty, error, forbidden, and slow states.

Phase 4 is archived at
`openspec/changes/archive/2026-12-23-phase-4-retrieval-core/`.

Phase 5, `phase-5-api-keys-mcp`, is complete and archived:

- Tenant-bound API keys with Argon2id-hashed secrets, one-time disclosure,
  `read`/`ingest` scopes, ACL bindings, expiry, revocation, last-used tracking,
  and per-key/per-tenant rate limits.
- Bearer API-key authentication for permitted REST reads and ingestion while
  preserving session-only management routes and CSRF protection for cookies.
- Streamable HTTP MCP at `/mcp` with exactly four tools and an environment-configured
  stdio proxy that connects to HTTP only.
- Shared REST/MCP authorization and service calls for retrieval, documents,
  collections, and text ingestion with stable errors, request IDs, no-store responses,
  audit events, and atomic ingestion commits.
- API Keys and MCP Connections frontend pages with generated API hooks, one-time
  secret handling, safe configuration snippets, and loading/error/forbidden states.

Phase 5 is archived at
`openspec/changes/archive/2026-12-24-phase-5-api-keys-mcp/`.

## Phase 7: MVP Hardening and Release

Status: Implementation complete and archived at
`openspec/changes/archive/2026-12-29-phase-7-mvp-hardening/`.

Phase 7 adds disposable PostgreSQL migration verification, two-tenant security
fixtures, failure injection, release-sized retrieval performance and plan
checks, scoped coverage thresholds, safe Playwright journeys, hardened
non-root images, CI/nightly release gates, and a time-bounded dependency
exception policy. The runbook is
`docs/release/phase-7-verification.md`.

The only approved dependency exception is the exact
`Pillow 13.0.0` / `CVE-2026-137940` finding, owned by Engineering Lead,
approved 2026-12-29, and reviewed by 2027-03-29. Raw scan output remains
visible and unrelated findings block release.

Verification summary:

- Backend: 346 tests passed and 1 model smoke test was skipped locally because it
  requires the real model artifact.
- Frontend: 84 tests passed; lint, typecheck, format, and production build passed.
- PostgreSQL migration and non-slow release suite passed against
  `pgvector/pgvector:pg16`.
- Backend and frontend production images built and passed non-root health checks.
- `npm audit` passed with zero findings. `pip-audit` reported only the approved
  Pillow exception; its raw output was validated.
- Gitleaks and Trivy were unavailable locally and remain release gaps.

## Gate 1: Policy and Baseline

Status: Complete. This gate was completed before content ingestion.

Gate 1 decisions are accepted and recorded in
`docs/adr/0001-gate-1-content-foundation-policy.md`.

- [x] Archive Phase 1 and create a clean Git baseline commit.
- [x] Choose and record the embedding model, dimension, version, and `passage:` / `query:` prefix rules.
- [x] Freeze the canonical ACL vocabulary: `acl_roles`, `allowed_roles`, and `acl_labels`.
- [x] Confirm that owners and admins do not bypass ACL filtering for document content.
- [x] Freeze the ingestion state machine: `queued`, `processing`, `ready`, and `failed`.
- [x] Define idempotency storage, replay behavior, payload mismatch behavior, and TTL.
- [x] Resolve single-workspace versus multi-tenant workspace switching.
- [x] Define development and production storage backends.
- [x] Record decisions as an ADR.

## Phase 2: Content Foundation

Status: Complete. Archived at
`openspec/changes/archive/2026-12-18-phase-2-content-foundation/`.

OpenSpec change: `phase-2-content-foundation`.

### Backend

- Add `collections`, `documents`, `ingestion_jobs`, and `idempotency_keys` models.
- Add collection CRUD and chunking configuration.
- Add multipart document upload and metadata endpoints.
- Add MIME sniffing, extension allowlist, 25 MB limit, and filename safety.
- Compute SHA-256 server-side and deduplicate by tenant, collection, and content hash.
- Add local filesystem storage abstraction with an S3-compatible production adapter boundary.
- Validate tenant, collection, principal role, and ACL labels before accepting uploads.
- Return `202` with document status `queued` for new ingestion jobs.
- Update `contracts/openapi.yaml`, migrations, generated clients, and audit events.

### Frontend

- Add Collections page and collection configuration form.
- Add Documents table and upload dialog.
- Add metadata detail view.
- Cover loading, empty, duplicate, error, forbidden, and upload-progress states.

### Exit Criteria

- Duplicate uploads do not create a second document or job.
- Document and job creation are atomic.
- Cross-tenant document access returns `404`.
- Raw files are inaccessible without authorization.
- Upload safety, idempotency, ACL, and tenant-isolation tests pass.

References: `docs/api-conventions.md` Uploads and Idempotency sections;
`docs/architecture.md` Data Model and Ingestion Pipeline sections.

Verification: 87 backend tests and 36 frontend tests passed; contract lint and
generation, Ruff, typecheck, production build, Alembic checks, and `npm audit`
passed. `pip-audit` and `gitleaks` were unavailable in the environment.

## Phase 3: Ingestion Pipeline

Status: Complete. Archived at
`openspec/changes/archive/2026-12-22-phase-3-ingestion-pipeline/`.

OpenSpec change: `phase-3-ingestion-pipeline`.

### Backend

- Add a PostgreSQL worker queue using `SKIP LOCKED`.
- Implement job claiming, stale-job reclaim, retry, backoff, and max attempts.
- Add parser adapters for PDF, DOCX, Markdown, HTML, and plain text.
- Normalize text and preserve page metadata where available.
- Implement token-aware recursive chunking with collection-level size and overlap.
- Add parser version and page range metadata to chunks.
- Load FastEmbed models once per worker process.
- Add embedding batches and the fixed-dimension vector migration.
- Add the `chunks` table, vector column, and required indexes.
- Implement `queued -> processing -> ready/failed` transitions.
- Implement manual retry and reindex transitions.

### Frontend

- Show document processing status and failure details.
- Add retry and reindex actions.
- Add chunk inspector with metadata, page range, token count, and ACL labels.

### Exit Criteria

- A document never becomes `ready` with partial chunks.
- Two workers cannot claim the same job.
- Parse and embedding failures follow the retry policy.
- Chunk writes are atomic per attempt.
- Every supported format has a happy-path and failure test.
- Stale jobs can be reclaimed safely.

References: `docs/architecture.md` Ingestion Pipeline section and
`docs/testing-strategy.md` Ingestion and Worker Tests section.

Verification: 163 backend tests and 50 frontend tests passed; contract generation,
OpenAPI lint, Ruff, typecheck, frontend format, production build, Alembic checks,
and `npm audit` passed. `pip-audit` and `gitleaks` were unavailable in the
environment. Three upstream Docling/Pydantic deprecation warnings remain.

## Phase 4: Retrieval Core

Status: Complete. Archived at
`openspec/changes/archive/2026-12-23-phase-4-retrieval-core/`.

OpenSpec change: `phase-4-retrieval-core`.

### Backend

- Add query embedding using the selected `query:` prefix.
- Add pgvector cosine search and PostgreSQL keyword search.
- Apply tenant, ACL overlap, and `status = 'ready'` predicates in SQL before ranking.
- Add vector and keyword candidate pools.
- Fuse candidates with Reciprocal Rank Fusion.
- Add optional cross-encoder reranking.
- Add collection filtering and bounded `top_k`.
- Return document title, chunk index, page range, final score, component scores, and citation.
- Add REST search endpoint and shared retrieval service.
- Verify and reuse HNSW, GIN, ACL, and tenant-leading indexes.
- Use shared authorization policy helpers for all retrieval paths.

### Frontend

- Add Retrieval Playground.
- Add query input, collection filter, top-k control, and rerank toggle.
- Add result cards with scores, citations, page ranges, and ACL context.
- Cover empty, no-match, error, forbidden, and slow/loading states.

### Exit Criteria

- No ACL or tenant data leakage is possible.
- Owners/admins without the required ACL label cannot retrieve content.
- Metadata visibility never grants chunk-content access.
- Every citation resolves to an existing chunk.
- Precision@5 is at least `0.80` on the curated golden-query set.
- Search p95 is at most 800 ms without rerank and 1.5 s with rerank at 10k chunks per tenant.

References: `docs/api-conventions.md` Search Contract section;
`docs/architecture.md` Retrieval Pipeline section;
`docs/testing-strategy.md` Retrieval Tests section.

Verification: 184 backend tests passed; frontend typecheck, tests, production
build, and lint passed with existing warnings. OpenAPI lint, contract generation,
Ruff, and strict OpenSpec validation passed. `pip-audit` and `gitleaks` were
unavailable in the environment, and the reranker artifact bundle was not present,
so reranking uses the approved RRF fallback until the local artifacts are installed.

## Phase 5: API Keys and MCP

Status: Complete. Archived at
`openspec/changes/archive/2026-12-24-phase-5-api-keys-mcp/`.

OpenSpec change: `phase-5-api-keys-mcp`.

### Backend

- Implement tenant-bound `api_keys` with prefix, hashed secret, scopes, expiry, and revocation.
- Show the secret only once at creation.
- Implement `read` and `ingest` scopes.
- Implement bearer authentication that resolves the same principal shape used by sessions.
- Implement per-key and per-tenant rate limiting.
- Implement streamable HTTP MCP at `/mcp`.
- Implement the MCP tools:
  - `search_knowledge` with `read` scope.
  - `get_document` with `read` scope.
  - `list_collections` with `read` scope.
  - `ingest_text` with `ingest` scope.
- Implement the stdio wrapper that proxies to HTTP and never connects to the database.
- Audit key lifecycle and MCP calls.

### Frontend

- Implement the API Keys page with one-time secret reveal and revoke flow.
- Implement the MCP Connections page with configuration and connection guidance.
- Implement secret copy, expiry, revoked, and error states.

### Exit Criteria

- REST and MCP use the same authorization and retrieval services.
- MCP exposes no administrative tools.
- Read tools do not accept tenant or ACL parameters.
- Revoked and expired keys are rejected immediately.
- MCP tool errors include stable error codes and request IDs.
- First successful MCP search is achievable in under 10 minutes.

References: `docs/architecture.md` MCP Integration section and
`docs/security.md` MCP Security section.

Verification: 215 backend tests and 61 frontend tests passed; OpenAPI lint and
generation, Alembic checks, Ruff, typecheck, frontend format, production build,
and `npm audit` passed. `pip-audit` and `gitleaks` were unavailable in the
environment. ESLint reported existing non-blocking complexity and function-length
warnings.

## Phase 6: Admin Console and Observability

Phase 6, `phase-6-admin-console`, is complete and archived:

- Role-scoped, tenant-scoped operational summary for owners/admins and ACL-visible
  metrics for editors/viewers.
- Persisted worker heartbeat lifecycle with startup, refresh, graceful stop, and
  stale-worker detection.
- Safe ingestion queue, retry, activity, and worker metrics with partial-section
  failure handling and no protected content.
- Audit Log UI with bounded tenant filters, cursor pagination, manual refresh, and
  redacted metadata.
- Workspace Settings UI and API with safe read-only deployment values, owner/admin
  mutations, CSRF protection, atomic persistence, and settings audit events.
- REST search success/failure telemetry with bounded latency, result count, rerank
  state, stable error codes, and no query or retrieved-content fields.
- Operational freshness and partial-unavailable surfaces on Dashboard, Documents,
  Collections, Playground, API Keys, and MCP Connections.
- Contract updates, generated clients, migration/model checks, RBAC/isolation tests,
  and frontend coverage for loading, empty, error, forbidden, stale, and mutation
  states.

Phase 6 is archived at
`openspec/changes/archive/2026-12-25-phase-6-admin-console/`.

Verification: OpenAPI lint and generation, `make lint`, frontend tests (67 passed),
frontend production build, and targeted backend Phase 6 tests passed. `npm audit`
reported zero vulnerabilities and Gitleaks found no leaks. `transformers` was
upgraded to `5.27.1`; `pip-audit` still reports `Pillow 13.0.0`
(`CVE-2026-137940`) with no published fix version. The security gate remains
open, and PostgreSQL-dependent migration/full integration checks must be rerun in
an environment with PostgreSQL available.

References: `docs/product.md` MVP Scope, `docs/state-matrix.md`,
`docs/architecture.md`, and `docs/testing-strategy.md`.

## Worker Runtime

`worker-runtime` is complete and archived at
[`2026-12-28-worker-runtime`](../openspec/changes/archive/2026-12-28-worker-runtime/).

- One supervisor runs independent ingestion and document cleanup processes.
- A tenant-scoped PostgreSQL outbox persists cleanup work with leases, retry
  backoff, stale-claim recovery, and protection for shared raw objects.
- The dashboard reports worker roles, restarts, safe failure metadata, and
  current-tenant cleanup queue health for owners and admins.

`delete-document` is complete and archived at
`openspec/changes/archive/2026-12-29-delete-document/`.

- Hard-delete endpoint for queued, processing, ready, and failed documents.
- Session/CSRF enforcement, owner/admin authorization, and editor ACL containment.
- Atomic document/job/chunk removal, deletion audit event, and cleanup-outbox intent.
- Document/job lock ordering and worker fencing prevent late ingestion recreation.
- REST and MCP idempotency replay returns not-found after the referenced document
  is deleted; API-key creation replay never returns its secret.
- Documents UI includes ACL-aware destructive confirmation and safe failure states.

Verification: 314 backend tests and 84 frontend tests passed; OpenAPI generation
and lint, `make lint`, frontend build, strict OpenSpec validation, and
`git diff --check` passed.

## Phase 7 Exit Criteria

- [x] End-to-end coverage for bootstrap, invitation, collection, upload, ingestion,
  search, API key, and MCP flows.
- [x] Two-tenant security tests across tenant-owned resources.
- [x] Release-sized retrieval and `EXPLAIN ANALYZE` checks.
- [x] Disposable PostgreSQL migration upgrade, drift, index, and downgrade checks.
- [x] Failure injection for database, model, storage, parser, worker, key revocation,
  and audit failures.
- [x] Dependency, secret, container, and coverage gates defined in CI.
- [x] Hardened non-root backend and frontend production images.
- [x] Coverage targets: backend `>=85%`, security scopes `>=90%`, frontend `>=75%`.
- [ ] Gitleaks and Trivy execution in an environment where both tools are available.

References: `docs/testing-strategy.md`, `docs/security.md`, and
`docs/release/phase-7-verification.md`.

## MVP Definition of Done

The first MVP is complete when:

- A user can bootstrap a workspace and invite members.
- An editor can create a collection and upload a supported document.
- The worker processes the document into searchable chunks.
- Duplicate uploads are idempotent.
- Authorized operators can hard-delete documents, and raw-object cleanup is
  durable and retryable.
- Failed documents can be retried and reindexed.
- Hybrid search returns scores and valid citations.
- Tenant and ACL filtering occur in SQL before ranking.
- API keys can execute permitted REST and MCP read/ingest operations.
- Admin actions, authorization denials, ingestion, document deletion, and MCP
  calls are audited.
- Contract, migration, lint, test, build, security, and performance gates pass.
- No confirmed cross-tenant exposure exists.

## Explicitly Out of Scope

- Chat, answer generation, and LLM orchestration.
- SSO/SAML and external identity providers.
- Billing and subscriptions.
- Email delivery.
- Semantic chunking and custom parsers.
- Webhooks, public sharing, annotations, and feedback loops.
- Evaluation dashboard.
- Per-collection embedding models.
- Mobile clients.

## Immediate Next Step

Run Gitleaks and Trivy in CI or a release environment, retain their raw outputs,
and close the release gap if both scans pass. Review and remove the approved
Pillow exception by 2027-03-29 when a fixed version is available.
