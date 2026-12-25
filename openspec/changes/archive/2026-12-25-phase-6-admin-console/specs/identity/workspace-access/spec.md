# Spec Delta

## ADDED Requirements

### Requirement: Workspace settings are safely readable

Every authenticated member SHALL read workspace metadata and deployment settings
that are explicitly marked safe for console display.

#### Scenario: Viewer reads settings

- **WHEN** a viewer requests workspace settings
- **THEN** the response contains workspace metadata and safe read-only deployment
  configuration without credentials or protected operational data

#### Scenario: Anonymous requests settings

- **WHEN** an unauthenticated client requests workspace settings
- **THEN** the system returns `401` and no settings data

### Requirement: Workspace metadata mutation is administrator-only

Only `owner` and `admin` SHALL update editable workspace metadata. Editors,
viewers, and API-key principals MUST be denied.

#### Scenario: Admin updates workspace metadata

- **WHEN** an admin submits a valid workspace metadata update with a valid CSRF
  token
- **THEN** the system persists the update atomically and returns the committed
  workspace settings

#### Scenario: Editor attempts a settings update

- **WHEN** an editor submits a workspace metadata update
- **THEN** the system returns `403` and leaves workspace settings unchanged

#### Scenario: API key attempts a settings update

- **WHEN** an API key submits a workspace metadata update
- **THEN** the system returns `403` and performs no mutation

### Requirement: Workspace settings mutations are bounded and protected

Workspace settings updates SHALL reject unknown fields, enforce documented field
limits, require CSRF for cookie-authenticated mutations, and audit successful and
denied changes without storing secrets.

#### Scenario: Invalid workspace metadata is submitted

- **WHEN** a settings update contains an unknown or oversized field
- **THEN** the system returns a validation error and applies no state change

#### Scenario: Mutation lacks CSRF

- **WHEN** a browser session submits a settings mutation without a valid CSRF token
- **THEN** the system returns `403` and applies no state change

#### Scenario: Settings update succeeds

- **WHEN** an authorized owner or admin updates workspace metadata
- **THEN** the system records a tenant-scoped settings audit event after the
  committed values are validated

### Requirement: Deployment configuration remains read-only

The console settings surface MUST NOT provide a mutation path for environment-
configured embedding, storage, parser, worker, or rate-limit settings. Read-only
deployment settings are limited to the approved model identifiers and revisions,
embedding dimension, worker concurrency, upload/parser limits, ingestion retry
limits, and retrieval rate-limit values.

#### Scenario: Client attempts to change deployment configuration

- **WHEN** a client includes a deployment configuration field in a workspace
  settings mutation
- **THEN** the system rejects the field and does not change deployment behavior

#### Scenario: Safe deployment configuration is displayed

- **WHEN** an authenticated member reads settings
- **THEN** only bounded non-secret configuration values are returned as read-only
  information

#### Scenario: Sensitive deployment value is requested

- **WHEN** a client requests a storage path, database URL, model path, credential,
  authorization value, or other non-allowlisted deployment field
- **THEN** the response omits the field and does not reveal its value
