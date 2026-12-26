# Spec Delta

## MODIFIED Requirements

### Requirement: Secure session cookie

The session cookie MUST be named `talipot_session`, be `httpOnly`, `SameSite=Lax`,
and `Secure` in production. Session and CSRF secrets MUST NOT appear in any
response body or browser storage. The dedicated authenticated CSRF issuance
endpoint MAY return the current CSRF token in its `no-store` response for
in-memory client use; the session secret MUST never be returned.

#### Scenario: Session cookie attributes

- **WHEN** a member signs in successfully
- **THEN** the response sets an `httpOnly` `talipot_session` cookie with
  `SameSite=Lax` and `Secure` enabled in production

#### Scenario: No token in client storage

- **WHEN** the console receives a successful sign-in response
- **THEN** it stores no session or CSRF secret in localStorage or sessionStorage

#### Scenario: Legacy session cookie is presented

- **WHEN** a request contains the retired `rag_session` cookie without a valid
  `talipot_session` cookie
- **THEN** the request is treated as unauthenticated and the member must sign in
  again

## ADDED Requirements

### Requirement: CSRF issuance is stable for an active session

The system SHALL return the same session-bound CSRF token for repeated
authenticated requests to the CSRF issuance endpoint during one active session
while `SESSION_SECRET` remains unchanged. Rotating `SESSION_SECRET` MAY cause
subsequent reads to return a new derived token, but MUST NOT revoke the session
cookie or persisted CSRF credential in this change. The endpoint MUST be
non-cacheable and MUST NOT rotate or invalidate the token as a side effect of a
read.

#### Scenario: Repeated CSRF reads preserve the token

- **WHEN** an authenticated session requests `/v1/auth/csrf` more than once
  without a `SESSION_SECRET` rotation between requests
- **THEN** every successful response returns the same CSRF token and the token
  remains valid for cookie-authenticated mutations

#### Scenario: CSRF read does not invalidate another client context

- **WHEN** two browser contexts use the same active session and one context
  requests `/v1/auth/csrf`
- **THEN** the other context's previously issued token remains valid for an
  authorized state-changing request

#### Scenario: Unauthenticated CSRF read

- **WHEN** a request without a valid session requests `/v1/auth/csrf`
- **THEN** the system returns `401` and does not disclose a CSRF token

### Requirement: CSRF tokens remain bound to session lifecycle

The system SHALL derive or sign each newly issued CSRF token from the active
session so that it cannot be used with another session. During the compatibility
rollout, the system MUST accept a previously persisted CSRF credential when its
hash matches the active session's persisted `csrf_hash`; this compatibility
acceptance ends when the session is revoked or expires. Session secrets MUST NOT
be stored as plaintext in persistence or browser storage.

#### Scenario: Tokens differ across sessions

- **WHEN** two members establish separate active sessions
- **THEN** each session receives a different CSRF token and a token from one
  session is rejected by the other session

#### Scenario: Session rotation invalidates the prior token

- **WHEN** a member signs in and the prior session is revoked and replaced
- **THEN** the prior session's CSRF token cannot authorize a mutation under the
  new session

#### Scenario: Invalid token remains rejected

- **WHEN** a cookie-authenticated mutation supplies a missing, altered, or
  session-mismatched CSRF token
- **THEN** the system returns `403` and performs no state change
