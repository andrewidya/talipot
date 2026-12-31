# workspace-access Specification

## Purpose

Defines the workspace, membership, role, ACL label, invite, and tenant-isolation
behavior that controls who may administer a deployment and what access a member
receives.

## Requirements

### Requirement: Single workspace bootstrap

The system SHALL support exactly one workspace per deployment, created by an operator
bootstrap. The bootstrap MUST create the initial owner, the default `public` ACL label,
and any labels supplied by the operator.

#### Scenario: First bootstrap

- **WHEN** an operator runs the bootstrap with an owner email, password, and workspace
  name
- **THEN** the system creates one workspace, one owner, and the initial ACL labels

#### Scenario: Repeated bootstrap

- **WHEN** an operator runs bootstrap after a workspace already exists
- **THEN** the system does not create a second workspace and reports that bootstrap is
  already complete

### Requirement: Workspace summary visibility

Every authenticated member SHALL read the current workspace summary. The summary MUST
NOT expose credentials, sessions, invite tokens, or other tenants.

#### Scenario: Viewer reads workspace

- **WHEN** a viewer requests the current workspace summary
- **THEN** the system returns the workspace name and member-safe metadata

#### Scenario: Anonymous read

- **WHEN** an unauthenticated request asks for the workspace summary
- **THEN** the system returns `401`

### Requirement: Member administration authority

Only `owner` and `admin` SHALL list members, create or revoke invites, and change or
remove memberships. `editor` and `viewer` MUST be denied.

#### Scenario: Admin lists members

- **WHEN** an admin requests the member list
- **THEN** the system returns the workspace members

#### Scenario: Editor lists members

- **WHEN** an editor requests the member list
- **THEN** the system returns `403` and no member data

### Requirement: Role hierarchy and escalation guard

Roles SHALL be ordered `owner` > `admin` > `editor` > `viewer`. A principal MUST NOT
grant a role equal to or higher than its own, and MUST NOT grant `owner` through
invitation or role update.

#### Scenario: Admin invites editor

- **WHEN** an admin creates an invitation for the `editor` role
- **THEN** the system allows the invitation

#### Scenario: Admin invites admin

- **WHEN** an admin attempts to create an invitation for the `admin` role
- **THEN** the system returns `403` and creates no invitation

#### Scenario: Owner grants owner

- **WHEN** an owner attempts to change a member's role to `owner`
- **THEN** the system rejects the role assignment and leaves the role unchanged

### Requirement: Admin cannot manage owners

An admin MUST NOT change, remove, or revoke access for an owner. Only an owner MAY act
on another owner.

#### Scenario: Admin removes owner

- **WHEN** an admin attempts to remove an owner
- **THEN** the system returns `403` and the owner remains

### Requirement: Invitation creation constraints

An owner or admin SHALL create an invitation bound to the invited email, workspace,
role, ACL labels, and expiry. The invitation MUST carry at least one ACL label, MUST
NOT target an existing member, and MUST return its link only once.

#### Scenario: Valid invitation

- **WHEN** an owner creates an invitation for a new email with a role and ACL labels
- **THEN** the system stores a hashed token with an expiry and returns the one-time
  invitation link

#### Scenario: Existing member invited

- **WHEN** a member manager invites an email that already belongs to the workspace
- **THEN** the system rejects the invitation and creates no new invite

#### Scenario: Missing ACL labels

- **WHEN** a member manager creates an invitation without ACL labels
- **THEN** the system rejects the invitation with a validation error

#### Scenario: Email mismatch

- **WHEN** an invitee submits an email different from the invited email
- **THEN** the system rejects the acceptance and creates no membership or session

### Requirement: Invitation revocation

An owner or admin SHALL revoke an unaccepted invitation. After revocation, the token
MUST NOT create a membership or session.

#### Scenario: Revoked invite is rejected

- **WHEN** an invitee submits a token that an authorized member revoked
- **THEN** the system rejects the request and creates no membership or session

#### Scenario: Admin revokes a role it cannot grant

- **WHEN** an admin attempts to revoke an invitation for a role it cannot grant
- **THEN** the system returns `403` and the invitation remains usable

### Requirement: Member role and ACL updates

An authorized owner or admin SHALL change a member's role or ACL labels. The change
MUST take effect immediately and MUST revoke the affected member's active sessions.

#### Scenario: Role change takes effect

- **WHEN** an owner changes a member from editor to viewer
- **THEN** the member's existing sessions are revoked and later requests use the viewer
  role

#### Scenario: ACL labels change

- **WHEN** an authorized member manager changes a member's ACL labels
- **THEN** subsequent authorized requests use the new labels and the member's prior
  sessions are revoked

### Requirement: Member removal

An authorized owner or admin SHALL remove a non-owner member, and an owner SHALL
remove another owner when more than one owner exists. Removal MUST revoke the removed
member's sessions immediately.

#### Scenario: Admin removes editor

- **WHEN** an admin removes an editor
- **THEN** the membership is deleted, the editor's sessions are revoked, and the
  editor can no longer authenticate

#### Scenario: Last owner removal

- **WHEN** any principal attempts to remove the only owner
- **THEN** the system rejects the removal and the workspace keeps one owner

### Requirement: Last owner protection

The system MUST reject any role change or removal that would leave the workspace
without an owner.

#### Scenario: Last owner demoted

- **WHEN** the only owner attempts to change their own role to admin
- **THEN** the system rejects the change and the owner role remains

### Requirement: ACL label registry

The system SHALL maintain a tenant-global ACL label registry. Every member MAY list
labels, and only `owner` or `admin` MAY create labels. Labels MUST be non-empty,
normalized, and unique within the workspace.

#### Scenario: Create label

- **WHEN** an admin creates a new ACL label
- **THEN** the system stores the normalized label and returns it for member assignment

#### Scenario: Duplicate label

- **WHEN** an admin creates a label that already exists in the workspace
- **THEN** the system rejects the duplicate and keeps the existing label

#### Scenario: Viewer lists labels

- **WHEN** a viewer requests the ACL label list
- **THEN** the system returns the workspace labels

#### Scenario: Editor creates label

- **WHEN** an editor attempts to create an ACL label
- **THEN** the system returns `403` and creates no label

### Requirement: Tenant isolation

Every workspace read and write MUST use the tenant derived from the authenticated
principal. A resource identifier from another tenant MUST return the same `404` as a
missing resource.

#### Scenario: Cross-tenant member read

- **WHEN** a member requests a member identifier from another workspace
- **THEN** the system returns `404` and no member data

#### Scenario: Client-supplied tenant ignored

- **WHEN** a request supplies a tenant identifier different from the session's tenant
- **THEN** the system ignores the supplied value and operates only on the session tenant

### Requirement: Workspace administration collection limits are contract-consistent

Member and invitation collection endpoints MUST enforce the limits and pagination
semantics declared by the API contract, return a truthful continuation cursor, and
remain scoped to the authenticated tenant.

#### Scenario: Collection exceeds the declared limit

- **WHEN** an authorized manager requests a member or invitation collection with an invalid or oversized limit
- **THEN** the system rejects or clamps the request according to the contract and never returns more than the bounded page size

#### Scenario: More records remain

- **WHEN** a tenant-scoped collection has records beyond the returned page
- **THEN** the response includes a cursor that retrieves only the next page from the same tenant

### Requirement: Role controls reflect effective authority without replacing backend authorization

The console MUST expose only role and member actions that the current principal may perform, while the backend MUST continue to enforce the same authority and return no protected data on denial.

#### Scenario: Admin manages a member

- **WHEN** an admin opens member access controls
- **THEN** the console does not offer owner or admin grants and the backend rejects equivalent forged requests

#### Scenario: Last owner edits ACL labels

- **WHEN** the only owner changes a member's ACL labels without changing the owner role
- **THEN** the system permits the ACL-only update while continuing to reject demotion or removal that would leave no owner

### Requirement: Workspace administration inputs are resource-bounded

Workspace administration endpoints MUST bound collection sizes, label counts, label lengths, and invitation fields before database or expensive work.

#### Scenario: Oversized administration request

- **WHEN** a member or invitation mutation contains fields beyond the documented limits
- **THEN** the system returns a validation error and applies no state change

#### Scenario: Unauthorized manager request

- **WHEN** an editor or viewer submits a forged member or invitation mutation
- **THEN** the system returns `403` without returning protected workspace data or performing the mutation

### Requirement: Workspace settings are safely readable

Every authenticated member SHALL read workspace metadata and deployment settings
that are explicitly marked safe for console display.

#### Scenario: Viewer reads settings

- **WHEN** a viewer requests workspace settings
- **THEN** the response contains workspace metadata and safe read-only deployment
  configuration without credentials or protected operational data

#### Scenario: Anonymous requests settings

- **WHEN** an unauthenticated client requests workspace settings
- **THEN** the system returns `401` and no settings data

### Requirement: Workspace metadata mutation is administrator-only

Only `owner` and `admin` SHALL update editable workspace metadata. Editors,
viewers, and API-key principals MUST be denied.

#### Scenario: Admin updates workspace metadata

- **WHEN** an admin submits a valid workspace metadata update with a valid CSRF
  token
- **THEN** the system persists the update atomically and returns the committed
  workspace settings

#### Scenario: Editor attempts a settings update

- **WHEN** an editor submits a workspace metadata update
- **THEN** the system returns `403` and leaves workspace settings unchanged

#### Scenario: API key attempts a settings update

- **WHEN** an API key submits a workspace metadata update
- **THEN** the system returns `403` and performs no mutation

### Requirement: Workspace settings mutations are bounded and protected

Workspace settings updates SHALL reject unknown fields, enforce documented field
limits, require CSRF for cookie-authenticated mutations, and audit successful and
denied changes without storing secrets.

#### Scenario: Invalid workspace metadata is submitted

- **WHEN** a settings update contains an unknown or oversized field
- **THEN** the system returns a validation error and applies no state change

#### Scenario: Mutation lacks CSRF

- **WHEN** a browser session submits a settings mutation without a valid CSRF token
- **THEN** the system returns `403` and applies no state change

#### Scenario: Settings update succeeds

- **WHEN** an authorized owner or admin updates workspace metadata
- **THEN** the system records a tenant-scoped settings audit event after the
  committed values are validated

### Requirement: Deployment configuration remains read-only

The console settings surface MUST NOT provide a mutation path for environment-
configured embedding, storage, parser, worker, or rate-limit settings. Read-only
deployment settings are limited to the approved model identifiers and revisions,
embedding dimension, worker concurrency, upload/parser limits, ingestion retry
limits, and retrieval rate-limit values.

#### Scenario: Client attempts to change deployment configuration

- **WHEN** a client includes a deployment configuration field in a workspace
  settings mutation
- **THEN** the system rejects the field and does not change deployment behavior

#### Scenario: Safe deployment configuration is displayed

- **WHEN** an authenticated member reads settings
- **THEN** only bounded non-secret configuration values are returned as read-only
  information

#### Scenario: Sensitive deployment value is requested

- **WHEN** a client requests a storage path, database URL, model path, credential,
  authorization value, or other non-allowlisted deployment field
- **THEN** the response omits the field and does not reveal its value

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
