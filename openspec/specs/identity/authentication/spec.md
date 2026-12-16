# authentication Specification

## Purpose

Allows workspace members to establish, maintain, and end a secure console session,
and to accept one-time invitations without exposing credentials or enabling public
signup.

## Requirements

### Requirement: Email/password sign-in

The system SHALL authenticate a member with a valid workspace email and password and
return the authenticated session context. Invalid credentials MUST produce a generic
error that does not reveal whether the account exists.

#### Scenario: Valid credentials

- **WHEN** a member submits an existing email and correct password
- **THEN** the system creates a session, sets the session cookie, and returns the
  member's workspace, role, and ACL labels

#### Scenario: Invalid credentials

- **WHEN** a member submits a wrong password or unknown email
- **THEN** the system returns the same generic authentication error and creates no
  session

### Requirement: Secure session cookie

The session cookie MUST be `httpOnly`, `SameSite=Lax`, and `Secure` in production.
Session and CSRF secrets MUST NOT appear in response bodies or browser storage.

#### Scenario: Session cookie attributes

- **WHEN** a member signs in successfully
- **THEN** the response sets an `httpOnly` session cookie with `SameSite=Lax` and
  `Secure` enabled in production

#### Scenario: No token in client storage

- **WHEN** the console receives a successful sign-in response
- **THEN** it stores no session or CSRF secret in localStorage or sessionStorage

### Requirement: CSRF protection for unsafe requests

Every cookie-authenticated request that changes state MUST require a valid
session-bound CSRF token. A missing or invalid token MUST reject the request without
applying the change.

#### Scenario: Mutation without CSRF token

- **WHEN** an authenticated member submits a state-changing request without a CSRF
  token
- **THEN** the system returns `403` and makes no state change

#### Scenario: Mutation with a valid CSRF token

- **WHEN** an authenticated member submits a state-changing request with the current
  session's CSRF token
- **THEN** the system applies the authorized change

#### Scenario: Safe request without CSRF token

- **WHEN** an authenticated member sends a read-only request without a CSRF token
- **THEN** the system serves the request normally

### Requirement: Session rotation on sign-in

Each successful sign-in MUST issue a new session identifier. Any session identifier
presented before sign-in MUST NOT remain valid after the new session is established.

#### Scenario: Existing session is replaced

- **WHEN** a member signs in while presenting an existing session
- **THEN** the previous session is revoked and the new session is used for subsequent
  requests

### Requirement: Session expiry and logout

Sessions MUST expire after an idle timeout and an absolute lifetime. Logout MUST
revoke the server-side session immediately.

#### Scenario: Expired session

- **WHEN** a member uses a session past its idle or absolute expiry
- **THEN** the system returns `401` and the member must sign in again

#### Scenario: Logout

- **WHEN** an authenticated member signs out
- **THEN** the server revokes the session, clears the cookie, and later requests with
  the old cookie return `401`

### Requirement: Current session lookup

The system SHALL expose the current authenticated principal, workspace, role, and ACL
labels. The response MUST NOT include session tokens, CSRF tokens, password hashes, or
invite tokens.

#### Scenario: Authenticated lookup

- **WHEN** an authenticated member requests the current session
- **THEN** the system returns the member identity, workspace, role, and ACL labels

#### Scenario: Anonymous lookup

- **WHEN** a request without a valid session requests the current session
- **THEN** the system returns `401`

### Requirement: Login rate limiting

Failed sign-in attempts MUST be rate limited by IP address and account identifier.
When the limit is exceeded, the system MUST return a retryable error and MUST NOT
reveal whether the account exists.

#### Scenario: Login limit exceeded

- **WHEN** repeated failed sign-ins exceed the configured window limit
- **THEN** the system returns `429` with retry guidance and creates no session

#### Scenario: Successful sign-in after failures

- **WHEN** a member signs in successfully with valid credentials
- **THEN** the system creates a session and the failure counter no longer blocks that
  successful attempt

### Requirement: Invite acceptance creates access

A valid, unexpired, unused invitation token and matching invited email MUST allow the
person to accept the invitation, create the membership with the invited role and ACL
labels, and obtain an authenticated session.

#### Scenario: Valid invite accepted

- **WHEN** an invitee submits a valid invitation token
- **THEN** the system creates the membership, marks the invitation accepted, and
  establishes an authenticated session

#### Scenario: Invite bound to role and labels

- **WHEN** an invitation was created with a role and ACL labels
- **THEN** the accepted membership receives exactly that role and those labels

#### Scenario: Invite email mismatch

- **WHEN** an invitee submits an email different from the invitation's email
- **THEN** the system rejects the acceptance and creates no membership or session

### Requirement: Invalid invitation rejection

Expired, revoked, malformed, or already-used invitation tokens MUST be rejected
without creating a membership or session. The response MUST NOT reveal workspace or
member details.

#### Scenario: Replayed invitation

- **WHEN** an invitee submits a token that was already accepted
- **THEN** the system rejects the request and creates no new membership or session

#### Scenario: Expired invitation

- **WHEN** an invitee submits a token past its expiry
- **THEN** the system rejects the request with a generic invalid-invite error

### Requirement: No public signup

The system MUST NOT offer public account or workspace creation. Only a bootstrapped
owner or an accepted invitation MAY establish a member account.

#### Scenario: Unknown email cannot self-register

- **WHEN** an unauthenticated person attempts to create an account without an
  invitation
- **THEN** the system does not create a user, workspace, or session
