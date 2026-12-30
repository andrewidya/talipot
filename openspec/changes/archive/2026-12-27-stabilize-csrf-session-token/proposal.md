# Proposal

## Why

Cookie-authenticated mutations intermittently fail because `GET /v1/auth/csrf`
currently generates a new token and overwrites the session's CSRF hash on every
request. A reload, second tab, or concurrent CSRF fetch can therefore invalidate
the token held by another active console context, even though the session remains
valid.

The change will make CSRF issuance stable for the lifetime of a session while
preserving the existing session-bound validation, origin checks, in-memory client
storage, and rejection behavior for unsafe requests.

## What Changes

- **Modified**: derive a deterministic, cryptographically bound CSRF token from
  the authenticated session rather than rotating it on every CSRF read.
- **Modified**: make `GET /v1/auth/csrf` read-only with respect to the CSRF
  credential; repeated requests for one session return the same token.
- **Modified**: retain hashed-at-rest CSRF material without storing a plaintext
  CSRF secret in the database or browser storage. New sessions store the hash of
  the derived token, while legacy sessions retain their existing random-token
  hash during compatibility rollout; because the existing hash has no format
  marker, validation explicitly supports both the current derived token and a
  token whose hash matches the persisted value.
- **Clarified**: rotating `SESSION_SECRET` is not a session or CSRF revocation
  mechanism in this change. It may change newly fetched derived tokens, while
  persisted CSRF credentials remain valid until session revocation or expiry.
- **Modified**: preserve token invalidation across login session rotation,
  logout, revocation, and expiry because the token remains bound to the session.
- **Modified**: clarify the OpenAPI and authentication contract that CSRF
  issuance is session-bound, non-cacheable, and does not rotate a live session's
  token on repeated reads.
- **Added**: regression coverage for repeated fetches, reload/multi-context
  behavior, token separation between sessions, session rotation, invalid tokens,
  origin failures, and mutation protection.

Auto-refresh and automatic mutation retry after a CSRF error are explicitly not
part of this change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `identity/authentication`: make the session-bound CSRF token stable for the
  session lifetime while retaining CSRF enforcement for every
  cookie-authenticated state-changing request.

## Impact

### Contract

- `contracts/openapi.yaml` — clarify stable CSRF issuance and non-cacheable
  session-bound behavior; no new endpoint or response field.
- Generated API files — regenerate and verify; no hand edits are expected and
  generated diffs are expected only if contract metadata changes.

### Database / Migration

- No schema migration is expected. New sessions store a hash of the derived
  token; existing rows retain the legacy random-token hash and use the
  compatibility validation path.

### Backend

- `backend/talipot/core/security.py` — add the shared derivation/signing helper
  using the application secret and session-bound material.
- `backend/talipot/services/auth.py` — derive the token consistently at session
  creation and return the same value without rotating persisted state.
- `backend/talipot/api/v1/auth.py` — issue the stable token without mutating the
  session CSRF hash.
- `backend/talipot/api/deps.py` — verify the derived token remains compatible
  with existing origin and hash validation, if service changes require wiring.

### Frontend

- `frontend/src/features/auth/session-gate.tsx` — verify the existing in-memory
  lifecycle works with stable token issuance; avoid browser storage or token
  exposure changes.
- `frontend/src/lib/api-client.ts` — preserve in-memory header injection and
  session-expiry clearing without adding automatic retry behavior.

### Tests

- `backend/tests/test_auth.py` — stable-token, session separation, rotation,
  invalid-token, no-rotation, and mutation enforcement tests.
- `backend/tests/test_bearer_auth.py` and affected mutation/security tests —
  verify bearer behavior and cookie CSRF behavior remain unchanged.
- `frontend/src/features/auth/session-gate.test.tsx` and
  `frontend/src/lib/api-client.test.ts` — verify token loading, clearing, and
  in-memory injection behavior.
