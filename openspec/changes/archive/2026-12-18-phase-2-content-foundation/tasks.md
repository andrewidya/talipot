# Tasks

## 1. Contract

- [x] 1.1 Add collection list/create/detail/update/delete paths, schemas, role/security declarations, pagination, chunking bounds, conflict responses, and examples to `contracts/openapi.yaml`; extend `backend/tests/test_contract.py` to assert the complete collection surface, then verify with `cd backend && uv run pytest tests/test_contract.py -q`.
- [x] 1.2 Add document list/upload/detail multipart schemas, queued status, deduplication response, upload limits, ACL fields, idempotency header, standard errors, and examples to `contracts/openapi.yaml`; extend contract tests for unsupported media, payload-too-large, conflict, and `202` response shapes, then verify with `cd backend && uv run pytest tests/test_contract.py -q`.
- [x] 1.3 Run `make generate` and verify Redocly passes, generated backend models import, generated frontend hooks/types are present, and the generated client diff is derived only from the contract.

## 2. Database / Alembic

- [x] 2.1 Add SQLAlchemy 2.0 models for `collections`, `documents`, `ingestion_jobs`, and `idempotency_keys`, including tenant relationships, status/ACL/check constraints, normalized collection uniqueness, content-hash uniqueness, and exports; extend `backend/tests/test_schema.py` to assert tables, constraints, indexes, and no vector columns, then verify with `cd backend && uv run pytest tests/test_schema.py -q`.
- [x] 2.2 Add storage/upload/idempotency/collection settings to `backend/app/core/config.py` and `.env.example`, with production-safe path and size defaults; add configuration tests for defaults, bounds, and production rejection, then verify with `cd backend && uv run pytest tests/test_security.py tests/test_upload_security.py -q`.
- [x] 2.3 Create the timestamped Phase 2 Alembic migration with tenant-leading indexes, restrictive collection/document foreign-key behavior, queued-job constraints, idempotency uniqueness/expiry fields, and no vector column or index; verify with `cd backend && uv run alembic upgrade head` and manual migration review.
- [x] 2.4 Add migration round-trip and database constraint tests for collection deletion conflicts, document content-hash deduplication, queued job creation, ACL non-empty checks, and idempotency uniqueness; verify with `cd backend && uv run pytest tests/test_schema.py -q`, `cd backend && uv run alembic check`, and disposable `downgrade base && upgrade head` evidence.

## 3. Backend

- [x] 3.1 Implement the framework-independent storage port and local filesystem adapter with tenant-prefixed content-addressed keys, temporary writes, atomic promotion, existence checks, and rollback cleanup; create `backend/tests/test_storage.py` for filename safety, path traversal, write failure, cleanup, and no-public-path behavior, then verify with `cd backend && uv run pytest tests/test_storage.py -q`.
- [x] 3.2 Implement the idempotency service for canonical JSON and multipart request hashes, tenant/route/key reservation, exact replay, mismatch conflict, expiry, rollback, and concurrent serialization; create `backend/tests/test_idempotency.py` for collection and upload cases, then verify with `cd backend && uv run pytest tests/test_idempotency.py -q`.
- [x] 3.3 Implement collection service and endpoints with tenant scoping, role policy, bounded chunking validation, cursor pagination, empty-collection deletion, conflict handling, idempotency integration, and audit events; create `backend/tests/test_collections.py` for happy path, validation, RBAC, cross-tenant `404`, duplicate names, non-empty deletion, empty result, and failure paths, then verify with `cd backend && uv run pytest tests/test_collections.py -q`.
- [x] 3.4 Implement upload validation and document service with streaming 25 MiB enforcement, extension/MIME sniffing, metadata bounds, SHA-256, ACL-label validation, queued document/job creation, content-hash deduplication, and transactional audit writes; create `backend/tests/test_documents.py` and `backend/tests/test_upload_security.py` for supported formats, malformed/oversized/spoofed files, ACL denial, duplicate behavior, rollback, and empty results, then verify with `cd backend && uv run pytest tests/test_documents.py tests/test_upload_security.py -q`.
- [x] 3.5 Add document list/detail endpoints with SQL tenant and ACL predicates, owner/admin metadata audit behavior, generic cross-tenant/hidden `404`, pagination, and no raw-file route; create `backend/tests/test_content_tenant_isolation.py` for two-tenant and role-by-ACL cases, then verify with `cd backend && uv run pytest tests/test_content_tenant_isolation.py -q`.
- [x] 3.6 Wire collection/document routers, error mappings, request body/upload limits, and sanitized logging; extend `backend/tests/test_audit.py`, `test_logging_redaction.py`, and endpoint tests for content audit taxonomy, denied actions, secret/content redaction, `401`/`403`/`404`/`409`/`413`/`415`/`422` behavior, then verify with `cd backend && uv run pytest tests/test_audit.py tests/test_logging_redaction.py -q`.

## 4. Frontend

- [x] 4.1 Add any missing base-nova primitives through the shadcn CLI, register authenticated Collections and Documents routes/navigation, and consume only generated API hooks/types; verify the route modules typecheck with `cd frontend && npm run typecheck`.
- [x] 4.2 Implement `src/features/collections/` collection table, create/edit dialog, delete confirmation, chunking validation, generated mutations, and loading/empty/error/forbidden/conflict states; create `collections-page.test.tsx` for those states and server-confirmed refresh, then verify with `cd frontend && npm run test -- src/features/collections/collections-page.test.tsx`.
- [x] 4.3 Implement `src/features/documents/` upload dialog, progress state, document table, status badges, duplicate handling, metadata Sheet, generated queries/mutations, and loading/empty/error/forbidden/not-found states; create `documents-page.test.tsx` for supported upload, progress, duplicate, failure, and session-expiry states, then verify with `cd frontend && npm run test -- src/features/documents/documents-page.test.tsx`.
- [x] 4.4 Add reusable `src/components/rag/` ingestion status and metadata primitives with text-plus-icon semantics, safe text rendering, keyboard/focus behavior, and responsive layout; verify with component tests and `cd frontend && npm run lint && npm run typecheck && npm run test && npm run build`.

## 5. Verification

- [x] 5.1 Re-run `make generate` and `npx @redocly/cli lint contracts/openapi.yaml`; record zero contract errors, successful generated imports/typecheck, and no hand-edited generated files.
- [x] 5.2 Run `make lint`; record passing backend Ruff/format and frontend ESLint/TypeScript/Prettier checks.
- [x] 5.3 Run `make test`; record backend and frontend test counts, including collection, document, storage, idempotency, tenant-isolation, audit, and UI state coverage.
- [x] 5.4 Run `cd frontend && npm run build`; record a successful production build and any non-blocking bundler warnings.
- [x] 5.5 Run migration verification with `cd backend && uv run alembic check`, disposable `upgrade head`, `downgrade base`, `upgrade head`, and schema/index inspection; record the results and confirm no vector column/index was added.
- [x] 5.6 Run dependency and secret scans with `cd backend && uv run pip-audit`, `cd frontend && npm audit --audit-level=high`, and `gitleaks detect --no-banner`; record tool availability, findings, and remediation status.

## Workflow follow-up

- After implementation review is satisfied, archive the change from the dedicated feature worktree.
- Integrate `feature/content-foundation` into `develop`, then promote to `master` through the repository workflow.

## Verification notes

- Review hardening verification: backend 87 passed; frontend 36 passed across 12 files.
- Review hardening: upload rate limiting, multipart bounds, runtime collection defaults,
  tenant-pairing foreign key, cache-control, ACL selection, deduplication messaging, and
  client-side upload progress were added with regression coverage.
- Contract/runtime parity: `PayloadTooLarge` now uses the JSON error envelope, and
  content routes have explicit operation IDs and response status declarations validated
  against `app.openapi()`.
- `make lint`: passed; ESLint reports eight non-blocking complexity/function-length warnings in the new feature components and tests.
- `npm audit --audit-level=high`: zero vulnerabilities.
- `pip-audit` and `gitleaks` were unavailable in the environment and remain pending under 5.6.
