# Spec Delta

## ADDED Requirements

### Requirement: Protected REST endpoints accept bearer API-key principals
Protected REST read and ingestion endpoints SHALL accept either the existing
session principal or a valid bearer API-key principal, while cookie-authenticated
mutations SHALL retain their CSRF requirement.

#### Scenario: REST request uses a valid API key
- **WHEN** a client calls a key-enabled protected endpoint with a valid bearer key
- **THEN** the endpoint uses the key principal's tenant, scopes, and ACL roles

#### Scenario: Cookie mutation remains CSRF-protected
- **WHEN** a browser session calls a state-changing endpoint without a valid CSRF token
- **THEN** the request is rejected exactly as before and no mutation occurs

#### Scenario: Bearer key calls a session-only route
- **WHEN** a valid bearer key calls members, labels, workspace, audit, or API-key management
- **THEN** the system returns `403` and performs no protected operation

#### Scenario: Both credential types are supplied
- **WHEN** a request contains both a session cookie and an `Authorization: Bearer` credential
- **THEN** the system rejects the ambiguous request without selecting either principal

### Requirement: Authentication failures do not disclose credential state
Bearer authentication failures SHALL use the standard generic unauthenticated
response and SHALL NOT reveal whether a key is unknown, expired, revoked, or from
another tenant.

#### Scenario: Invalid bearer value
- **WHEN** a client presents an invalid bearer value
- **THEN** the system returns `401` with the generic unauthenticated envelope

#### Scenario: Bearer parser receives an unsupported scheme
- **WHEN** a client presents a non-Bearer authorization scheme or malformed bearer value
- **THEN** the system returns the same generic `401` envelope without revealing parser state
