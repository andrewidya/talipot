# Spec Delta

## ADDED Requirements

### Requirement: API-key lifecycle events are audited
The system SHALL audit API-key creation, revocation, expiry-related denial, and
authorization denials with tenant, actor type, actor identifier, key identifier,
result, and request identifier when available.

#### Scenario: Key creation succeeds
- **WHEN** an owner or admin creates an API key
- **THEN** the system records a successful key-lifecycle event without the secret or hash

#### Scenario: Key request is denied
- **WHEN** an unauthorized member attempts a key lifecycle operation
- **THEN** the system records a sanitized denied administrative event

#### Scenario: API-key denial is audited
- **WHEN** an expired, revoked, or scope-denied API key reaches a protected operation
- **THEN** the system records a sanitized denial with `actor_type=api_key` and the key ID when it is safely known

### Requirement: MCP calls are audited without protected content
Every MCP tool call SHALL produce a tenant-scoped audit event containing the tool
name, key identifier, result, request identifier, and bounded latency or result
count metadata when available. It MUST NOT contain secrets or full document content.

#### Scenario: MCP tool succeeds
- **WHEN** an authenticated key completes an MCP tool call
- **THEN** the system records a sanitized success event with the tool and key identifiers

#### Scenario: MCP tool is denied
- **WHEN** a key lacks the required scope or ACL for an MCP tool
- **THEN** the system records a denied event and returns no protected data

### Requirement: API-key and MCP audit events remain tenant-scoped
API-key and MCP audit reads SHALL be restricted to the current tenant and SHALL
follow the existing owner/admin audit-read policy.

#### Scenario: Admin reads local integration events
- **WHEN** an admin filters audit events for API-key or MCP actions
- **THEN** the response contains only matching events from the current tenant

#### Scenario: Viewer reads integration events
- **WHEN** a viewer requests API-key or MCP audit events
- **THEN** the system returns `403` without event data
