# Tasks

## 1. Frontend

- [x] 1.1 Replace the Result text input with an accessible Select containing
  `All`, `ok`, `denied`, `failed`, and `error`; add tests that verify the
  options, that `All` omits the result parameter, and that a selected value is
  passed to `useListAuditEvents`. Verify with
  `cd frontend && npm run test -- src/features/audit/audit-page.test.tsx`.
- [x] 1.2 Add the Action searchable exact-value combobox and its supported
  action catalog in `frontend/src/features/audit/audit-filter-options.ts`,
  preserving cursor reset and exact selected-value submission; add tests for
  catalog completeness, keyboard/search selection, clearing an active filter
  while editing, no-match handling, unchanged exact Actor ID submission, and
  the existing loading/empty/error states. Verify with
  `cd frontend && npm run test -- src/features/audit/audit-page.test.tsx`.
- [x] 1.3 Verify the completed audit filter controls use generated API hooks and
  existing UI primitives without manual transport code or duplicated API
  types. Verify with `cd frontend && npm run lint && npm run typecheck &&
  npm run build`.

## 2. Verification

- [x] 2.1 Run contract generation and confirm no contract or generated-file
  changes are required: `make generate`.
- [x] 2.2 Run repository lint and tests and record the results: `make lint &&
  make test`.
- [x] 2.3 Run migration and dependency/security checks required by the
  repository and record their results: `cd backend && uv run alembic check`,
  `cd frontend && npm audit`, `cd backend && uv run pip-audit`, and
  `gitleaks detect --source . --redact`.
