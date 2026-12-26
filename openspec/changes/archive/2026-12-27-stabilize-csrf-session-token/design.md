# Design

## Context

The current authentication flow stores a hash in `sessions.csrf_hash`, but
`refresh_csrf()` generates a fresh random value and replaces that hash whenever
`GET /v1/auth/csrf` is called. The frontend keeps the returned value only in
module memory, so another tab or refetch can invalidate an otherwise valid
mutation token.

The existing security contract requires session-bound CSRF validation, hashed
secret persistence, `httpOnly` cookies, strict credentialed CORS, and rejection
before mutation. See `proposal.md` and the authentication delta spec for the
observable behavior.

## Goals / Non-Goals

**Goals:**

- Make CSRF issuance deterministic and stable for one active session.
- Preserve the existing cookie-session, origin, hashing, and generic error
  protections.
- Keep the endpoint non-cacheable and free of plaintext secret persistence.
- Allow active sessions created before deployment to transition without a schema
  migration or forced logout.
- Ensure session rotation, logout, and expiry continue to invalidate
  authorization.

**Non-Goals:**

- Automatic refresh-and-retry of failed mutations.
- Changing the CSRF response shape or adding browser storage.
- Replacing the existing origin validation or session authentication model.
- Adding CSP or other frontend response security headers.

## Decisions

### 1. Derive the issued token from the session binding

The issued token will be a versioned HMAC derived from the active session's
persisted `token_hash` and `SESSION_SECRET`, for example:

```text
csrf_token = HMAC-SHA256(SESSION_SECRET, "talipot-csrf:v1:" + token_hash)
```

The exact encoding remains URL-safe and bounded. The server will compare the
submitted token with the derived value using constant-time comparison. New
sessions will continue to persist only a hash representation; the plaintext
derived token is returned only through the authenticated, no-store CSRF endpoint
and remains in frontend memory.

HMAC derivation is chosen over storing an encrypted token because it requires no
new secret column or encryption-key lifecycle, is deterministic across API
workers sharing `SESSION_SECRET`, and naturally changes when a new session is
created. All API workers must share the same `SESSION_SECRET`. Rotating
`SESSION_SECRET` does not revoke session cookies or persisted CSRF credentials in
this change. A newly fetched token can change after rotation, but an already
issued token remains valid until session revocation or expiry.

### 2. Preserve legacy tokens during rollout

Existing sessions contain hashes of previously issued CSRF values. Because
`csrf_hash` is an untagged fixed-width SHA-256 value, the database does not
distinguish a legacy random-token hash from a hash of a derived token. While the
session remains active, validation will accept either:

1. the new derived token for the current session; or
2. a previously persisted token whose hash equals the stored `csrf_hash` (the
   legacy compatibility path).

`GET /v1/auth/csrf` will return only the new derived token and will not overwrite
the stored hash. This lets old browser contexts finish safely while new or
reloaded contexts converge on the stable token. New session creation will store
the hash of the derived token. Compatibility acceptance ends when the session is
revoked or expires. No database migration is required.

### 3. Make CSRF issuance read-only

The authentication endpoint will authenticate the current session, derive the
stable token, and return it with `Cache-Control: no-store`. It will not call a
rotating refresh operation, flush a new CSRF hash, or invalidate other browser
contexts. Authentication and origin checks for unsafe requests remain unchanged.

### 4. Keep the frontend contract unchanged

The existing `SessionGate` and Axios mutator will continue to load the token
after the session is established, keep it only in memory, add it to unsafe
requests, and clear it on session expiry or identity changes. No automatic
retry is added, so authorization `403` responses cannot be mistaken for CSRF
recovery and mutation duplication is avoided.

### 5. Contract and security boundaries

The endpoint remains session-only; bearer API keys cannot use it. The token is
never accepted from a query string, logged, stored in browser persistence, or
returned by `/auth/session`. Cookie mutations still require both an allowed
Origin/Referer-derived origin and a current session-bound token before the route
handler executes.

Verification will use backend tests for repeated reads, shared-session contexts,
session separation, legacy-token compatibility, session rotation, invalid
tokens, origin failures, and no-state-change-on-rejection. Frontend tests will
verify in-memory loading/clearing and header injection. Contract tests will
retain the session-only security and `no-store` assertions.

## Risks / Trade-offs

- **[Legacy token acceptance extends the old token's lifetime to session
  expiry]** → The legacy value was already the valid session-bound credential;
  it is accepted only with the same `httpOnly` session cookie and remains subject
  to origin checks. New contexts receive only the derived token.
- **[A process with a different `SESSION_SECRET` derives a different token]** →
  Production deployments must share the configured secret. Secret rotation is a
  deployment-level compatibility event: newly fetched tokens may change, but
  existing sessions and persisted CSRF credentials are not revoked by this
  change.
- **[A derived token is deterministic]** → It is bound to the high-entropy,
  server-validated session hash and is not a session cookie. It is still kept in
  memory and protected from cross-origin reads; XSS remains outside CSRF's
  threat boundary.
- **[Existing helper names imply rotation]** → Rename or refactor the helper to
  express stable derivation and add tests that prevent future code from
  reintroducing write-on-read token rotation.
- **[No automatic retry means a genuinely stale legacy client may see one
  rejection]** → The compatibility path avoids invalidating legacy tokens, while
  the selected scope deliberately leaves recovery retry for a separate change.

## Migration Plan

1. Deploy the backend derivation and compatibility validation.
2. Deploy or restart the frontend so new page loads consume the stable token.
3. Verify repeated `/v1/auth/csrf` calls return the same token and mutation
   failures no longer correlate with a second tab or reload.
4. Roll back the application code if needed; no database downgrade is required
   because the existing `csrf_hash` column and session rows remain compatible.

## Open Questions

None.
