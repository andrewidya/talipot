# Tasks

## Prerequisite

- [x] P.1 Verify the `worker-runtime` baseline already merged into `develop` before starting deletion implementation. On the synchronized branch, run `make db-migrate-check` against a database migrated to head and `cd backend && uv run pytest tests/test_worker_runtime_migration.py tests/test_cleanup_outbox.py tests/test_cleanup_reconciler.py`; record the passing results.

## 1. Contract

- [x] 1.1 Add `DELETE /v1/documents/{document_id}` to `contracts/openapi.yaml` with session/CSRF security, `204` success, `401`/`403`/`404`/`422`/`429`/`500` responses, and a contract test covering the operation, security parameters, and `Retry-After`; verify with `npx @redocly/cli lint contracts/openapi.yaml` and the contract test command.
- [x] 1.2 Regenerate backend Pydantic models and the frontend Orval client with `make generate`; verify the generated client exposes `useDeleteDocument` and no generated file was hand-edited.

## 2. Backend

- [x] 2.1 Implement the framework-independent document deletion service with tenant predicates, owner/admin authority, editor ACL-subset SQL enforcement, visible-vs-hidden denial handling, document/job locking, all-state deletion, transactional cleanup-intent persistence via `enqueue_cleanup_intent`, cascade assertions, and rollback behavior; add tests for successful deletion, ACL denial, hidden/cross-tenant access, active ingestion fencing, and outbox failure, then verify with `cd backend && uv run pytest tests/test_documents.py`.
- [x] 2.2 Add the session-only, CSRF-protected delete endpoint and successful/denied audit handling with generic errors. Test `204`, unauthenticated/CSRF denial, viewer denial, audit contents, audit failure, and database failure. Verify a valid ingest-scoped API key receives `403` within its rate limit or `429` with `Retry-After` when limited; both leave the document, job, chunks, raw object, and outbox unchanged. Test repeated and concurrent DELETE requests with separate database sessions: confirm the second transaction waits on the first, then assert one `204`, one generic `404`, one success audit event, and one cleanup intent. Verified in `tests/test_documents.py` and `tests/test_contract.py`.
- [x] 2.3 Guard REST upload and MCP `ingest_text` replays with a tenant-scoped lookup of the stored document ID. For each surface, test normal replay while the document exists and replay after deletion for both newly created and deduplicated results. Assert the generic `404` or `not_found`, no stored payload or REST `Location`, no replacement document, job, or raw object, and unchanged key expiry and payload-conflict behavior. Verify concurrent REST upload replay, configured expiry, and MCP HTTP validation of missing required tool fields in `tests/test_documents.py`, `tests/test_idempotency.py`, and `tests/test_mcp_http.py`; MCP ingestion replay is covered by `tests/test_mcp_ingest.py`. Verify concurrent API-key creation returns one secret and replays only safe metadata in `tests/test_api_key_security.py`.

## 3. Frontend

- [x] 3.1 Add the generated delete mutation to `src/features/documents/`, including ACL-subset UX visibility for editors, owner/admin visibility, an accessible destructive confirmation dialog, pending disablement, safe `401`/`403`/`404`/generic errors, and tests for role visibility, confirmation, pending, and error states; verify with `cd frontend && npm run test`.
- [x] 3.2 Wire successful deletion to close matching detail state and invalidate document list/detail queries while preserving loading, empty, error, and expired-session behavior; extend documents page tests and verify with `cd frontend && npm run lint && npm run typecheck && npm run build`.
- [x] 3.3 Add `document.deleted` to `src/features/audit/audit-filter-options.ts` and its action-catalog test; verify the action is selectable and submitted as a complete action value with `cd frontend && npm run test`.

## 4. Verification

- [x] 4.1 Run the complete suite with `make generate`, `make lint`, `make test`, `make db-migrate-check`, and `cd frontend && npm run test && npm run build`; inspect the repository for configured dependency/secret scan commands with `find . -maxdepth 3 -type f \( -iname '*audit*' -o -iname '*scan*' -o -iname '*gitleaks*' -o -iname '*trivy*' \)` and record either the executed scan commands or that no such tooling is configured. `make generate`, `make lint`, `make test` (314 backend and 84 frontend tests), `make db-migrate-check`, and the frontend build passed; no configured dependency/secret scan tooling was found beyond audit tests.

## Workflow follow-up

- Archive the completed change after implementation and verification pass.
- Integrate `feature/delete-document` into `develop`, then remove the feature worktree and local feature branch after integration.
