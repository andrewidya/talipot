# Talipot RAG

Talipot RAG is a headless, multi-tenant knowledge retrieval service for AI agents
and internal applications.

It provides document ingestion, indexing, scoped retrieval, citations, access
control, and observability. Answer generation and chat orchestration are outside
the product boundary.

> Status: MVP implementation complete; production release approval is pending.
> The [release runbook](docs/release/phase-7-verification.md) tracks the
> outstanding Gitleaks and Trivy verification evidence.

## Current Status

Implemented:

- Workspace and tenant foundation
- User authentication with server-side sessions
- Workspace memberships and roles
- One-time workspace invitations
- Password changes in Account → Security and manually delivered, one-time reset
  links for eligible accounts
- ACL label registry
- Audit events
- Contract-first REST API foundation
- React admin console foundation
- PostgreSQL + pgvector development setup
- Tenant-scoped collections with chunking configuration
- Multipart document uploads with validation, private storage, deduplication, and
  idempotency
- Collections and Documents admin console pages
- One worker supervisor running independent ingestion and document cleanup
  processes, with PostgreSQL-backed leases, retries, and bounded concurrency
- Hard-delete document endpoint with tenant/ACL authorization, CSRF protection,
  audit events, ingestion-worker fencing, and dependent-data removal
- Durable, tenant-scoped raw-object cleanup outbox and reconciler; deletion commits
  cleanup intent atomically with database removal
- PDF, DOCX, Markdown, HTML, and plain-text parsing with bounded execution
- Deterministic chunking, atomic chunk replacement, and fixed-dimension embeddings
- Retry, reindex, failure details, SQL-level chunk ACL filtering, and chunk inspection
- Ingestion audit events with bounded metadata redaction
- Tenant- and ACL-safe hybrid retrieval with pgvector, keyword search, and RRF ranking
- Optional pinned cross-encoder reranking with safe RRF fallback
- `POST /v1/search` with bounded inputs, citations, scores, rate limiting, and no-store responses
- Retrieval Playground with collection filtering, top-k controls, reranking, citations, and result states
- Tenant-bound API keys with one-time secret disclosure, `read` and `ingest` scopes,
  ACL bindings, expiry, revocation, and per-key/per-tenant rate limits
- Bearer API-key authentication for permitted REST reads and ingestion operations
- Streamable HTTP MCP at `/mcp` with `search_knowledge`, `get_document`,
  `list_collections`, and `ingest_text`
- Environment-configured stdio MCP proxy via `python -m talipot.mcp.stdio`
- API Keys and MCP Connections admin pages with generated API hooks and safe snippets
- API-key lifecycle, authorization-denial, and MCP audit events
- Role-scoped operational dashboard with ingestion, activity, queue, and worker metrics
- Role-specific worker heartbeats, restart counts, safe failure metadata, and
  tenant-scoped cleanup queue health for owners and admins
- Audit Log page with bounded tenant-scoped filters, cursor pagination, and redacted metadata
- Workspace Settings page with safe deployment values, CSRF-protected updates, and audit events
- Cross-page operational freshness and partial-unavailable states
- REST search success/failure telemetry without query or retrieved-content storage
- Configurable idempotency retention (`IDEMPOTENCY_TTL_HOURS`, 24 hours by default)
  with safe replay behavior after a referenced document is deleted
- Phase 7 release hardening: disposable PostgreSQL migration checks, two-tenant
  isolation tests, failure injection, release-sized retrieval checks, Playwright
  journeys, coverage gates, security exception validation, and hardened production
  images
- Pull-request and nightly/release GitHub Actions workflows for contract, quality,
  security, performance, E2E, and container gates

Current release status:

- Phase 7 implementation is complete and archived at
  `openspec/changes/archive/2026-12-29-phase-7-mvp-hardening/`.
- Local backend, frontend, migration, performance, E2E, and dependency checks have
  recorded evidence in `docs/release/phase-7-verification.md`.
- The approved Pillow exception is valid through 2027-03-29.
- CI is configured to run Gitleaks and Trivy. Passing results for the release
  candidate are still outstanding in the release runbook.

## Roadmap

Production readiness comes first, followed by retrieval quality, content
operations, enterprise access, and ecosystem growth. This is the default
sequence; urgent work can ship earlier, including work outside the roadmap.

- [MVP roadmap](docs/mvp-roadmap.md) — implementation baseline and phase history
- [Post-MVP roadmap](docs/post-mvp-roadmap.md) — planned milestones and exit criteria
- [Roadmap status](docs/roadmap-status.md) — owners, risks, urgent work, and delivery evidence

## Product Scope

Talipot RAG is:

- A headless retrieval layer
- Multi-tenant by design
- MCP-first for agent integrations
- Contract-first through OpenAPI
- Focused on citations, scores, authorization, and observability

Talipot RAG is not:

- A chatbot
- An answer-generation service
- An LLM orchestration framework
- A billing or subscription platform
- A mobile application

More details are available in [`docs/product.md`](docs/product.md).

## Password Change and Recovery

This post-MVP feature is implemented on the feature branch and
[awaiting integration and release verification](docs/roadmap-status.md#password-recovery-and-change).

- **Signed in:** Open **Account → Security** and enter your current password
  and a different replacement password. Changing it signs you out on every device.
- **Locked out:** Ask a workspace owner or admin for a reset link. Eligible
  active members can receive one from **Members**. A workspace owner can also
  recover an eligible former member through **Pending invitations**.
- **Using a reset link:** Set a new password within 15 minutes, then sign in
  separately. Returning members can use the new password to accept the original
  invitation using **Use my existing account**.
- **No eligible manager:** An authorized infrastructure operator can issue a
  link using the [recovery CLI](docs/security.md#infrastructure-password-recovery).

Links are delivered manually. Talipot does not send password reset emails or
expose a public reset-request endpoint.

## Architecture

The system is designed around the following components:

- FastAPI REST API
- React and Vite admin console
- PostgreSQL with pgvector
- A PostgreSQL-backed worker service for ingestion and document cleanup
- Local embeddings and reranking through FastEmbed
- Local filesystem storage in the current runtime; S3-compatible storage is planned
- OpenAPI as the REST API source of truth
- Official MCP Python SDK for the streamable HTTP and stdio integration

See [`docs/architecture.md`](docs/architecture.md).

## Repository Structure

```text
backend/       FastAPI application, database models, migrations, and services
frontend/      React admin console
contracts/     OpenAPI contract and generated API definitions
docs/          Product, architecture, security, and implementation documentation
openspec/      Feature specifications and change artifacts
compose.yaml   Local PostgreSQL + pgvector service
Makefile       Common development and verification commands
```

## Prerequisites

- Python 3.14+
- [`uv`](https://docs.astral.sh/uv/)
- Node.js and npm
- Docker with Docker Compose

## Local Development

### 1. Configure the environment

```bash
cp .env.example .env
```

Update `SESSION_SECRET` in `.env` before using the application beyond local
development.

### 2. Install dependencies

```bash
make setup
```

### 3. Bootstrap Alembic and PostgreSQL

```bash
make db-up
make db-migrate
make db-migrate-check
```

`make db-up` starts PostgreSQL with pgvector. `make db-migrate` applies all
pending Alembic migrations, and `make db-migrate-check` verifies that SQLAlchemy
metadata and the migration chain are synchronized.

To run Alembic directly from the backend directory:

```bash
cd backend
uv run alembic upgrade head
cd ..
```

After changing SQLAlchemy models, generate and review a timestamped migration:

```bash
cd backend
uv run alembic revision --autogenerate -m "describe the schema change"
uv run alembic upgrade head
cd ..
```

Review pgvector extensions, HNSW/GIN indexes, foreign keys, and downgrade
behavior before committing a migration.

### 4. Bootstrap the initial workspace

```bash
make bootstrap-backend ARGS='--name "Talipot RAG" --slug talipot --email owner@example.com --display-name "Workspace Owner"'
```

The command prompts for the owner password and creates the first tenant, owner,
default `public` ACL label, and bootstrap audit event. It is single-use and must
run after migrations have been applied.

### 5. Start the backend

Provision the pinned embedding artifact once before starting the API or worker:

```bash
cd backend
uv run python -m talipot.core.model_artifacts
cd ..
```

The command downloads `intfloat/multilingual-e5-small` at revision
`614241f622f53c4eeff9890bdc4f31cfecc418b3`, stores the ONNX model and tokenizer
files under `backend/.data/models/multilingual-e5-small/`, and writes a SHA-256
manifest. Runtime loading is local-only and fails closed if the artifact is
missing or modified.

```bash
make dev-backend
```

The API is available at:

- API: <http://localhost:8000>
- OpenAPI documentation: <http://localhost:8000/docs>
- Liveness check: <http://localhost:8000/healthz>

MCP clients connect to `http://localhost:8000/mcp` with a bearer API key. API keys
are created from the authenticated API Keys page or `POST /v1/api-keys`; the full
secret is returned only once.

### 6. Start the worker service

In another terminal, after applying migrations and provisioning the embedding
artifact:

```bash
make dev-worker
```

The supervisor starts the ingestion and document cleanup processes. The API and
worker must use the same `DATABASE_URL` and resolve `STORAGE_PATH` to the same
storage directory. PostgreSQL holds both queues; no Redis service is required.
See [worker configuration](docs/architecture.md#worker-configuration) for settings
and defaults.

Document deletion removes database records synchronously and queues raw-object
deletion through the PostgreSQL cleanup outbox. Keep the API and worker pointed at
the same database and storage path so cleanup can complete safely.

### 7. Start the frontend

In another terminal:

```bash
make dev-frontend
```

The admin console is available at <http://localhost:5173>.

### 8. Build production images

The backend and frontend Dockerfiles are used for production image builds and
release verification. The release workflow builds and scans the images but does
not currently push them to a registry or deploy them.

Export `VITE_API_BASE_URL` and `VITE_API_TRUSTED_ORIGINS` for the deployment's
trusted HTTPS API before building the frontend image.

```bash
docker build -f backend/Dockerfile -t talipot/backend:release backend
docker build -f frontend/Dockerfile -t talipot/frontend:release \
  --build-arg VITE_API_BASE_URL --build-arg VITE_API_TRUSTED_ORIGINS frontend
```

The backend listens on port `8000` and uses `/app/.data` as its explicit writable
mount. The frontend serves the static build through Nginx on port `8080`.

## Common Commands

```bash
make generate       # Validate OpenAPI and regenerate API clients
make lint           # Run backend and frontend lint checks
make test           # Run backend and frontend tests
make coverage-backend # Enforce backend coverage thresholds
make db-migrate-check # Verify disposable PostgreSQL migration state
make dev-worker     # Start the ingestion and document cleanup supervisor
make db-up          # Start the development database
make db-down        # Stop the development database
make db-logs        # Show database logs
```

Run the local stdio MCP proxy after creating an API key:

```bash
cd backend
TALIPOT_URL=http://localhost:8000 TALIPOT_API_KEY='tlpt_...' \
  uv run python -m talipot.mcp.stdio
```

Generated files must not be edited manually. Update
[`contracts/openapi.yaml`](contracts/openapi.yaml), then run:

```bash
make generate
```

## Development Workflow

Feature work starts from `develop` and should use a dedicated feature branch and
worktree.

OpenSpec artifacts and implementation changes for a feature should remain
together in the same feature worktree.

See [`AGENTS.md`](AGENTS.md) and [`openspec/`](openspec/) for repository
conventions.

## Security Principles

The project treats the following as non-negotiable:

- Tenant isolation at the database query boundary
- Deny-by-default authorization
- ACL filtering before retrieval ranking
- Server-side sessions for human users
- Hashed authentication secrets
- Auditability of administrative actions
- Bounded uploads, queries, pagination, and expensive operations
- Generic authentication and authorization errors
- Hard-delete cleanup is tenant-scoped, audited, and fenced against late worker
  completion

See [`docs/security.md`](docs/security.md).

## Documentation

- [`docs/product.md`](docs/product.md) — product definition and MVP scope
- [`docs/architecture.md`](docs/architecture.md) — system architecture
- [`docs/api-conventions.md`](docs/api-conventions.md) — API conventions
- [`docs/testing-strategy.md`](docs/testing-strategy.md) — testing strategy
- [`docs/release/phase-7-verification.md`](docs/release/phase-7-verification.md) —
  release verification runbook and evidence
- [`docs/rbac-matrix.md`](docs/rbac-matrix.md) — roles and permissions
- [`docs/adr/`](docs/adr/) — architecture decision records
- [`openspec/`](openspec/) — feature specifications

## License

Proprietary. This repository is not currently licensed for redistribution.
