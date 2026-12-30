# Tasks

## 1. Contract

- [x] 1.1 Add API-key schemas, scope and lifecycle enums, bounded expiry/name/ACL fields, pagination responses, `POST`/`GET`/`DELETE` lifecycle operations, session-only security and CSRF declarations, `GET /v1/mcp/info`, no-store headers, and standard error examples to `contracts/openapi.yaml`; verify with `npx @redocly/cli lint contracts/openapi.yaml`.
- [x] 1.2 Add contract assertions covering required fields, unknown-field rejection, one-time secret response shape, session-only management routes, bearer route matrix, idempotency header, pagination envelope, no-store headers, and standard errors in `backend/tests/test_api_key_contract.py`; verify with `cd backend && uv run pytest tests/test_api_key_contract.py`.
- [x] 1.3 Run `make generate` and verify Redocly lint, generated Pydantic models, generated Orval hooks, and a clean generated-file diff all succeed.

## 2. Database/Alembic

- [x] 2.1 Add the SQLAlchemy `ApiKey` model and Base registration with tenant foreign key, unique alphanumeric prefix, bounded name and full-token hash fields, exact requested-scope constraint, non-empty ACL constraint, expiry/revocation timestamps, audit timestamps, and tenant-leading indexes; add model constraint tests in `backend/tests/test_api_key_model.py` and verify with `cd backend && uv run pytest tests/test_api_key_model.py`.
- [x] 2.2 Create the timestamped Alembic migration for `api_keys`, including foreign keys, constraints, indexes, and downgrade behavior; add migration assertions in `backend/tests/test_api_key_migration.py` and verify with `make db-migrate-check` plus an empty-database upgrade and disposable downgrade.

## 3. Backend

- [x] 3.1 Add `mcp==2.4.1` and configure `MCPServer`, `streamable_http_app()`, and `session_manager.run()` in the FastAPI lifespan; verify dependency resolution and the documented import/mount smoke test with `cd backend && uv sync && uv run python -c "from mcp.server import MCPServer; print(MCPServer.__name__)"`.
- [x] 3.2 Implement API-key generation, parsing, Argon2id hashing of the complete token, verification, expiry, revocation, effective-scope checks, ACL-subset validation, redaction, and bounded payload helpers; add unit tests for format, separator-safe parsing, invalid/revoked/expired keys, secret non-recovery, scope inheritance, and payload bounds in `backend/tests/test_api_keys.py`, then verify with `cd backend && uv run pytest tests/test_api_keys.py`.
- [x] 3.3 Implement session-authenticated API-key create/list/revoke services and routes with one-time secret disclosure, tenant scoping, owner/admin enforcement, idempotency that stores safe metadata only, safe errors, no-store responses, and audit writes; add happy-path, unauthorized, cross-tenant, replay, concurrent retry, secret-persistence, and failure-atomicity coverage in `backend/tests/test_api_key_security.py` and verify with `cd backend && uv run pytest tests/test_api_key_security.py`.
- [x] 3.4 Extend the authentication dependency to resolve sessions or bearer keys into the shared principal while preserving CSRF for cookie mutations and rejecting mixed credentials; add missing/invalid/revoked/expired bearer, session-only route, precedence, session-compatibility, key-identity rate-limit, and generic-error tests in `backend/tests/test_bearer_auth.py`, then verify with `cd backend && uv run pytest tests/test_bearer_auth.py`.
- [x] 3.5 Apply API-key scopes to collections, documents, chunks, upload, reindex, and search, preserving SQL tenant and ACL predicates, effective read for ingest, explicit denial of delete/PATCH/retry/ACL mutation, cross-tenant `404` behavior, input bounds, and per-key/per-tenant rate limits; add two-tenant, ACL mismatch, scope denial, empty-result, endpoint-matrix, rate-limit, and secret-redaction tests in `backend/tests/test_api_key_tenant_isolation.py`, then verify with `cd backend && uv run pytest tests/test_api_key_tenant_isolation.py tests/test_retrieval_security.py`.
- [x] 3.6 Implement the pinned official-SDK Streamable HTTP MCP server at `/mcp` with custom API-key verification, FastAPI lifespan integration, exactly four tools, explicit bounded JSON schemas, cursor chunk pagination, shared service calls, stable wire errors with request IDs, no-store responses, and sanitized MCP audit events; add HTTP auth, session rejection, tool-list, unknown-field, input-limit, scope, ACL, tenant, failure, no-store, and audit tests in `backend/tests/test_mcp_http.py`, then verify with `cd backend && uv run pytest tests/test_mcp_http.py`.
- [x] 3.7 Implement `python -m app.mcp.stdio` as an environment-configured HTTP proxy using `RAG_BRAIN_URL` and `RAG_BRAIN_API_KEY`, with no database connection or argv secret handling; add subprocess/proxy and secret-redaction tests in `backend/tests/test_mcp_stdio.py`, then verify with `cd backend && uv run pytest tests/test_mcp_stdio.py`.
- [x] 3.8 Add the `ingest_text` service adapter that reuses asynchronous document ingestion, content hashing, ACL validation, bounded text/metadata/labels, and idempotency without introducing a second persistence path; add queued-success, duplicate, invalid-label, oversized-input, scope-denial, and rollback tests in `backend/tests/test_mcp_ingest.py`, then verify with `cd backend && uv run pytest tests/test_mcp_ingest.py`.

## 4. Frontend

- [x] 4.1 Implement `frontend/src/features/api-keys/` with generated API hooks/types only, owner/admin visibility, create form, scope and ACL inputs, optional expiry, one-time secret reveal/copy, revoke confirmation, and explicit loading/empty/error/expired/mutation states; add component tests for secret non-persistence, forbidden response, and `401` session clearing in `frontend/src/features/api-keys/api-keys-page.test.tsx` and verify with `cd frontend && npm run test -- src/features/api-keys`.
- [x] 4.2 Implement `frontend/src/features/mcp/` with generated MCP-info hooks/types, endpoint and stdio configuration guidance, safe copyable snippets without embedded API secrets, and loading/empty/error states; add keyboard and forbidden/error-state tests in `frontend/src/features/mcp/mcp-connections-page.test.tsx` and verify with `cd frontend && npm run test -- src/features/mcp`.
- [x] 4.3 Register API Keys and MCP Connections in the router and sidebar using existing layout and shadcn/ui primitives, with technical values in the established monospace style; verify navigation, role visibility, and no-secret rendering with `cd frontend && npm run test -- src/app/router.test.tsx src/features/api-keys src/features/mcp`.

## 5. Verification

- [x] 5.1 Run `make generate && make db-migrate-check` and verify the contract, generated clients, and Alembic model state are clean.
- [x] 5.2 Run `make lint && make test && cd frontend && npm run build` and record backend lint/tests, frontend lint/typecheck/tests, and production build results.
- [x] 5.3 Run dependency and secret scans with `cd frontend && npm audit`, `cd backend && uv run pip-audit`, and `gitleaks detect --source . --redact`; record pass results or explicit tool-unavailable evidence without weakening the release gate.
- [x] 5.4 Run the targeted API-key, MCP, tenant-isolation, audit, migration, idempotency, and frontend tests together against disposable PostgreSQL/pgvector, verify the two-tenant security matrix, route/auth matrix, no-store responses, safe idempotency records, and representative `EXPLAIN ANALYZE` plans, and record the evidence before review.

## Workflow follow-up

- Archive the completed OpenSpec change after implementation and all verification gates pass.
- Integrate `feature/api-keys-mcp` into `develop` only after review, then remove the dedicated worktree and local feature branch according to repository workflow.
