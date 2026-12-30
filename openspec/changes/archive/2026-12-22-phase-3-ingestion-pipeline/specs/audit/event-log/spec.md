# Spec Delta

## MODIFIED Requirements

### Requirement: Required authentication and administrative events

The system SHALL record successful and failed sign-in, sign-out, invite creation
and revocation, invite acceptance, role change, ACL label change, member removal,
ACL label creation, bootstrap, collection creation/update/deletion, accepted and
deduplicated document uploads, ingestion processing outcomes, retry and reindex
actions, chunk-access denials, and denied administrative or content actions.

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

#### Scenario: Ingestion outcome recorded

- **WHEN** a worker completes, retries, or permanently fails a document ingestion attempt
- **THEN** the system records the document, job outcome, attempt number, and sanitized error code when applicable

#### Scenario: Retry or reindex recorded

- **WHEN** an authorized principal retries or reindexes a document
- **THEN** the system records the actor, document target, requested transition, and result

#### Scenario: Chunk access denial recorded

- **WHEN** a principal is denied chunk access because of role, ACL, tenant, or document state policy
- **THEN** the system records a sanitized denied content action and returns no protected data

#### Scenario: Denied content action recorded

- **WHEN** a principal is denied collection or document access because of role, ACL, tenant, or validation policy
- **THEN** the system records a sanitized denied content action and returns no protected data

## ADDED Requirements

### Requirement: Ingestion audit metadata is bounded and redacted

Ingestion audit metadata SHALL contain identifiers, outcomes, attempt counts, and
stable error codes only. It MUST NOT contain document content, embedding vectors,
storage paths, model secrets, authorization data, or full parser exceptions.

#### Scenario: Worker failure is audited safely

- **WHEN** a worker records a parser or embedding failure
- **THEN** the audit event contains a stable code and bounded diagnostic metadata without protected content

#### Scenario: Chunk inspection is not logged with content

- **WHEN** a principal reads chunks
- **THEN** any related audit metadata contains identifiers and result counts but not chunk text or vectors
