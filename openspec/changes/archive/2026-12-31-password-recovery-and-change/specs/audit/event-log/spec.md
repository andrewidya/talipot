# Audit Event Log Delta

## ADDED Requirements

### Requirement: Password lifecycle audit events

The system SHALL distinguish reset issuance, reset confirmation, and authenticated password change in the audit taxonomy. Successful issuance and password changes MUST be audited atomically. Denied console issuance from Members or Pending invitations MUST be audited as a denied administrative action when the actor and workspace are safely known. Events MUST identify the issuance path or actor as applicable and preserve tenant-scoped visibility.

#### Scenario: Reset link issuance is audited

- **WHEN** issuance succeeds from Members, Pending invitations, or the emergency CLI
- **THEN** the stored event identifies the issuance path, target, result, and request or operation identifier without recording the link

#### Scenario: Console issuance denial is audited

- **WHEN** console issuance is denied and the actor and workspace are safely known
- **THEN** the event records the actor, workspace, issuance path, denied result, and request identifier, without secrets or unresolved target data

#### Scenario: Denial audit cannot be persisted

- **WHEN** the system cannot persist a required console issuance denial event
- **THEN** the original denial response is preserved, no link is issued or changed, and a sanitized operational failure signal is emitted

#### Scenario: Credential change is audited

- **WHEN** a user successfully changes a password or confirms a reset
- **THEN** the stored success event distinguishes the two actions and includes no credential or bearer value

#### Scenario: Required audit write fails

- **WHEN** the required issuance or password mutation event cannot be stored
- **THEN** the operation fails without committing any change or returning a newly generated link

## MODIFIED Requirements

### Requirement: Audit redaction

Audit events MUST NOT contain passwords, session tokens, CSRF tokens, invite tokens,
password reset tokens or links, API key secrets, authorization headers, or document content.
Redacted values MUST be replaced or omitted rather than stored in plaintext.

#### Scenario: Invite creation is redacted

- **WHEN** the system records an invite creation event
- **THEN** the event contains the invite identifier but not the invitation token

#### Scenario: Login failure is redacted

- **WHEN** the system records a failed sign-in
- **THEN** the event does not contain the submitted password

#### Scenario: Password lifecycle events are redacted

- **WHEN** issuance, confirmation, password changes, or related denials are audited
- **THEN** the records omit raw links, reset secrets, credential hashes, and supplied passwords
