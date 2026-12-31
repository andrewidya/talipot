# event-log Specification

## Purpose

Provides an append-only record of authentication and administrative actions so owners
and admins can investigate tenant access changes and denials without exposing secrets
or document content. Anonymous authentication failures may be unscoped.

## Requirements

### Requirement: Append-only audit events

The system SHALL store audit events as append-only records. No API or console action
MUST update or delete an audit event.

#### Scenario: Audit read is read-only

- **WHEN** an owner views an audit event
- **THEN** no update or delete action is available for that event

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

### Requirement: Audit event fields

Each audit event MUST include an event identifier, timestamp, actor type, actor
identifier, action, resource type, resource identifier when present, result, request
identifier, IP address, and user agent when available. Tenant identifier is required
when the event is associated with a tenant and omitted only for anonymous events.

#### Scenario: Event contains trace fields

- **WHEN** the system records an authentication or administrative event
- **THEN** the event contains the timestamp, actor, action, result, and request
  identifier, plus tenant when the event is tenant-associated

#### Scenario: Unknown login has no tenant

- **WHEN** an unknown email produces a failed sign-in event
- **THEN** the event uses actor type `anonymous` and may omit tenant identifier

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

### Requirement: Audit read access

Only `owner` and `admin` SHALL read audit events. `editor` and `viewer` MUST be denied
without receiving event data. Reads MUST be limited to the principal's tenant.

#### Scenario: Admin reads audit

- **WHEN** an admin requests audit events for the current workspace
- **THEN** the system returns tenant-scoped events

#### Scenario: Viewer reads audit

- **WHEN** a viewer requests audit events
- **THEN** the system returns `403` and no event data

#### Scenario: Cross-tenant audit read

- **WHEN** an owner requests an audit event identifier from another workspace
- **THEN** the system returns `404`

### Requirement: Audit atomicity

A state-changing authentication or administrative action MUST NOT be committed if its
required audit event cannot be persisted.

#### Scenario: Audit persistence fails

- **WHEN** an authorized member change succeeds but the audit event cannot be stored
- **THEN** the system fails the request and does not apply the change

### Requirement: Audit filters and pagination

The audit read surface SHALL support filtering by actor, action, result, resource type,
and date range, with bounded pagination. Filters MUST NOT widen tenant scope. The Audit
Log console SHALL expose Result as a fixed-value selection, Action as a searchable
selection of every supported complete action value, and Actor ID as an exact-match
text filter.

#### Scenario: Filter by result

- **WHEN** an admin selects `denied` in the Result control
- **THEN** the system returns only denied events from the current workspace

#### Scenario: Result control lists known outcomes

- **WHEN** an admin opens the Result control
- **THEN** the available choices include `All`, `ok`, `denied`, `failed`, and `error`

#### Scenario: Clearing the result filter

- **WHEN** an admin selects `All` in the Result control
- **THEN** the audit request omits the result filter and events are not restricted by result

#### Scenario: Search and select an action

- **WHEN** an admin types into the Action control and selects an available action
- **THEN** the control submits the complete selected action value as the action filter

#### Scenario: Action catalog is complete

- **WHEN** an admin opens the Action control
- **THEN** it exposes every action value supported by the audit taxonomy, including
  the current `mcp.<tool>` actions, and exposes no incomplete action fragments as
  selectable values

#### Scenario: Typing an action fragment clears the active filter

- **WHEN** an admin edits the Action control with a fragment without selecting a complete action
- **THEN** the active action filter is cleared and the fragment is not submitted to the API

#### Scenario: Action search has no match

- **WHEN** an admin types an Action fragment that matches no supported action value
- **THEN** the control shows that no actions match and submits no action filter

#### Scenario: Audit filters are keyboard accessible

- **WHEN** an admin focuses, opens, navigates, selects, or clears Result and Action controls with a keyboard
- **THEN** the controls perform the same filter state changes as pointer interaction

#### Scenario: Actor ID remains exact-match

- **WHEN** an admin enters an Actor ID
- **THEN** the system returns only events whose actor identifier exactly equals the entered value

#### Scenario: Filtering cannot cross tenants

- **WHEN** an admin supplies a tenant filter different from the session tenant
- **THEN** the system ignores the supplied tenant and returns only current-workspace
  events

### Requirement: Audit persistence failures are observable without leaking secrets

When an audit write fails, the system MUST preserve the documented state-change or
denial behavior and emit sanitized operational evidence sufficient to detect and
diagnose the failure without recording credentials, tokens, or protected content.

#### Scenario: Required audit write fails during a mutation

- **WHEN** a state-changing authentication or administrative action cannot persist its required audit event
- **THEN** the action is rolled back, a generic failure is returned, and a sanitized failure signal is emitted

#### Scenario: Denial audit write fails

- **WHEN** a denied administrative action cannot persist its required audit event
- **THEN** the denial remains enforced and a sanitized operational failure signal is emitted

### Requirement: Audit storage is append-only at the database boundary

The deployed application database principal MUST be unable to update or delete audit
events through the application data path, and schema verification MUST detect a
violation of append-only behavior.

#### Scenario: Application attempts to mutate an audit event

- **WHEN** an application path attempts to update or delete an existing audit event
- **THEN** the database rejects the mutation and the original event remains unchanged

#### Scenario: Migration verification checks audit immutability

- **WHEN** the Phase 1 schema is upgraded on a disposable database
- **THEN** verification confirms the audit append-only constraint or privilege boundary is present

### Requirement: Audit action taxonomy remains requirement-complete

Audit records MUST distinguish role changes, ACL label changes, invitation actions, and
member removal sufficiently for authorized readers to identify the administrative action
that occurred.

#### Scenario: Role-only member change is recorded

- **WHEN** an authorized principal changes a member's role without changing labels
- **THEN** the audit event identifies a role-change action and its target

#### Scenario: ACL-only member change is recorded

- **WHEN** an authorized principal changes a member's ACL labels without changing role
- **THEN** the audit event identifies an ACL-change action and its target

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
