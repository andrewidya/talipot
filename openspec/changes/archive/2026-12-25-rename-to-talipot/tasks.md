# Tasks

## 1. Contract

- [x] 1.1 Update `contracts/openapi.yaml` with `Talipot RAG` metadata, the `tlpt_` API-key pattern, and `TALIPOT_URL`/`TALIPOT_API_KEY` MCP configuration literals; verify `npx @redocly/cli lint contracts/openapi.yaml` passes.
- [x] 1.2 Regenerate backend and frontend contract artifacts with `make generate`; verify generated files contain only the new API-key pattern and Talipot environment literals and that no generated file is hand-edited.

## 2. Database and Alembic

- [x] 2.1 Update Compose, `.env.example`, backend database defaults, Makefile database commands, and active database instructions to use `talipot`, `talipot-db`, and `talipot_pgdata`; verify `docker compose config` renders the expected project, role, database, and volume names.
- [x] 2.2 Add a documented dump/restore procedure that preserves tenant, document, chunk, audit, and extension data while moving from the old database/role/volume names; verify the procedure includes backup validation, row-count checks, `alembic check`, retrieval smoke testing, and a non-destructive rollback path.
- [x] 2.3 Add database configuration tests for the Talipot default URL and naming contract; verify `cd backend && uv run pytest tests/test_database_configuration.py` passes.

## 3. Backend

- [x] 3.1 Rename `backend/app/` to `backend/talipot/` and update imports, module entrypoints, generated-schema paths, Makefile commands, backend package metadata, and active backend instructions; verify `cd backend && uv run python -m compileall talipot` and the worker/module import smoke checks pass.
- [x] 3.2 Update runtime branding identifiers, including FastAPI title, MCP names, bootstrap/worker descriptions, logger namespaces, session cookie, environment variables, and API-key parser/generator; verify targeted tests cover new-key acceptance, legacy-key rejection, cookie behavior, legacy-cookie rejection, new MCP environment acceptance, and legacy environment failure.
- [x] 3.3 Update backend tests and security assertions for the Talipot identifiers without weakening tenant/RBAC, secret-redaction, generic-error, or CSRF behavior; verify `cd backend && uv run pytest` passes.

## 4. Frontend

- [x] 4.1 Update the console brand to `Talipot RAG` in the sidebar, mobile navigation, topbar fallback, authentication pages, document title, frontend package metadata, and active frontend instructions; verify the affected component tests assert the new brand and `npm run test` passes.
- [x] 4.2 Update API-key and MCP connection UI snippets/tests to use `tlpt_` and `TALIPOT_*` values while preserving secret redaction and loading/empty/error behavior; verify `cd frontend && npm run lint && npm run typecheck && npm run test && npm run build` passes.

## 5. Documentation and Project Metadata

- [x] 5.1 Update active README, architecture, product, security, design system, design tokens, roadmap, state matrix, wireframes, backend/frontend READMEs, root/backend/frontend AGENTS, and OpenSpec configuration to use Talipot identifiers; verify tracked-file search finds no unintended old active branding or runtime identifiers outside migration/legacy-regression examples and `openspec/changes/archive/`.
- [x] 5.2 Update active examples and test fixtures for `TALIPOT_*`, `talipot_session`, `tlpt_`, and `talipot.*` without changing archived OpenSpec files; verify all active examples match the contract and runtime parser.

## 6. Verification

- [x] 6.1 Run the complete verification gate: `make generate`, `make lint`, `make test`, `cd frontend && npm run build`, `cd backend && uv run alembic check`, dependency scanning when available, and secret scanning when available; record command results and resolve failures.
- [x] 6.2 Run a final stale-reference and namespace audit covering source, tests, generated files, configuration, and active docs; verify only approved legacy-regression scenarios, migration instructions, and archived OpenSpec history contain the old identifiers and all Python imports resolve through `talipot`.

## Workflow follow-up

- Rename the primary repository directory from `rag_brain` to `talipot` after this feature branch is integrated, then verify the repository root and worktree policy paths from the new location.
- Preserve the old database dump/volume until post-migration verification is complete; remove it only as an explicit operator action.
