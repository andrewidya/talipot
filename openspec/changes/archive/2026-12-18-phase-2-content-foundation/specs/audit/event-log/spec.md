# Spec Delta

## MODIFIED Requirements

### Requirement: Required authentication and administrative events

The system SHALL record successful and failed sign-in, sign-out, invite creation
and revocation, invite acceptance, role change, ACL label change, member removal,
ACL label creation, bootstrap, collection creation/update/deletion, accepted and
deduplicated document uploads, and denied administrative or content actions.

#### Scenario: Sign-in failure recorded

- **WHEN** a sign-in attempt fails
- **THEN** the system records a failure event with the actor identifier and result

#### Scenario: Member change recorded

- **WHEN** an owner changes a member's role
- **THEN** the system records the actor, target member, action, and result

#### Scenario: Denied admin action recorded

- **WHEN** an editor attempts to invite a member and is denied
- **THEN** the system records a denied administrative action

#### Scenario: Collection mutation recorded

- **WHEN** an authorized principal creates, updates, or deletes a collection
- **THEN** the system records the actor, collection target, action, and successful result

#### Scenario: New document upload recorded

- **WHEN** an authorized principal accepts a new document upload
- **THEN** the system records the actor, document target, collection target when available, and successful result without document content

#### Scenario: Duplicate document upload recorded

- **WHEN** an upload is deduplicated to an existing document
- **THEN** the system records a deduplicated content action without storing raw bytes or file content

#### Scenario: Denied content action recorded

- **WHEN** a principal is denied collection or document access because of role, ACL, tenant, or validation policy
- **THEN** the system records a sanitized denied content action and returns no protected data
