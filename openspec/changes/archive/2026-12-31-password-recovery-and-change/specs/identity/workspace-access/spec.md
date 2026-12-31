# Workspace Access Delta

## ADDED Requirements

### Requirement: Manager-issued reset for active members

An authenticated owner or admin SHALL be able to issue a reset link from Members for an active member with a strictly lower role in the same workspace. Every issuance MUST require the issuer's current password and CSRF protection. The link MUST be disclosed only once to the authorized issuer for manual delivery.

#### Scenario: Authorized manager issues a link

- **WHEN** an admin targets an editor or viewer, or an owner targets an admin, editor, or viewer in the same workspace, and supplies their correct password
- **THEN** the console returns a copyable reset link for that account

#### Scenario: Target or issuer is ineligible

- **WHEN** an issuance targets the issuer, an equal or higher role, or an inactive member, or the issuer lacks the required session, CSRF token, role, or current password
- **THEN** the request is denied without exposing protected target data, changing any credential or session, or invalidating a previously issued link

### Requirement: Owner-issued reset for eligible returning members

An authenticated owner SHALL be able to issue a reset link from Pending invitations only for an existing account without an active membership in that workspace, with an active invitation and authoritative evidence of a last role below owner in that workspace. Each issuance MUST require the owner's current password and CSRF protection. The link MUST cease to be valid when the linked invitation is revoked, expires, or is accepted.

#### Scenario: Former member resets before accepting an invitation

- **WHEN** an owner verifies with their current password and issues a link for an eligible former member with an active invitation
- **THEN** the recipient can reset the password and subsequently use that password to accept the still-valid invitation

#### Scenario: Invitation is not proof of prior membership

- **WHEN** an admin attempts issuance, or an owner targets an invitation without matching last-role evidence for the account and workspace, with an owner as the last role, or without pending status
- **THEN** no reset link is issued; legacy accounts without sufficient evidence remain eligible for infrastructure recovery

#### Scenario: Linked invitation becomes invalid

- **WHEN** the linked invitation is revoked, expires, or is accepted before the reset link is confirmed
- **THEN** a confirmation attempt is rejected with no password, session, membership, or invitation mutation

### Requirement: Reset issuance target lookup is workspace-scoped

Both console issuance routes MUST resolve target IDs only within the authenticated principal's workspace. After issuer checks pass, a cross-tenant member or invitation ID MUST return the same generic `404` status, `not_found` code, and message as a missing ID.

#### Scenario: Member or invitation ID belongs to another workspace

- **WHEN** an otherwise authorized issuer submits a cross-tenant member ID to Members or a cross-tenant invitation ID to Pending invitations
- **THEN** the response matches the respective route's missing-ID response, discloses no target or tenant data, and neither issues a link nor changes a previously issued link

### Requirement: Console issuance uses current session and credential proof

Both console issuance routes MUST validate the issuer's active session, session-bound CSRF proof, and current password within the issuance transaction. Issuance MUST be coordinated with session revocation and issuer credential changes so previously accepted proof cannot authorize issuance after it becomes stale.

#### Scenario: Issuer credentials or session become invalid before issuance

- **WHEN** the issuer's password changes or their session is revoked before a concurrent issuance commits
- **THEN** issuance under the stale proof is denied, no link is returned, and any existing target link that would have been superseded remains unchanged by the denied request

### Requirement: Console reset links remain authorized

A console-issued reset link MUST remain bound to its issuer and workspace. A committed role or membership change that makes the issuer or target ineligible under the original issuance path MUST permanently invalidate the link in the same transaction. Issuance and confirmation MUST be coordinated with those changes so neither can commit using stale eligibility. These rules do not apply to emergency CLI links.

#### Scenario: A member reset loses eligibility

- **WHEN** the issuer loses the authority to reset the target, or the target leaves the workspace or is promoted to a role the issuer cannot reset
- **THEN** any affected Members reset link is invalid when the access change commits

#### Scenario: A returning-member reset loses eligibility

- **WHEN** the issuer ceases to be a workspace owner or the target ceases to qualify as a returning member
- **THEN** any affected Pending invitations reset link is invalid when the access change commits

#### Scenario: Access is restored

- **WHEN** a later role or membership change restores eligibility for a previously invalidated link
- **THEN** that link remains unusable; an eligible issuer must explicitly request a new link

#### Scenario: An access change commits before reset confirmation

- **WHEN** a change that removes eligibility commits before a concurrent confirmation
- **THEN** the confirmation returns the generic invalid-link response and does not change credentials, sessions, or membership

#### Scenario: An access change commits before reset issuance

- **WHEN** a change that removes eligibility commits before a concurrent issuance
- **THEN** the issuance is denied and returns no link

### Requirement: Durable former-member eligibility evidence

The system SHALL preserve the removed account, workspace, and role at removal for subsequent authorization decisions. Missing or incomplete historical evidence MUST NOT authorize invitation-based reset issuance.

#### Scenario: Evidence follows the latest membership removal

- **WHEN** a member is removed after this capability is enabled, including after previously rejoining
- **THEN** a subsequent invitation-based reset request is evaluated against the last committed removal for that account in that workspace

### Requirement: Emergency reset issuance by infrastructure operators

An infrastructure-authorized operator SHALL be able to issue a reset link for one existing account per CLI invocation without a Talipot session. The CLI MUST allow recovery for the sole owner and former members with insufficient role evidence. Application roles alone MUST NOT confer CLI access.

#### Scenario: No authorized console manager can sign in

- **WHEN** the sole owner is locked out and an authorized operator targets that account through the CLI
- **THEN** the operator receives a one-time link and the owner can reset in the browser without changing their role or membership

#### Scenario: CLI target does not exist

- **WHEN** an authorized operator requests a link for an email that does not identify an existing account
- **THEN** the command does not issue a link or create an account
