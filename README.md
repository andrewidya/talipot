# RAG Brain

RAG Brain is a headless, multi-tenant knowledge retrieval service for AI agents
and internal applications.

It provides document ingestion, indexing, scoped retrieval, citations, access
control, and observability. Answer generation and chat orchestration are outside
the product boundary.

> Status: Pre-MVP. Phases 1 and 2 are complete, covering the authentication
> foundation and content upload and metadata foundation. Ingestion and retrieval
> are still planned.

## Current Status

Implemented:

- Workspace and tenant foundation
- User authentication with server-side sessions
- Workspace memberships and roles
- One-time workspace invitations
- ACL label registry
- Audit events
- Contract-first REST API foundation
- React admin console foundation
- PostgreSQL + pgvector development setup
- Tenant-scoped collections with chunking configuration
- Multipart document uploads with validation, private storage, deduplication, and
  idempotency
- Collections and Documents admin console pages

Planned for the MVP:

- Asynchronous ingestion pipeline and PostgreSQL worker queue
- PDF, DOCX, Markdown, HTML, and plain-text parsing
- Chunking and embeddings
- Hybrid retrieval with pgvector and keyword search
- Chunk-level ACL filtering
- API keys and MCP access
- Retrieval playground and chunk inspector

See [`docs/mvp-roadmap.md`](docs/mvp-roadmap.md) for the implementation sequence.

## Product Scope

RAG Brain is:

- A headless retrieval layer
- Multi-tenant by design
- MCP-first for agent integrations
- Contract-first through OpenAPI
- Focused on citations, scores, authorization, and observability

RAG Brain is not:

- A chatbot
- An answer-generation service
- An LLM orchestration framework
- A billing or subscription platform
- A mobile application

More details are available in [`docs/product.md`](docs/product.md).

## Architecture

The system is designed around the following components:

- FastAPI REST API
- React and Vite admin console
- PostgreSQL with pgvector
- PostgreSQL-backed ingestion workers
- Local embeddings and reranking through FastEmbed
- Local filesystem storage in development
- S3-compatible storage in production
- OpenAPI as the REST API source of truth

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

### 3. Start PostgreSQL

```bash
make db-up
```

### 4. Apply database migrations

```bash
cd backend
uv run alembic upgrade head
cd ..
```

### 5. Start the backend

```bash
make dev-backend
```

The API is available at:

- API: <http://localhost:8000>
- OpenAPI documentation: <http://localhost:8000/docs>
- Liveness check: <http://localhost:8000/healthz>

### 6. Start the frontend

In another terminal:

```bash
make dev-frontend
```

The admin console is available at <http://localhost:5173>.

## Common Commands

```bash
make generate       # Validate OpenAPI and regenerate API clients
make lint           # Run backend and frontend lint checks
make test           # Run backend and frontend tests
make db-up          # Start the development database
make db-down        # Stop the development database
make db-logs        # Show database logs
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

See [`docs/security.md`](docs/security.md).

## Documentation

- [`docs/product.md`](docs/product.md) — product definition and MVP scope
- [`docs/architecture.md`](docs/architecture.md) — system architecture
- [`docs/mvp-roadmap.md`](docs/mvp-roadmap.md) — implementation roadmap
- [`docs/api-conventions.md`](docs/api-conventions.md) — API conventions
- [`docs/testing-strategy.md`](docs/testing-strategy.md) — testing strategy
- [`docs/rbac-matrix.md`](docs/rbac-matrix.md) — roles and permissions
- [`docs/adr/`](docs/adr/) — architecture decision records
- [`openspec/`](openspec/) — feature specifications

## License

Proprietary. This repository is not currently licensed for redistribution.
