# Authentication Delta

## ADDED Requirements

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

## MODIFIED Requirements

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
