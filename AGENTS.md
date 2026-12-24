# AGENTS.md

Talipot RAG app: FastAPI/pgvector backend + React/Vite frontend, contract-first via OpenAPI.

## Layout
- `backend/` — FastAPI. Intended layers under `backend/talipot/`: `api/v1`, `core`, `models`,
  `schemas/generated`, `services`, `workers` (currently empty scaffold; only `main.py` exists).
- `frontend/` — React 19 + Vite 8 + Tailwind 4 + shadcn/ui (`base-nova`, uses `@base-ui/react`, not Radix).
- `contracts/openapi.yaml` — single source of truth for API and generated types (currently empty).
- `openspec/` — spec-driven changes/specs. Use the OpenSpec workflow for feature work.

## Branching and Worktrees
- `master` is the primary branch.
- `develop` is the integration branch for active feature development.
- Create feature branches from `develop` using the `feature/<slug>` naming pattern.
- Never implement feature work directly on `master` or `develop`.
- Every feature branch MUST use a dedicated worktree.
- Feature worktrees MUST be created at `../talipot-wt/<slug>` relative to the primary repository root.
- The primary worktree is reserved for inspection, repository administration, and branch/worktree management.
- One feature branch MUST be checked out in only one worktree.
- Keep the OpenSpec artifacts and implementation changes for a feature in the same feature worktree and branch.
- The expected integration flow is `feature/*` -> `develop` -> `master`.
- After integration, remove the feature worktree and delete the local feature branch.

## Codegen (the important command)
`make generate` runs the full pipeline; rerun after every edit to `contracts/openapi.yaml`:
1. `npx @redocly/cli lint contracts/openapi.yaml`
2. datamodel-codegen → `backend/talipot/schemas/generated/models.py`
3. orval → `frontend/src/api/generated/index.ts`

Never hand-edit those two generated files. Update the OpenAPI spec and regenerate instead.

## Backend (Python >=3.14, use `uv`)
- Setup: `cd backend && uv sync`
- Serve: `cd backend && uv run uvicorn talipot.main:app --reload` (entrypoint `talipot/main.py`, currently empty)
- Test: `cd backend && uv run pytest` (tests dir empty, no pytest config yet)
- Lint/format: `cd backend && uv run ruff check . && uv run ruff format .`

## Frontend (npm, lockfile committed)
- Setup: `cd frontend && npm install`
- Dev/build: `npm run dev`, `npm run build` (= `tsc -b && vite build`)
- Lint/typecheck: `npm run lint` (ESLint), `npm run typecheck` (`tsc -b`)

## Linting & pre-commit
- `make lint` runs Ruff (backend) + ESLint/tsc (frontend); `make lint-all` runs every pre-commit hook on all files.
- Git hooks are managed by `pre-commit`; install once with `make setup-precommit`.
- On `git commit`, hooks run Ruff lint+format on `backend/`, and ESLint+tsc on `frontend/`.
- Ruff config lives in `backend/pyproject.toml` (`[tool.ruff]`); hooks in `.pre-commit-config.yaml`.

## Code Quality & Readability
- Keep functions focused on one responsibility; prefer extracting helpers when a function mixes validation, persistence, authorization, and response construction.
- Prefer functions below 40 lines and React components below 120 lines. These are refactoring signals, not reasons to create arbitrary abstractions.
- Avoid nested ternaries, deeply nested control flow, and inline callbacks containing more than one meaningful operation.
- Use domain-specific names. Boolean names should use `is_`, `has_`, `can_`, or `should_`; avoid ambiguous names such as `data`, `item`, or `value` when the domain name is available.
- Use comments and docstrings to explain security, transaction, concurrency, or compatibility decisions. Do not comment obvious assignments or restate the code.
- Keep public service functions and endpoint handlers easy to scan: validate inputs, authorize, perform the operation, record required audit data, and return the result in that order.
- Use named prop types and named event handlers for non-trivial React components. Format multi-prop JSX and conditional rendering across multiple lines.
- Use generated API types and hooks instead of duplicate client interfaces or manual transport code. Generated API files and shadcn UI primitives are formatter/lint exceptions, not manual edit targets.
- New tests should describe observable behavior, use Arrange/Act/Assert structure, and avoid hiding the behavior under excessive fixture setup.
- Readability checks are enforced by Ruff, ESLint, TypeScript, Prettier, and pre-commit; warnings identify refactoring debt while correctness/security errors remain blocking.

## Security & Code Review Policy
- Treat authentication, authorization, tenant isolation, secrets, user-controlled content, file uploads, public endpoints, and database migrations as security-sensitive changes.
- MUST enforce tenant isolation and RBAC at the database query boundary; UI checks are not authorization.
- MUST NOT log passwords, cookies, session/CSRF/invitation tokens, API keys, full document content, or sensitive request bodies.
- MUST NOT store authentication secrets in browser storage or client bundles.
- MUST fail closed in production when required secrets, database URLs, CORS origins, or API origins are missing or unsafe.
- MUST apply input size limits, pagination limits, rate limits, and upload/parser limits to public or expensive operations.
- MUST return generic authentication and authorization errors without exposing account existence, tenant existence, SQL, stack traces, or secrets.
- MUST add security tests for changes affecting authentication, authorization, RBAC, tenant isolation, secrets, sessions, CSRF, public endpoints, or sensitive data.
- MUST keep contract, implementation, generated clients, and tests consistent; never hand-edit generated files.
- MUST include happy-path, authorization-failure, cross-tenant, empty-result, and failure-path tests for new behavior where applicable.
- Before merge, verification MUST include `make generate`, `make lint`, `make test`, frontend build, migration checks, dependency scanning, and secret scanning. CI MUST enforce these gates when tooling is available.

### Code Review Rules
- Findings are primary and MUST be listed before summaries or change descriptions.
- Order findings by severity and include the file path, line/reference, impact, and concrete remediation.
- Prioritize security flaws, data loss, authorization bypass, regressions, and missing tests over style preferences.
- Do not report a preference as a finding unless it is required by repository guidance or an enforced tool.
- Every security-sensitive behavior change MUST include test or command evidence in the review.
- If no findings are identified, state that explicitly and list residual testing or deployment gaps.

### Finding Severity
- **Blocker:** exploitable authentication/tenant bypass, secret exposure, data corruption, or an unsafe release blocker.
- **High:** significant security weakness, production fail-open behavior, or major functional regression.
- **Medium:** limited exploitability, missing defense in depth, or an important edge-case correctness issue.
- **Low:** maintainability, minor UX, or non-critical test/documentation gap.

## Gotchas
- `make generate` fails until `contracts/openapi.yaml` is non-empty (Redocly rejects it).
- Alembic is scaffolded but unwired: `alembic.ini` still has placeholder `sqlalchemy.url`,
  and `alembic/env.py` sets `target_metadata = None`. Wire DB URL + model metadata before
  `alembic revision --autogenerate` will work.
- Backend relies on pgvector + fastembed, so a Postgres/pgvector service and embedding setup
  are required for real functionality.
- Path alias: `@/*` → `frontend/src/*` (configured in `vite.config.ts` and `tsconfig`).
