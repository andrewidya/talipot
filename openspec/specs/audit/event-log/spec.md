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

The system SHALL record successful and failed sign-in, sign-out, invite creation and
revocation, invite acceptance, role change, ACL label change, member removal, ACL label
creation, bootstrap, and denied administrative actions.

#### Scenario: Sign-in failure recorded

- **WHEN** a sign-in attempt fails
- **THEN** the system records a failure event with the actor identifier and result

#### Scenario: Member change recorded

- **WHEN** an owner changes a member's role
- **THEN** the system records the actor, target member, action, and result

#### Scenario: Denied admin action recorded

- **WHEN** an editor attempts to invite a member and is denied
- **THEN** the system records a denied administrative action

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
API key secrets, authorization headers, or document content. Redacted values MUST be
replaced or omitted rather than stored in plaintext.

#### Scenario: Invite creation is redacted

- **WHEN** the system records an invite creation event
- **THEN** the event contains the invite identifier but not the invitation token

#### Scenario: Login failure is redacted

- **WHEN** the system records a failed sign-in
- **THEN** the event does not contain the submitted password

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
and date range, with bounded pagination. Filters MUST NOT widen tenant scope.

#### Scenario: Filter by result

- **WHEN** an admin filters audit events by `denied`
- **THEN** the system returns only denied events from the current workspace

#### Scenario: Filtering cannot cross tenants

- **WHEN** an admin supplies a tenant filter different from the session tenant
- **THEN** the system ignores the supplied tenant and returns only current-workspace
  events
