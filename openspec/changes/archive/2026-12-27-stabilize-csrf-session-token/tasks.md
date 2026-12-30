# Tasks

## 1. Contract

- [x] 1.1 Update `contracts/openapi.yaml` to document that `GET /v1/auth/csrf` returns a stable session-bound token, remains session-only, and is non-cacheable; extend `backend/tests/test_contract.py` for the unchanged response shape, session security, and `no-store` header, then run `make generate` and verify generated files are derived from the contract.

## 2. Backend

- [x] 2.1 Add a versioned HMAC-based CSRF derivation helper in `backend/talipot/core/security.py` bound to the persisted session token hash and `SESSION_SECRET`, add unit tests in `backend/tests/test_security.py` for determinism, session separation, tamper resistance, and constant-time-compatible verification, and verify with `cd backend && uv run pytest tests/test_security.py -q`.
- [x] 2.2 Update session creation and CSRF issuance in `backend/talipot/services/auth.py` and `backend/talipot/api/v1/auth.py` so the endpoint returns the derived token without rotating or flushing the CSRF credential; extend `backend/tests/test_auth.py` for repeated reads, unchanged persisted state, `no-store`, unauthenticated access, and session rotation behavior, then verify with `cd backend && uv run pytest tests/test_auth.py -q`.
- [x] 2.3 Update cookie-mutation validation in `backend/talipot/api/deps.py` to accept the current derived token while preserving legacy random-token compatibility, origin validation, API-key bypass behavior, generic `403` responses, and no mutation on rejection; add security tests covering valid/invalid/legacy tokens, cross-session tokens, missing/untrusted origins, and protected mutation failure paths, then verify with the affected backend test modules.

## 3. Frontend

- [x] 3.1 Verify the existing in-memory CSRF lifecycle in `frontend/src/features/auth/session-gate.tsx` and `frontend/src/lib/api-client.ts` requires no persistent-token or automatic-retry changes; add regression tests for token loading, repeated-token preservation, unsafe-request header injection, session-expiry clearing, and error states, then verify with `cd frontend && npm run test -- src/features/auth src/lib`.

## 4. Verification

- [x] 4.1 Run `make generate` and `npx @redocly/cli lint contracts/openapi.yaml`, and verify contract, generated-client, and generated-model parity.
- [x] 4.2 Run `make lint` and `make test`, and confirm CSRF security tests cover authentication, authorization denial, session separation, legacy compatibility, origin failures, and no-state-change rejection.
- [x] 4.3 Run `cd frontend && npm run build` and verify the production client builds with the unchanged in-memory CSRF transport.
- [x] 4.4 Run migration checks with `cd backend && uv run alembic check`; verify no schema migration is required and existing session rows remain compatible.
- [ ] 4.5 Run dependency and secret checks with `cd backend && uv run pip-audit`, `cd frontend && npm audit --audit-level=high`, and `gitleaks detect --no-banner`; verify no CSRF/session secret is persisted or logged.

> Verification note: `npm audit` and filesystem `gitleaks dir` passed. `pip-audit`
> reports `pillow 13.0.0` / `CVE-2026-137940` with no available fix version;
> this pre-existing transitive dependency remains a release follow-up.

## Workflow follow-up

- Archive the change after implementation and verification review pass.
- Integrate `feature/stabilize-csrf-session-token` into `develop`, then follow the repository integration flow.
