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

The session cookie MUST be named `talipot_session`, be `httpOnly`, `SameSite=Lax`,
and `Secure` in production. Session and CSRF secrets MUST NOT appear in any
response body or browser storage. The dedicated authenticated CSRF issuance
endpoint MAY return the current CSRF token in its `no-store` response for
in-memory client use; the session secret MUST never be returned.

#### Scenario: Session cookie attributes

- **WHEN** a member signs in successfully
- **THEN** the response sets an `httpOnly` `talipot_session` cookie with `SameSite=Lax` and
  `Secure` enabled in production

#### Scenario: No token in client storage

- **WHEN** the console receives a successful sign-in response
- **THEN** it stores no session or CSRF secret in localStorage or sessionStorage

#### Scenario: Legacy session cookie is presented

- **WHEN** a request contains the retired `rag_session` cookie without a valid `talipot_session` cookie
- **THEN** the request is treated as unauthenticated and the member must sign in again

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

A valid, unexpired, unused invitation token and matching invited email SHALL allow the person to accept the invitation and obtain a session with the invited role and ACL labels. A new account sets its initial password. An existing account MUST prove identity with its current password, even if a session is present; acceptance MUST NOT update that account's password or profile.

#### Scenario: Valid invite accepted

- **WHEN** an invitee submits a valid invitation token and the required credentials for their account
- **THEN** the system creates the membership, marks the invitation accepted, and establishes an authenticated session

#### Scenario: Invite bound to role and labels

- **WHEN** an invitation was created with a role and ACL labels
- **THEN** the accepted membership receives exactly that role and those labels

#### Scenario: Invite email mismatch

- **WHEN** an invitee submits an email different from the invitation's email
- **THEN** the system rejects the acceptance and creates no membership or session

#### Scenario: Former member uses the current password

- **WHEN** an existing user with no active membership submits a valid invitation, matching email, and their current password
- **THEN** the system allows acceptance without requiring a prior session and preserves the account password and profile

#### Scenario: Existing invitee lacks the current password

- **WHEN** an existing account's current password is absent or incorrect, including when the browser has a valid session
- **THEN** the attempt cannot consume the invitation, create a membership or session, or change account data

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

### Requirement: Production authentication configuration fails closed

The system MUST refuse to start in production when required authentication secrets,
database configuration, API origins, or credentialed CORS origins are missing,
development defaults, unsafe, or untrusted.

#### Scenario: Missing production secret

- **WHEN** the application starts with production mode and a development or missing session secret
- **THEN** startup fails before serving requests

#### Scenario: Unsafe production origin

- **WHEN** production configuration contains a wildcard, non-HTTPS external API origin, or an origin outside the trusted allowlist
- **THEN** startup fails and no credentialed request is served

### Requirement: Authentication inputs and public work are bounded

The system MUST enforce maximum sizes and abuse limits for login and invitation acceptance inputs without revealing account or invitation existence.

#### Scenario: Oversized authentication input

- **WHEN** a public authentication request exceeds a configured input limit
- **THEN** the system rejects it before expensive password work and creates no session

#### Scenario: Repeated invitation acceptance attempts

- **WHEN** repeated public acceptance attempts exceed the configured abuse limit for an IP, token, or invited identity
- **THEN** the system returns a retryable generic error and performs no membership or session mutation

### Requirement: Authenticated client transitions clear prior identity state

The console MUST clear session-bound secrets and tenant-sensitive cached data when a session expires, a user signs in, or an invitation acceptance establishes a new session.

#### Scenario: Authenticated request receives 401

- **WHEN** an authenticated mutation receives a `401` response
- **THEN** the console clears the in-memory CSRF token, removes prior session-sensitive cache, and redirects to sign-in

#### Scenario: User changes identity

- **WHEN** a login or invitation acceptance succeeds after another session was previously loaded
- **THEN** the console does not render tenant data or authorization controls from the previous identity

### Requirement: Invitation bearer values are not retained by browser infrastructure

Invitation preview and acceptance responses MUST be non-cacheable and MUST prevent the one-time invitation value from being propagated through referrers or retained in the visible application URL after it is consumed.

#### Scenario: Invitation page loads

- **WHEN** a browser requests an invitation preview or acceptance page
- **THEN** the response uses `Cache-Control: no-store` and an appropriate referrer policy

#### Scenario: Invitation is accepted

- **WHEN** invitation acceptance succeeds
- **THEN** the console replaces the invitation URL before navigating to authenticated workspace content

### Requirement: Protected REST endpoints accept bearer API-key principals

Protected REST read and ingestion endpoints SHALL accept either the existing
session principal or a valid bearer API-key principal, while cookie-authenticated
mutations SHALL retain their CSRF requirement.

#### Scenario: REST request uses a valid API key

- **WHEN** a client calls a key-enabled protected endpoint with a valid bearer key
- **THEN** the endpoint uses the key principal's tenant, scopes, and ACL roles

#### Scenario: Cookie mutation remains CSRF-protected

- **WHEN** a browser session calls a state-changing endpoint without a valid CSRF token
- **THEN** the request is rejected exactly as before and no mutation occurs

#### Scenario: Bearer key calls a session-only route

- **WHEN** a valid bearer key calls members, labels, workspace, audit, or API-key management
- **THEN** the system returns `403` and performs no protected operation

#### Scenario: Both credential types are supplied

- **WHEN** a request contains both a session cookie and an `Authorization: Bearer` credential
- **THEN** the system rejects the ambiguous request without selecting either principal

### Requirement: Authentication failures do not disclose credential state

Bearer authentication failures SHALL use the standard generic unauthenticated
response and SHALL NOT reveal whether a key is unknown, expired, revoked, or from
another tenant.

#### Scenario: Invalid bearer value

- **WHEN** a client presents an invalid bearer value
- **THEN** the system returns `401` with the generic unauthenticated envelope

#### Scenario: Bearer parser receives an unsupported scheme

- **WHEN** a client presents a non-Bearer authorization scheme or malformed bearer value
- **THEN** the system returns the same generic `401` envelope without revealing parser state

### Requirement: Authenticated password change

Any signed-in member SHALL be able to change their own password in Account → Security by supplying their current password and a valid new password. The operation MUST validate the active console session, its CSRF proof, and the current password in the same transaction as the credential update, coordinated with session revocation and other credential changes. A successful change MUST invalidate all active reset links for that account.

#### Scenario: Member changes their own password

- **WHEN** a signed-in member submits the correct current password and a valid new password
- **THEN** the new password replaces the old password and any outstanding reset link for that account becomes unusable immediately

#### Scenario: Change is not authorized

- **WHEN** a request lacks a valid console session or CSRF token, uses an API key, or supplies an incorrect current password
- **THEN** the request is denied and the password, active reset link, and sessions remain unchanged

#### Scenario: A concurrent reset commits before the password change

- **WHEN** a reset commits after a password-change request begins but before it can update the credentials
- **THEN** a request using the pre-reset session or password is denied, and the reset password, token state, and sessions are not changed by that request

### Requirement: Single-use password reset links

The system SHALL issue a password reset link through an authorized console or emergency CLI flow. The reset secret MUST be stored only as a hash. A link MUST expire 15 minutes after issuance, be usable once, and be bound to one account. Successful issuance MUST replace any prior active link for that account across all issuance paths.

#### Scenario: A second link replaces the first

- **WHEN** an authorized issuer successfully creates a second link for an account
- **THEN** only the second link is usable, and issuance itself does not change the password or existing sessions

#### Scenario: Concurrent issuance for the same account

- **WHEN** two authorized issuance requests for one account run concurrently
- **THEN** at most one link remains usable after both requests finish

#### Scenario: Invalid link is rejected

- **WHEN** a reset attempt presents an unknown, revoked, replaced, already-used, or expired token, including at the 15-minute boundary
- **THEN** the system returns a generic invalid-link response and makes no change to credentials, sessions, or membership

### Requirement: Password reset confirmation

A holder of a valid reset link SHALL be able to choose a new password from the browser without a Talipot session. Confirmation MUST use the account bound to the token and MUST NOT create a session, change the profile or membership, or consume an invitation. V1 SHALL support manual link delivery and provide contact guidance from sign-in without a public issuance endpoint.

#### Scenario: User resets their password and signs in separately

- **WHEN** a user submits a valid link and an acceptable replacement password
- **THEN** the password changes and the link is consumed; the user must sign in separately if eligible, and profile and access data remain unchanged

#### Scenario: Concurrent confirmation attempts

- **WHEN** two confirmation requests try to use the same valid link at the same time
- **THEN** at most one commits and the other cannot change the password

#### Scenario: A reset confirmation page is opened

- **WHEN** a browser opens the link or previews the page
- **THEN** the link remains unused until a valid password is submitted, and the token does not reach browser storage, referrers, caches, or application logs

### Requirement: Atomic account credential mutation

The system SHALL revoke all pre-existing console sessions for the affected account when a password change or reset succeeds. The password update, required token state changes, session revocation, and audit write MUST commit atomically. The console MUST clear prior identity state and return to sign-in after successful credential mutation.

#### Scenario: Prior credentials no longer work

- **WHEN** password change or reset commits for an account with active sessions on multiple devices in the workspace
- **THEN** no old session remains usable and the prior password cannot establish a new session

#### Scenario: Required audit persistence fails

- **WHEN** the system cannot persist the required success audit event
- **THEN** the password, reset token state, and pre-existing sessions remain unchanged

### Requirement: Password replacement must differ from the current password

Authenticated password change and reset confirmation MUST reject a replacement that matches the account's current password. The check MUST use the credentials current at the point of mutation and take place after authorization and abuse checks. Rejection MUST use the standard password-policy error without disclosing which rule failed.

#### Scenario: Current password is submitted as the replacement

- **WHEN** an authorized password change or a confirmation with a valid reset link proposes the account's current password
- **THEN** the operation fails without changing credentials, changing reset link state, revoking sessions, or recording a success event

### Requirement: Password lifecycle abuse and disclosure controls

The system MUST bound password, token, and request sizes and rate-limit credential verification and public reset confirmation before expensive work. Error responses and logs MUST NOT disclose account state or credentials to unauthorized callers.

#### Scenario: Oversized or throttled request

- **WHEN** the request exceeds documented limits or the corresponding abuse budget
- **THEN** the system rejects it without changing the account, consuming a reset token, or performing expensive password work

### Requirement: Invitation preview and failed acceptance do not disclose account state

The invitee SHALL select whether to create an account or use an existing account. Preview, input validation, rate-limit responses, and failed acceptance MUST NOT disclose account existence. A wrong flow and incorrect current-password proof MUST produce the same generic HTTP status, error code, and message. This nondisclosure rule does not apply to a successfully completed acceptance.

#### Scenario: Invitation preview does not reveal account state

- **WHEN** an invitee opens a valid invitation, whether or not the invited email has an account
- **THEN** the preview exposes no account-existence flag or profile, and the console offers the same two choices without selecting a flow based on account state

#### Scenario: Account selection or credential proof fails

- **WHEN** a well-formed request selects account creation for an existing account, selects existing-account acceptance for an unknown account, or supplies an incorrect current password
- **THEN** the API returns the same HTTP status, generic error code, and message, the console gives no account-state hint, and the invitation, accounts, memberships, and sessions are unchanged
