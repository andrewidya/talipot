# Architecture

Status: Active
Last updated: 2026-12-29
Related: `docs/product.md`, `docs/rbac-matrix.md`, `docs/api-conventions.md`

## 1. Context

Talipot RAG is a headless, multi-tenant retrieval service. It owns ingestion,
indexing, retrieval, authorization, and observability. Clients own answer
generation.

Goals:

- One authorization path for HTTP API and MCP.
- Tenant isolation enforced in SQL, not in application post-processing.
- Asynchronous, retryable ingestion.
- Local embeddings and reranking with no external LLM dependency.
- Deployment with PostgreSQL + pgvector and object storage, without Redis.

Non-goals:

- Chat UI, answer generation, and LLM orchestration.
- Multi-region deployment.
- Billing, SSO, and external identity providers.
- Real-time collaboration.

## 2. System Context

```mermaid
flowchart LR
  UI[Admin UI] -->|session cookie| API[FastAPI REST /v1]
  SDK[API clients] -->|bearer key| API
  MCP[MCP clients] -->|bearer key| MCPAPP[MCP ASGI /mcp]
  API --> SVC[Domain services]
  MCPAPP --> SVC
  SVC --> DB[(PostgreSQL + pgvector)]
  SVC --> ST[(Document storage)]
  SUP[Worker supervisor] --> ING[Ingestion child]
  SUP --> CLEAN[Document cleanup child]
  ING --> DB
  ING --> ST
  ING --> ML[fastembed models]
  CLEAN --> DB
  CLEAN --> ST
  SVC --> ML
```

Trust boundaries:

- Browser to API: TLS, session cookie, CSRF token for mutations.
- API client to API: TLS, bearer API key.
- MCP client to MCP endpoint: TLS, bearer API key.
- API/worker to database and storage: private network.
- No client supplies tenant identity, ACL roles for reads, or authorization
  decisions.

## 3. Logical Architecture

| Layer | Location | Responsibility |
|---|---|---|
| HTTP API | `talipot/api/v1` | Routing, auth dependencies, validation, serialization |
| MCP adapter | `talipot/mcp` | Tool registration, bearer verification, tool error mapping |
| Core | `talipot/core` | Settings, database session, security, logging, model lifespan |
| Models | `talipot/models` | SQLAlchemy 2.0 `Mapped` models |
| Schemas | `talipot/schemas/generated` | Generated Pydantic models; never hand-edited |
| Services | `talipot/services` | Parsing, chunking, ingestion, retrieval, authz, audit |
| Workers | `talipot/workers` | Supervisor and separate ingestion and cleanup processes |
| Contract | `contracts/openapi.yaml` | Source of truth for REST API |

Rules:

- Services never import `fastapi`.
- HTTP and MCP adapters call the same services.
- Workers call services directly.
- Authorization helpers are shared by REST, MCP, and workers.
- Generated schemas are never edited by hand.

## 4. Runtime Topology

Processes:

- `web`: FastAPI REST API plus MCP streamable HTTP ASGI app.
- `worker`: one deployable supervisor with separate `ingestion` and
  `document_cleanup` child processes.
- `migrate`: one-shot Alembic upgrade before deploy.
- `postgres`: PostgreSQL 16 with the `vector` extension.
- `storage`: local filesystem in the current runtime; the S3-compatible adapter
  is planned.

Ingestion jobs and cleanup intents are stored in PostgreSQL and claimed with
`SELECT ... FOR UPDATE SKIP LOCKED`. No Redis service is needed.
The supervisor starts and monitors both roles. A child exit or failed spawn
retries only the affected role after backoff. Failure reporting is asynchronous
and does not delay a restart. During shutdown the supervisor signals both roles,
allows bounded time for active work, and terminates children that do not exit.
Incomplete work can be reclaimed when its lease expires.

Production delivery uses separate multi-stage images:

- `backend/Dockerfile` builds the FastAPI runtime from `backend/uv.lock`, excludes
  development dependencies, runs as UID `10001`, and exposes `/app/.data` as the
  explicit writable mount.
- `frontend/Dockerfile` builds the Vite assets with Node and serves them through
  non-root Nginx on port `8080`.
- The nightly/release workflow builds and scans both images. It currently does
  not push them to a registry or deploy them; deployment remains an operator or
  platform step after the release gates pass.

Scaling:

- `web` is stateless; sessions and jobs live in PostgreSQL.
- Each worker replica has one ingestion child that loads the embedding model
  and one cleanup child that does not load it.
- Concurrency is bounded separately for each role. Size deployment memory for
  the ingestion children and database connections for both roles.

## 5. Data Model

Every tenant-owned table carries `tenant_id` and is indexed by it.

| Table | Key columns | Notes |
|---|---|---|
| `tenants` | `id`, `name`, `slug` | Workspace |
| `users` | `id`, `email`, `display_name` | Identity provider TBD |
| `memberships` | `tenant_id`, `user_id`, `role`, `acl_roles` | Unique per tenant+user |
| `sessions` | `id`, `user_id`, `tenant_id`, `token_hash`, `csrf_hash`, `expires_at`, `revoked_at` | Server-side sessions |
| `invitations` | `id`, `tenant_id`, `token_hash`, `role`, `acl_roles`, `expires_at`, `accepted_at` | One-time links |
| `acl_labels` | `tenant_id`, `name` | Tenant-global registry |
| `collections` | `id`, `tenant_id`, `name`, `chunk_size`, `chunk_overlap` | Uses the deployment embedding model |
| `documents` | `id`, `tenant_id`, `collection_id`, `title`, `mime_type`, `size_bytes`, `content_hash`, `storage_key`, `status`, `allowed_roles`, `metadata` | Hard delete in MVP |
| `chunks` | `id`, `tenant_id`, `document_id`, `chunk_index`, `content`, `token_count`, `page_from`, `page_to`, `allowed_roles`, `embedding`, `content_tsv` | `embedding` fixed dimension |
| `ingestion_jobs` | `id`, `tenant_id`, `document_id`, `status`, `attempts`, `run_after`, `locked_at`, `last_error` | Postgres queue |
| `document_cleanup_outbox` | `tenant_id`, `document_id`, `storage_key`, `status`, `attempts`, `run_after`, `lease_token`, `lease_expires_at` | One intent per tenant and document; it survives document removal |
| `worker_heartbeats` | `worker_id`, `role`, `status`, `capacity`, `last_heartbeat_at`, `restart_count`, `last_failure_code`, `last_failure_at` | Deployment-level process health |
| `api_keys` | `id`, `tenant_id`, `name`, `prefix`, `secret_hash`, `scopes`, `acl_roles`, `last_used_at`, `expires_at`, `revoked_at` | Secret shown once |
| `audit_events` | `id`, `tenant_id`, `actor_type`, `actor_id`, `action`, `resource_type`, `resource_id`, `result`, `request_id`, `ip`, `user_agent`, `metadata` | Append-only |
| `idempotency_keys` | `tenant_id`, `route`, `key`, `request_hash`, `response_status`, `response_body`, `expires_at` | Configured TTL; 24 hours by default |

ACL storage:

- `documents.allowed_roles` is the source of truth.
- `chunks.allowed_roles` is denormalized for retrieval; it is updated in the same
  transaction when document ACL changes.
- Empty `allowed_roles` is rejected.

Indexes:

- `chunks.embedding`: HNSW, `vector_cosine_ops`, `m=16`, `ef_construction=64`.
- `chunks.content_tsv`: GIN.
- `chunks (tenant_id, document_id)`: B-tree.
- `chunks.allowed_roles`: GIN for array overlap.
- `documents (tenant_id, collection_id, content_hash)`: unique.
- `documents (tenant_id, status, created_at)`: B-tree.
- `memberships (tenant_id, user_id)`: unique.
- `api_keys.prefix`: unique.
- `ingestion_jobs (status, run_after)`: partial index for `queued`.
- `ingestion_jobs.document_id`: partial unique while active.
- `audit_events (tenant_id, created_at)`: B-tree.
- `idempotency_keys (tenant_id, route, key)`: unique.

Embedding:

- MVP model: `intfloat/multilingual-e5-small`, pinned to the revision recorded in
  `docs/adr/0001-gate-1-content-foundation-policy.md`, with 384 dimensions.
- E5 prefix discipline: `passage: ` for chunks, `query: ` for queries.
- Retrieval quality is verified on a golden query set containing English,
  Indonesian, and cross-language query/passage pairs.
- Vector dimension is fixed at migration time. Changing models requires a new
  migration and full reindex.

## 6. Ingestion Pipeline

1. Client uploads a file to `POST /v1/documents`.
2. API validates tenant, role, collection, MIME, size, and ACL labels.
3. API computes SHA-256 over raw bytes.
4. If `(tenant_id, collection_id, content_hash)` exists, API returns the existing
   document with `deduplicated: true` and does not enqueue a job.
5. API stores the raw file at a content-addressed key.
6. API inserts `documents` and `ingestion_jobs` in one transaction.
7. Worker claims a job with `SKIP LOCKED`, sets `processing`.
8. Worker loads the file, parses it, normalizes text, and splits chunks.
9. Worker embeds chunks in batches, writes chunks plus generated `content_tsv`.
10. Worker sets `ready` and `ready_at` only after all chunks commit.

State machine:

```text
queued -> processing -> ready
queued | processing -> failed
failed -> queued        (manual retry or reindex)
ready -> queued         (reindex)
```

`deleted` is not a persisted state. A document becomes `ready` only after all
chunks and their embeddings commit atomically.

Failure handling:

- Max attempts: 3, exponential backoff.
- Parse errors are permanent; embedding/transient errors are retryable.
- Chunk writes are atomic per attempt.
- Stale `processing` jobs are reclaimed after a timeout.

Parsing and chunking:

- Parser adapters per MIME type; preserve page numbers where available.
- Recursive chunker with token-aware size and overlap.
- Collection-level `chunk_size` and `chunk_overlap`.
- Chunk metadata includes page range and parser version.

### Document cleanup

The cleanup role processes durable, tenant-scoped outbox intents. The separate
`delete-document` change supplies the intent producer: it must commit the intent
in the same transaction as document removal. The worker runtime provides the
outbox and reconciler; it does not expose a document deletion endpoint or scan
the filesystem for untracked objects.

An intent moves from `pending` to `processing` under a renewable lease. Before
deleting, the reconciler checks for remaining documents in the same tenant
that reference the object. A storage-key lock serializes that check and delete
against concurrent uploads. A missing or still-shared object completes the
intent without retrying. Storage failures return the intent to `pending` with
bounded backoff, and an expired lease can be reclaimed. Stale lease tokens
cannot complete a newer claim.

### Document deletion

The session-only `DELETE /v1/documents/{document_id}` path authorizes at the
document query boundary, then locks the document followed by its ingestion job.
This matches ingestion finalization and prevents a delete/finalization deadlock.

One transaction removes the document and dependent rows, records the
`document.deleted` audit event, and inserts one tenant/document cleanup intent.
The raw object is deleted asynchronously. A failed cleanup does not restore
database records; the intent remains retryable.

Deletion fences late workers by locking the same document/job pair and checking
that the document still exists before finalization. A worker that loses the race
must not recreate metadata or chunks.

## 7. Retrieval Pipeline

1. Resolve principal from session or API key.
2. Validate query, collection scope, `top_k`, and rerank flag.
3. Embed query with the `query: ` prefix.
4. Vector candidates: tenant, ACL overlap, and `status = 'ready'` filters in SQL.
5. Keyword candidates: same filters plus `content_tsv @@ websearch_to_tsquery`.
6. Fuse candidates with reciprocal rank fusion.
7. Rerank the fused top candidates with `TextCrossEncoder`.
8. Return top-k chunks with document title, chunk index, page range, and scores.
9. Emit request log and audit event for MCP calls.

Filtering rules:

- `tenant_id` comes from the principal.
- ACL predicate:
  `chunks.allowed_roles && :principal_acl_roles`. `documents.allowed_roles` is
  the source of truth and is denormalized to chunks transactionally.
- No authorization cache.
- No post-fetch permission filtering.
- Only `ready` documents are searchable.

Hybrid search:

- Vector candidate pool: 50.
- Keyword candidate pool: 50.
- RRF constant: 60.
- Rerank pool: 30.
- Default `top_k`: 8; max 50.

Filtered ANN note:

- pgvector filtered HNSW can under-fill results when filters are selective.
- Verify query plans with `EXPLAIN ANALYZE`.
- Enable iterative scan if the deployed pgvector version supports it; otherwise
  increase the candidate pool and cap latency.

Keyword language:

- MVP uses the `simple` text search configuration.
- Multilingual stemming is not available by default; keyword search is a lexical
  fallback, not a language-aware engine.

Latency budget (p95, 10k chunks/tenant):

| Stage | Budget |
|---|---|
| Auth and validation | 10 ms |
| Query embedding | 80 ms |
| Vector search | 100 ms |
| Keyword search | 50 ms |
| Rerank | 300 ms |
| Serialization | 20 ms |

## 8. MCP Integration

Transports:

- Streamable HTTP at `/mcp`.
- stdio via `python -m talipot.mcp.stdio`.

HTTP implementation:

- Use the official MCP Python SDK, pinned to a tested major version.
- SDK 2.x names the high-level server `MCPServer` (formerly `FastMCP`).
- Mount the streamable HTTP ASGI app in the FastAPI app.
- Run the MCP session manager in the FastAPI lifespan.
- Transport options belong to the app builder, not the server constructor.

Authentication:

- Bearer API key on every MCP request.
- Custom token verifier maps the key to tenant, scopes, and ACL roles.
- The implementation uses a custom verifier and MCP server override because the SDK
  auth middleware is OAuth-oriented and does not model tenant-bound API keys.
- No anonymous MCP access.

Tools:

| Tool | Scope | Behavior |
|---|---|---|
| `search_knowledge` | `read` | Same retrieval pipeline as REST |
| `get_document` | `read` | Metadata plus ACL-filtered chunks |
| `list_collections` | `read` | Tenant collections |
| `ingest_text` | `ingest` | Creates a document and enqueues ingestion |

Rules:

- No administrative tools in MVP.
- Read tools never accept `tenant_id` or `acl_roles`.
- `ingest_text` may only assign ACL labels held by the key.
- Tool errors include `code`, `message`, and `request_id`.
- Every MCP response is `no-store` and carries the request correlation identifier
  where the transport supports response headers.

stdio wrapper:

- Reads `TALIPOT_URL` and `TALIPOT_API_KEY` from the environment.
- Proxies to the HTTP API.
- Never connects to the database directly.
- This keeps one authorization path.

## 9. Security Architecture

Authentication:

- Admin UI: server-side session, httpOnly cookie, CSRF token.
- API and MCP: bearer API key.
- No API key in query strings or logs.

Authorization:

- Shared policy helpers in `talipot/services/authz`.
- RBAC matrix is the source of truth.
- Tenant and ACL predicates are mandatory in every query builder.
- Cross-tenant IDs return `404`.
- ACL changes are audited and transactional.
- Document metadata visibility follows ACL for `editor`/`viewer`.
- `owner`/`admin` may read all document metadata for administration, but content
  remains ACL-filtered and metadata access is audited.

Secrets:

- Session, CSRF, invite, and API key secrets are stored hashed.
- API keys use a public prefix for lookup and a hashed secret.
- Cookies are `Secure`, `SameSite=Lax`, and `httpOnly` in production.

Upload safety:

- MIME sniffing plus extension allowlist.
- 25 MB per-file limit.
- Parser time and memory limits.
- No URL ingestion in MVP, so no SSRF surface.
- Filename is sanitized; storage keys are server-generated.

Rate limiting:

- Per API key and per tenant.
- Database-backed fixed-window limiter for the MVP; a shared distributed limiter is
  a later scaling decision.
- `429` with `Retry-After`.

Audit:

- Append-only `audit_events`.
- Login, invite, role/ACL change, key lifecycle, content mutation, workspace
  settings, REST search outcomes, authorization denial, and MCP calls.
- Search telemetry stores bounded outcome metadata only; query text and retrieved
  content are never persisted in audit events.

## 10. Observability

- JSON logs with `request_id`, `tenant_id`, `actor_id`, `route`, `status`,
  `latency_ms`, and `error_code`.
- `X-Request-ID` accepted or generated and echoed back.
- `GET /healthz` for liveness.
- `GET /readyz` checks database and model availability.
- `GET /v1/observability/summary` provides session-only, tenant-scoped metrics.
- Owners/admins receive bounded workspace, ingestion, activity, and worker
  metrics, including current-tenant pending and failed cleanup counts and the
  age of the oldest pending intent. Failed cleanup counts include pending
  intents with a recorded failure.
- Editors/viewers receive only ACL-visible collection/document counts and ingestion
  statuses; activity, worker, queue-age, retry, member, and API-key metrics are
  withheld.
- Worker health reports role, lifecycle status, heartbeat freshness, capacity,
  restart count, and safe failure metadata. Failed roles stay visible during
  restart backoff. Logs and summaries omit storage keys, document content, and
  secrets.
- Summary sections fail independently with stable error codes and no internal
  failure details.
- Usage and search activity metrics are derived from bounded audit events in MVP.
- Prometheus metrics are a Phase 2 addition.

## 11. Deployment and Operations

Required environment:

- `DATABASE_URL`
- `STORAGE_BACKEND=local` and `STORAGE_PATH`; the API and worker must use the
  same document storage directory
- `EMBEDDING_MODEL` (deployment-level allowlisted profile)
- `EMBEDDING_MODEL_REVISION`
- `EMBEDDING_CACHE_DIR`
- `EMBEDDING_BATCH_SIZE`
- `RERANK_MODEL`
- `SESSION_SECRET`
- `COOKIE_SECURE`
- `PUBLIC_BASE_URL`
- `RATE_LIMIT_*`

### Worker configuration

Start the supervisor with `make dev-worker` after applying migrations and
provisioning the pinned embedding artifact. Point the API and worker at the
same PostgreSQL database. Worker replicas also need access to the same raw
document storage.

| Setting | Default | Controls |
|---|---:|---|
| `WORKER_CONCURRENCY` | 2 | Ingestion slots per child |
| `WORKER_POLL_INTERVAL_SECONDS` | 1 | Ingestion and supervisor polling interval |
| `WORKER_SUPERVISOR_RESTART_BACKOFF_SECONDS` | 5 | Delay before retrying a failed child |
| `WORKER_HEARTBEAT_INTERVAL_SECONDS` | 15 | Role heartbeat interval |
| `WORKER_LIVENESS_TIMEOUT_SECONDS` | 60 | Age threshold for stale heartbeats |
| `INGESTION_LEASE_SECONDS` | 300 | Ingestion claim duration |
| `INGESTION_STALE_TIMEOUT_SECONDS` | 900 | Stale ingestion reclaim threshold |
| `CLEANUP_WORKER_CONCURRENCY` | 1 | Cleanup slots per child |
| `CLEANUP_POLL_INTERVAL_SECONDS` | 1 | Cleanup polling interval |
| `CLEANUP_LEASE_SECONDS` | 300 | Cleanup claim duration |
| `CLEANUP_RETRY_BASE_SECONDS` | 30 | Initial cleanup retry delay |
| `CLEANUP_RETRY_MAX_SECONDS` | 3600 | Maximum cleanup retry delay |
| `IDEMPOTENCY_TTL_HOURS` | 24 | Retention for scoped idempotency records (1–168) |

### Migrations

- `alembic upgrade head` runs before web and worker start.
- Initial migration creates the `vector` extension.
- Migration filenames use the timestamp convention from `backend/AGENTS.md`.
- Before a rollback that removes the cleanup outbox, stop creating cleanup
  intents and drain or preserve pending work.

### Backups and retention

- PostgreSQL daily backups.
- Storage bucket lifecycle rules.
- Audit events retained 90 days by default.
- Documents retained until explicitly deleted.

## 12. Testing Strategy

- Contract: Redocly lint, generated Pydantic models, generated TypeScript compiles.
- Unit: parsers, chunker, RRF, score normalization, authz predicates.
- Integration: Postgres with pgvector; two-tenant isolation tests.
- RBAC: every row in the verification matrix has a test.
- Retrieval: fixture corpus with known expected chunks.
- Worker: independent restart and shutdown, lease renewal and fencing,
  shared-object safety, tenant-scoped cleanup retries, and safe failure reporting.
- Migration: upgrade from empty database and round-trip.
- MCP: streamable HTTP and stdio wrapper, scope and ACL enforcement.

## 13. Tradeoffs

| Decision | Tradeoff |
|---|---|
| Postgres job queue | No extra infra; lower throughput than dedicated queues |
| Local fastembed models | No external dependency; memory and CPU per process |
| Denormalized chunk ACL | Fast retrieval; ACL updates must cascade transactionally |
| Filtered HNSW | Pre-filtering is correct; selective filters can reduce recall |
| No Redis | Simpler MVP; rate limiting is approximate until shared store |
| Single embedding dimension | Simple schema; model changes require migration and reindex |

## 14. Open Decisions

- Auth provider and login flow.
- Postgres queue vs dedicated queue at scale.
- Keyword language configuration.
- Whether to add MCP resources after the four MVP tools.
