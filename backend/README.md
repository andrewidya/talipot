# Talipot RAG Backend

FastAPI backend for the multi-tenant Talipot RAG API. It owns authentication,
authorization, collections, document ingestion, retrieval, API keys, MCP, audit
events, hard-delete document lifecycle, and PostgreSQL-backed worker jobs.

## Stack

- Python 3.14+
- FastAPI and Uvicorn
- SQLAlchemy 2.0 and Alembic
- PostgreSQL 16 with pgvector
- FastEmbed for local embeddings and reranking
- Official MCP Python SDK `2.4.1`
- `uv` for dependency and command execution

## Layout

```text
talipot/api/v1/       REST routes
talipot/core/         settings, security, rate limits, model runtime
talipot/mcp/          Streamable HTTP server and stdio HTTP proxy
talipot/models/       SQLAlchemy models
talipot/schemas/      Generated Pydantic models
talipot/services/     Auth, audit, ingestion, retrieval, storage, and domain logic
talipot/workers/      PostgreSQL-backed ingestion worker
tests/            Unit and integration tests
```

## Development

From the repository root:

```bash
make setup-backend
make db-up
make db-migrate
make bootstrap-backend ARGS='--name "Talipot RAG" --slug talipot --email owner@example.com --display-name "Workspace Owner"'
make dev-backend
```

The API serves on `http://localhost:8000`. OpenAPI documentation is available at
`/docs`, health checks at `/healthz` and `/readyz`, and MCP Streamable HTTP at
`/mcp`.

Provision the pinned embedding artifact before starting the API or worker:

```bash
uv run python -m talipot.core.model_artifacts
```

The default development sync includes the test, ingestion, and model-tool
dependency groups. The production Docker image runs `uv sync --no-dev`, so it
does not install the development-only Docling/PyTorch ingestion toolchain.

Run the ingestion and cleanup supervisor in a separate process:

```bash
uv run python -m talipot.workers.main
```

## Document deletion

`DELETE /v1/documents/{document_id}` is available only to a CSRF-protected console
session. Owners and admins can delete any document in their tenant; editors can
delete only documents whose complete ACL label set they hold. API keys, viewers,
and hidden resources are denied without mutation.

The endpoint hard-deletes the document, chunks, and ingestion job, writes a
`document.deleted` audit event, and persists a raw-object cleanup intent in the
same database transaction. It returns `204` after commit. Late ingestion workers
are fenced from recreating deleted records; the cleanup worker retries storage
deletion independently.

Idempotency records are scoped by tenant and route. Set `IDEMPOTENCY_TTL_HOURS`
to configure retention from 1 to 168 hours; the default is 24 hours. Replaying an
upload or MCP ingestion result after its document was deleted returns a generic
not-found response and never recreates the document.

## API Keys and MCP

API-key management is session-only and available at:

- `POST /v1/api-keys`
- `GET /v1/api-keys`
- `DELETE /v1/api-keys/{key_id}`
- `GET /v1/mcp/info`

Protected REST reads and ingestion accept `Authorization: Bearer <api-key>` where
the key scope allows the operation. API keys are tenant-bound, ACL-bound, hashed
with Argon2id, and shown only once at creation.

The MCP endpoint requires a bearer API key and exposes exactly four tools:

- `search_knowledge` (`read`)
- `get_document` (`read`)
- `list_collections` (`read`)
- `ingest_text` (`ingest`)

The stdio entrypoint is an HTTP proxy. It requires `TALIPOT_URL` and
`TALIPOT_API_KEY`, never accepts credentials through argv, and never connects
directly to PostgreSQL:

```bash
TALIPOT_URL=http://localhost:8000 \
TALIPOT_API_KEY='tlpt_...' \
  uv run python -m talipot.mcp.stdio
```

## Contract and Migrations

`contracts/openapi.yaml` is the REST source of truth. Never hand-edit generated
models or clients:

```bash
make generate
```

After model or contract changes, verify the migration state:

```bash
make db-migrate-check
```

Use timestamped Alembic revisions and review tenant-leading indexes, constraints,
foreign keys, downgrade behavior, and pgvector indexes before applying them.

## Production Image

Build the hardened backend image from the repository root:

```bash
docker build -f backend/Dockerfile -t talipot/backend:release backend
docker run --rm -p 8000:8000 \
  -v talipot-data:/app/.data \
  talipot/backend:release
```

The image runs as UID `10001`, exposes port `8000`, serves `/healthz`, and uses
`/app/.data` as its explicit writable mount. The image is built and scanned by
the nightly/release workflow; the current workflow does not push or deploy it.

## Verification

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

The repository-level commands also run frontend checks:

```bash
make lint
make test
```

Release verification uses a disposable PostgreSQL 16/pgvector database:

```bash
make db-migrate-check
cd backend && uv run pytest -m "not slow"
cd backend && uv run pytest -m performance tests/performance/test_release_retrieval.py -q
```

See [`../docs/release/phase-7-verification.md`](../docs/release/phase-7-verification.md)
for the complete release commands, scan policy, and recorded evidence.

Services must remain framework-independent, tenant and ACL predicates must be
enforced at the database query boundary, and secrets must never be logged or
stored in plaintext.
