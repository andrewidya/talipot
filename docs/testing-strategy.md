# Testing Strategy

Status: Active
Last updated: 2026-12-29
Related: `docs/architecture.md`, `docs/rbac-matrix.md`, `docs/security.md`,
`docs/api-conventions.md`

## 1. Goals

- Prove tenant isolation and ACL enforcement, not just happy paths.
- Catch contract drift before it reaches clients.
- Keep ingestion and retrieval behavior deterministic in tests.
- Make security regressions release-blocking.
- Keep the suite fast enough for every pull request.

## 2. Test Layers

| Layer | Tool | Scope | Runs on |
|---|---|---|---|
| Contract | Redocly, datamodel-codegen, orval, tsc | OpenAPI and generated clients | PR |
| Backend unit | pytest | Parsers, chunker, RRF, scores, authz predicates | PR |
| Backend integration | pytest + PostgreSQL/pgvector | API, DB, RBAC, ingestion, retrieval | PR |
| MCP | pytest + httpx/subprocess | HTTP and stdio tools, auth, scopes | PR |
| Frontend unit | Vitest + Testing Library | Components, states, forms | PR |
| Frontend build | tsc, vite build | Types and bundling | PR |
| E2E | Playwright | Critical user flows and release states | Nightly and release |
| Performance | pytest benchmark / custom timing | p95 latency, index usage | Nightly |
| Security scans | pip-audit, npm audit, gitleaks, trivy | Dependencies, secrets, images | PR/nightly |
| Migration | pytest + Alembic | Schema, indexes, extensions | PR |
| Model smoke | pytest `-m slow` | Real fastembed embed and rerank | Nightly |

## 3. Test Environments and Data

- Use real PostgreSQL 16 with pgvector for integration tests.
- Never use SQLite; `vector`, `tsvector`, and array operators differ.
- CI uses a `pgvector/pgvector:pg16` service container.
- `TEST_DATABASE_URL` points to a disposable database.
- Run migrations once per test session.
- Use transaction rollback per test where possible.
- Use truncation for tests that commit, such as worker tests.
- Test data is synthetic; never use customer documents or secrets.
- Fixtures include PDF, DOCX, Markdown, HTML, and plain text samples with known
  page and text content.

Required fixtures:

- Tenants: A and B.
- Users: owner, admin, editor, viewer in each tenant.
- ACL labels: `public`, `hr`, `eng`.
- Documents with disjoint ACL labels.
- API keys: `read`, `ingest`, revoked, expired.
- Invitations: valid, expired, consumed.
- Ingestion jobs: queued, processing, stale, failed.

## 4. Backend Unit Tests

Cover:

- Parser adapters: text extraction, page numbers, malformed input.
- Chunker: size, overlap, token boundaries, empty input, Unicode.
- RRF: rank fusion order and tie handling.
- Score normalization: vector, keyword, rerank, final score.
- Authz predicates: tenant, ACL overlap, metadata visibility, write rules.
- Error mapping: domain error to HTTP status and machine code.
- Validation: empty ACL labels, unknown labels, oversized metadata.

No database and no model downloads in unit tests.

## 5. Backend Integration Tests

API and database:

- Login, logout, session expiry, tenant switch, CSRF.
- Invite create, accept, expire, replay.
- Member role and ACL changes, escalation denial.
- API key create, list, revoke, last-used, scope enforcement.
- Collection CRUD and embedding model change restrictions.
- Document upload, metadata visibility, ACL update restrictions, and hard-delete
  behavior in every ingestion state.
- Pagination, sorting allowlist, idempotency key behavior.
- Error envelopes and status codes.
- Observability summary role scoping, bounded windows, partial sections, worker
  staleness, and safe failure responses.
- Workspace settings safe-read allowlist, owner/admin mutation, CSRF, atomicity,
  audit behavior, and API-key/editor/viewer denial.
- REST search success/failure telemetry, bounded metadata, tenant/key identity,
  and query/content redaction.

Tenant isolation:

- Tenant A principal cannot read, mutate, search, or delete tenant B resources.
- Cross-tenant IDs return `404`.
- List endpoints omit cross-tenant resources.
- Audit rows are tenant-scoped.

RBAC:

- Every row in `docs/rbac-matrix.md` verification matrix has a test.
- Parametrize role × action to prevent gaps.
- Test `owner`/`admin` ACL no-bypass behavior.
- Test editor cannot broaden ACL or mutate hidden documents.
- Test metadata visibility does not grant chunk access.
- Test owner/admin deletion, editor ACL-contained deletion, viewer/API-key denial,
  missing/hidden/cross-tenant `404`, and missing-CSRF `403`.
- Test deletion audit success/denial redaction and rollback when audit or cleanup
  intent persistence fails.
- Test concurrent deletion, exactly-one cleanup intent, and no second success
  audit event after a committed delete.

## 6. Ingestion and Worker Tests

- Happy path for each supported format.
- Duplicate content hash returns existing document and no new job.
- ACL label subset enforcement at upload.
- Parse failure becomes `failed`, not partial `ready`.
- Embedding failure retries with backoff.
- Max attempts and permanent failure.
- Stale `processing` job is reclaimed.
- Two workers claim one job only once.
- Chunk writes are atomic.
- Reindex transitions `ready -> queued -> ready`.

Use a fake embedder for deterministic tests. Keep one slow test with the real
model.

Worker runtime and document cleanup:

- A failed child restarts independently, including when a replacement cannot
  start or failure reporting is delayed. Shutdown cancels pending restarts.
- Cleanup intents are isolated by tenant. Leases renew under pool saturation,
  expired claims can be reclaimed, and stale tokens cannot complete an intent.
- Cleanup retries use bounded backoff. Missing or shared objects complete
  safely, and a failed upload does not delete bytes reused by a concurrent upload.
- Worker failure reporting remains visible during backoff without exposing
  storage keys, document content, or secrets.
- Verify that deletion persists the cleanup intent atomically with document
  removal, fences late ingestion completion, and leaves failed cleanup intents
  retryable.

## 7. Retrieval Tests

Deterministic retrieval:

- Seed chunks with known vectors through a fake embedder.
- Test vector-only, keyword-only, and hybrid paths.
- Test RRF ordering.
- Test rerank on and off.
- Test `top_k` bounds and empty results.
- Test collection filter.
- Test citation fields resolve to real chunks.
- Test final score and component scores.

Security retrieval:

- ACL mismatch returns no chunks.
- Tenant mismatch returns no chunks.
- `owner`/`admin` without the ACL label cannot retrieve content.
- Metadata-visible document does not expose chunks.
- Filtered ANN does not leak disallowed chunks under selective filters.

Performance:

- Seed 10k chunks across tenants.
- Measure p95 for top-20 without rerank and with rerank.
- Run `EXPLAIN ANALYZE` and assert expected index usage where practical.
- Verify filtered HNSW behavior with selective ACL labels.

## 8. MCP Tests

HTTP transport:

- Missing, invalid, revoked, and expired keys are rejected.
- Invalid hashes, expired keys, and revoked keys produce sanitized denial audit events
  when the key identity is safely known.
- Scope enforcement for read and ingest.
- ACL enforcement matches REST.
- Tool list contains only the MVP tools.
- No administrative tools are exposed.
- Tool errors include code and request ID.
- Unknown tool fields return stable validation errors without protected work.
- Tenant cannot be supplied as a tool parameter.
- Successful tool calls and tool failures are audited without full document content.

stdio transport:

- Wrapper proxies to HTTP and never connects to the database.
- API key is read from the environment, not argv.
- Tool call and error passthrough.
- No secrets in process arguments or logs.

Schema parity:

- MCP tool fields match shared OpenAPI request and response components.
- Add `contracts/mcp-tools.yaml` only if code-level parity becomes unmanageable.

## 9. Contract Tests

- Redocly lint passes with zero errors.
- `make generate` succeeds.
- Generated Pydantic models import.
- Generated TypeScript compiles via `npm run typecheck`.
- If generated files are committed, assert a clean diff after generation.
- Every operation has `operationId`, security, examples, and error responses.
- Request schemas reject unknown fields.
- List and error envelopes match conventions.
- Breaking changes are detected by comparing exported components.

Optional later: Schemathesis property-based API tests.

## 10. Frontend Tests

Component tests:

- Loading, empty, error, and permission-denied states.
- Documents table, status badges, chunk inspector.
- Retrieval playground scores, citations, and filters.
- API key creation and one-time secret display.
- MCP connection snippets.
- API-key secret is not persisted by the client or rendered in generated snippets.
- Members and role controls.
- Forms validation and disabled states.
- Theme parity for light and dark tokens.

Mocking:

- Prefer mocking generated hooks with a test `QueryClient`.
- Add MSW only if network-level behavior needs coverage.
- Never duplicate API types in tests.

Accessibility:

- Keyboard navigation for dialogs, sheets, and menus.
- Focus management.
- Contrast checks in `/_design`.
- Add automated axe checks when tooling is installed.

E2E (Playwright):

- First-run setup.
- Invite acceptance.
- Upload and wait for `ready`.
- Search and inspect results.
- Create API key and copy MCP snippet.
- Role change and permission-denied path.
- Light and dark theme smoke.

## 11. Security Tests

Map each threat in `docs/security.md` to a test:

- Cross-tenant IDOR and list omission.
- ACL bypass and post-filter regression.
- Privilege escalation and metadata leak.
- CSRF and session rotation.
- API key revocation and scope denial.
- Invite replay and expiry.
- Upload size, MIME spoofing, archive bomb, path traversal filename.
- SQL injection in search and sort parameters.
- XSS rendering of chunk content.
- MCP auth bypass and tool scope.
- Audit event emission for admin actions and denials.
- Hard-delete authorization, CSRF, idempotent replay after deletion, cleanup
  outbox atomicity, shared-object safety, and worker fencing.
- Operational summary and worker heartbeat redaction and role-scope tests.
- Dependency, secret, and container scans.

## 12. Performance and Load Tests

MVP gates:

- Search p95 <= 800 ms for top-20 without rerank at 10k chunks/tenant.
- Search p95 <= 1.5 s with rerank at 10k chunks/tenant.
- Metadata API p95 <= 200 ms.
- Worker processes the fixture corpus within a defined budget.

Test dataset:

- 5 tenants.
- 1,000 documents.
- 10,000 chunks.
- Mixed ACL labels and collections.

Run nightly or before release, not on every PR.

## 13. Migration Tests

- `alembic upgrade head` from an empty database.
- `alembic check` detects no model drift.
- `vector` extension exists.
- HNSW index uses `vector_cosine_ops`.
- GIN index exists for `content_tsv`.
- Unique and partial indexes exist.
- Downgrade tested on a disposable database.
- Migration filenames follow the timestamp convention.

## 14. Failure Injection

Test explicit failure modes:

- Database unavailable during request.
- Model load failure at startup.
- Storage write and read failure.
- Parser crash or timeout.
- Worker crash mid-job.
- Revoked key during active session.
- Audit insert failure policy.

## 15. CI Gates

Pull request:

1. Contract lint and generation.
2. Backend lint and format check.
3. Backend unit and integration tests.
4. Frontend lint, typecheck, tests, build.
5. Security scans for dependencies and secrets.
6. Migration test.

Nightly:

1. Slow model tests.
2. E2E tests.
3. Performance tests.
4. Container scan.
5. Full security scan.

## 16. Coverage and Quality Gates

- Backend line coverage >= 85%.
- `auth-authorization`, retrieval, and ingestion scopes >= 90%.
- Frontend component coverage >= 75%.
- Coverage is a signal, not a substitute for the RBAC matrix.
- No merge with failing tests, lint, typecheck, or build.
- Flaky tests are quarantined with an issue and owner; no arbitrary sleeps.

Tooling: `pytest-cov`, `@vitest/coverage-v8`, and Playwright.

## 16.1 Code Review Evidence

- Security-sensitive changes require explicit tests for authentication, authorization,
  cross-tenant isolation, CSRF/session behavior, secret redaction, input limits, and
  failure paths as applicable.
- Review findings are ordered by blocker, high, medium, and low severity and include a
  file/line reference, impact, remediation, and verification evidence.
- A review that finds no issues must state that explicitly and list residual testing or
  deployment gaps.
- Style preferences are not review findings unless required by `AGENTS.md`, a constitution,
  or an enforced tool.

## 17. Local Commands

```bash
make lint
make test
make generate
make db-migrate-check
cd backend && uv run pytest -m "not slow"
cd backend && uv run pytest -m integration
cd backend && uv run pytest -m mcp
cd backend && uv run pytest -m slow
cd backend && uv run pytest -m performance tests/performance/test_release_retrieval.py -q
cd frontend && npm run test
cd frontend && npm run lint && npm run typecheck && npm run build
```

Integration and MCP tests require `TEST_DATABASE_URL`. Unit-only runs use
`uv run pytest -m unit`. `make test` requires the test database to be available.

## 18. Definition of Done

- Contract updated and regenerated when API behavior changes.
- Tests added for new behavior and every affected authorization rule.
- Loading, empty, error, and permission-denied states covered for UI work.
- Security impact assessed against `docs/security.md`.
- Audit events added for new admin or sensitive actions.
- `make lint` and `make test` pass.
- No secrets, real customer data, or credentials in fixtures.

## 19. Phase 7 Release Gates

Pull requests run contract generation, backend/frontend lint and tests,
PostgreSQL-backed migration checks, coverage thresholds, dependency scans,
Gitleaks, and filesystem Trivy scanning through `.github/workflows/ci.yml`.

The nightly/release workflow runs synthetic Playwright journeys, provisions and
smoke-tests the pinned embedding artifact, executes release-sized retrieval and
`EXPLAIN` tests, and builds/scans both production images.

Frontend E2E uses synthetic API responses only. Its artifact scan removes files
containing API keys, CSRF tokens, invitation tokens, or document content. Raw
security scan output remains visible; only the exact Pillow exception in
`security/dependency-exceptions.yaml` may be accepted.

Local E2E commands:

```sh
cd frontend && npm ci
cd frontend && npx playwright install chromium
cd frontend && npm run test:e2e
cd frontend && npm run test:e2e:artifacts
cd frontend && npm run test:coverage
```

The browser download and PostgreSQL/pgvector service are environment-dependent.
Do not replace them with in-memory or SQLite fixtures.

## 20. Resolved Release Decisions

- Playwright is the E2E tool; Vitest remains the frontend component-test tool.
- CI uses GitHub Actions PostgreSQL service containers with `pgvector/pgvector:pg16`.
- Generated files are committed and checked after `make generate`.
- Real model smoke tests and release-sized performance tests run nightly/release.
- Coverage thresholds are backend 85%, security scopes 90%, and frontend 75%.
- MCP request/response parity reuses the OpenAPI contract.
- Accessibility automation remains a follow-up when the required tooling is installed.
- Authentication tests use the repository's session and API-key fixtures.

## 20. Latest verification

Phase 7 verification recorded 346 backend tests passed with 1 real-model smoke
test skipped locally, 84 frontend tests passed, PostgreSQL migration checks,
non-slow integration checks, production image smoke checks, and generated-contract
parity. `npm audit` passed with zero findings; `pip-audit` contained only the
approved Pillow exception. Gitleaks and Trivy were unavailable locally and remain
release gaps. The change is archived at
`openspec/changes/archive/2026-12-29-phase-7-mvp-hardening/`.
