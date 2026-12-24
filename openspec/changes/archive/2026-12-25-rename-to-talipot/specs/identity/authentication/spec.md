# Spec Delta

## MODIFIED Requirements

### Requirement: Secure session cookie

The session cookie MUST be named `talipot_session`, be `httpOnly`, `SameSite=Lax`,
and be `Secure` in production. Session and CSRF secrets MUST NOT appear in response
bodies or browser storage.

#### Scenario: Session cookie attributes

- **WHEN** a member signs in successfully
- **THEN** the response sets an `httpOnly` `talipot_session` cookie with `SameSite=Lax` and `Secure` enabled in production

#### Scenario: No token in client storage

- **WHEN** the console receives a successful sign-in response
- **THEN** it stores no session or CSRF secret in localStorage or sessionStorage

#### Scenario: Legacy session cookie is presented

- **WHEN** a request contains the retired `rag_session` cookie without a valid `talipot_session` cookie
- **THEN** the request is treated as unauthenticated and the member must sign in again
