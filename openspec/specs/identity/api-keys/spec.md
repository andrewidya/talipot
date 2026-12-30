# api-keys Specification

## Purpose

Provides tenant-bound service credentials for external REST and MCP clients,
with least-privilege scopes, ACL restrictions, one-time secret disclosure, and
immediate revocation.

## Requirements

### Requirement: API keys are tenant-bound and administrator-managed

Only an `owner` or `admin` session SHALL create or revoke an API key, and every
key SHALL belong to the current tenant for its entire lifetime.

#### Scenario: Authorized key creation

- **WHEN** an owner or admin creates a key for the current tenant
- **THEN** the system creates a tenant-bound key and returns its safe metadata plus its secret once

#### Scenario: Editor attempts key creation

- **WHEN** an editor or viewer submits a key creation request
- **THEN** the system returns `403` and creates no key

### Requirement: API key secrets use the approved format and storage policy

Every key SHALL use `tlpt_<prefix>_<secret>`, where the prefix is 8 to 12 random
alphanumeric characters and the secret is 32 random bytes encoded as unpadded
Base64URL. Only a lookup-safe prefix and an Argon2id hash of the complete token
SHALL be persisted.

#### Scenario: Key secret is created

- **WHEN** an authorized key creation succeeds
- **THEN** the returned secret matches the `tlpt_` format and the database contains no recoverable full secret

#### Scenario: Key response is reused

- **WHEN** a client later reads or lists the key
- **THEN** the response contains the prefix and metadata but never the secret

#### Scenario: Secret contains a separator character

- **WHEN** a valid token contains `_` in its Base64URL secret segment
- **THEN** the parser treats it as part of the secret and verifies the complete token without truncation

#### Scenario: Legacy key is presented

- **WHEN** a client presents a key using the retired `rbk_` prefix
- **THEN** the system rejects it as unauthenticated and the client must create a new `tlpt_` key

### Requirement: API key scopes are bounded

An API key SHALL persist one or both of the requested scopes `read` and `ingest`.
The `ingest` scope SHALL have effective `read` permission, and no API key scope
SHALL authorize administrative workspace operations.

#### Scenario: Read key performs retrieval

- **WHEN** a key with `read` calls a read operation
- **THEN** the operation is authorized if tenant and ACL checks also pass

#### Scenario: Read key performs ingestion

- **WHEN** a key without `ingest` calls an ingestion mutation
- **THEN** the system returns `403` and performs no mutation

#### Scenario: Ingest scope inherits read without normalization

- **WHEN** a key is created with only the `ingest` scope
- **THEN** the stored and listed scopes remain `ingest` while read operations are authorized through effective scope evaluation

### Requirement: API-key principals are never human administrators

An API-key principal SHALL expose its authentication type and key identifier, but
SHALL NOT receive a human RBAC role or administrative authorization.

#### Scenario: API key reaches an administrative route

- **WHEN** an authenticated API key calls a member, label, settings, key-management, or audit-administration route
- **THEN** the system returns `403` and performs no administrative mutation or read

#### Scenario: API key identity is rate-limited

- **WHEN** a valid API key calls a protected route
- **THEN** the rate-limit identity includes the key ID and tenant ID rather than a human user ID

### Requirement: API key ACL roles are bounded at creation

The key's ACL roles SHALL be non-empty, valid labels in the current tenant, and a
subset of the creating member's effective ACL roles.

#### Scenario: Key uses held ACL labels

- **WHEN** an owner or admin creates a key using held, tenant-registered labels
- **THEN** the key is created with exactly those ACL roles

#### Scenario: Key broadens creator ACL

- **WHEN** a key request includes a valid label not held by the creating member
- **THEN** the system returns `403` and creates no key

### Requirement: API key bearer authentication resolves a tenant principal

The system SHALL resolve a bearer API key from the `Authorization` header to a
principal containing the tenant, key identifier, scopes, and ACL roles. Invalid,
expired, or revoked credentials SHALL produce the generic `401 unauthenticated`
error without revealing key state.

#### Scenario: Valid bearer key

- **WHEN** a request presents a valid, unexpired, non-revoked bearer key
- **THEN** the request receives the key's tenant, scopes, and ACL authorization context

#### Scenario: Revoked bearer key

- **WHEN** a request presents a revoked or expired key
- **THEN** the system returns `401` and performs no protected operation

### Requirement: API keys expire and revoke immediately

An optional key expiry SHALL be enforced on every authenticated request, and a
revocation SHALL prevent subsequent use immediately without an authorization cache.

#### Scenario: Key reaches expiry

- **WHEN** a client uses a key after its expiry timestamp
- **THEN** the system rejects the request with `401` and does not call the protected service

#### Scenario: Key is revoked

- **WHEN** an owner or admin revokes an active key
- **THEN** later REST and MCP requests using that key are rejected immediately

### Requirement: API key management responses are tenant-scoped and redacted

List, read, and revoke operations SHALL query by the authenticated session tenant,
return bounded key metadata, and never expose secrets, hashes, authorization
headers, or credentials from another tenant.

#### Scenario: Key list is tenant-scoped

- **WHEN** an owner or admin lists API keys
- **THEN** the response contains only keys belonging to the current tenant

#### Scenario: Cross-tenant key identifier is supplied

- **WHEN** a session uses a key identifier from another tenant
- **THEN** the system returns `404` without revealing the key's existence

### Requirement: API-key management has an explicit session contract

The management API SHALL expose `POST /v1/api-keys`, `GET /v1/api-keys`,
`DELETE /v1/api-keys/{key_id}`, and `GET /v1/mcp/info` as session-only,
CSRF-protected operations with bounded schemas and standard error envelopes.

#### Scenario: Key creation succeeds

- **WHEN** an owner or admin submits a valid create request
- **THEN** the system returns `201`, includes safe metadata and the secret once, and sets `Cache-Control: no-store`

#### Scenario: Key list is paginated

- **WHEN** an owner or admin lists keys with a valid cursor and bounded limit
- **THEN** the system returns the bounded pagination envelope without secrets or hashes

#### Scenario: Key mutation lacks CSRF

- **WHEN** a browser session creates or revokes a key without a valid CSRF token
- **THEN** the system returns `403` and performs no mutation

### Requirement: API key requests are rate-limited

Authenticated API-key requests SHALL be rate-limited by both key and tenant, with
the endpoint-specific limit applied before expensive protected work. Exceeded
requests SHALL return `429` with retry guidance.

#### Scenario: Key exceeds its limit

- **WHEN** a key exceeds the configured request window
- **THEN** the system returns `429` with `Retry-After` and performs no protected work

#### Scenario: Keys share a tenant limit

- **WHEN** multiple keys collectively exceed the tenant limit
- **THEN** further requests are rejected even if an individual key remains below its own limit

### Requirement: API key lifecycle actions are audited

Successful and denied key creation, listing of sensitive metadata, and revocation
SHALL produce tenant-scoped audit events that identify the key but never contain its
secret, hash, or authorization header.

#### Scenario: Key is revoked

- **WHEN** an authorized member revokes a key
- **THEN** the system records the key identifier, actor, tenant, result, and request identifier without the secret

#### Scenario: Key creation is denied

- **WHEN** an unauthorized member attempts to create a key
- **THEN** the system records a sanitized denied administrative action and creates no key
