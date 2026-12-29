# Spec Delta

## ADDED Requirements

### Requirement: Successful document deletion is audited

The system SHALL record a tenant-scoped audit event for every successful document
hard-delete without storing document content, raw storage paths, or secrets.

#### Scenario: Document deletion succeeds

- **WHEN** an owner, admin, or ACL-authorized editor deletes a document
- **THEN** the system records a `document.deleted` event with the actor, document resource identifier, result `ok`, request identifier, and collection identifier when available

#### Scenario: Document deletion is denied

- **WHEN** a viewer or ACL-ineligible editor attempts document deletion
- **THEN** the system records a sanitized denied content-action event when the actor and tenant are safely known and performs no deletion

#### Scenario: Deletion audit contains no protected data

- **WHEN** the system records a document deletion event
- **THEN** the event contains no document content, storage key, raw file bytes, credentials, tokens, or authorization data

#### Scenario: Required deletion audit persistence fails

- **WHEN** the successful deletion audit event cannot be persisted before the mutation commits
- **THEN** the deletion is rolled back, a generic failure is returned, and sanitized operational evidence is emitted
