# Spec Delta

## ADDED Requirements

### Requirement: REST search activity is audited without query content

Every authenticated REST search request SHALL be represented by a tenant-scoped
audit event when audit storage succeeds. The event has bounded outcome metadata
and MUST omit query text and retrieved content. An audit write failure MUST emit
only sanitized operational evidence and MUST NOT fail the read request.

#### Scenario: REST search succeeds

- **WHEN** an authenticated principal completes a REST search
- **THEN** the system records the tenant, actor or key identifier, result, request
  identifier, bounded latency, result count, rerank state, and HTTP outcome

#### Scenario: REST search is rejected after authentication

- **WHEN** an authenticated REST search request fails validation, authorization,
  not-found, or rate-limit checks
- **THEN** the system records a sanitized failed search event with the stable
  error code and HTTP outcome without query text or protected content

#### Scenario: REST search dependency fails

- **WHEN** a REST search fails because a retrieval dependency is unavailable
- **THEN** the system records a sanitized failed search event with a stable error
  code, HTTP outcome, and no query text, SQL, model details, or document content

#### Scenario: Search audit metadata is inspected

- **WHEN** an owner or admin reads a search audit event
- **THEN** the event contains no submitted query, returned chunk text, embedding,
  authorization header, or API-key secret

### Requirement: Workspace settings lifecycle is audited

Successful and denied workspace settings mutations SHALL produce tenant-scoped
audit events that identify the actor, result, request, and bounded changed-field
metadata without storing credentials or protected configuration.

#### Scenario: Settings update succeeds

- **WHEN** an owner or admin commits an allowed workspace settings update
- **THEN** the system records a successful settings event with the workspace
  target and changed field names but not secret values

#### Scenario: Settings update is denied

- **WHEN** an editor, viewer, or API key attempts a workspace settings mutation
- **THEN** the system records a sanitized denied administrative event and applies
  no state change

#### Scenario: Settings audit persistence fails

- **WHEN** a required settings audit event cannot be persisted
- **THEN** the settings mutation is rolled back, a generic error is returned, and
  no protected request data is emitted
