# access-surface Specification

## Purpose

Exposes the authorized retrieval and text-ingestion services through MCP for
remote streamable HTTP clients and local stdio clients without creating a second
authorization or tenant-isolation path.

## Requirements

### Requirement: MCP streamable HTTP requires bearer authentication

The `/mcp` endpoint SHALL require a valid bearer API key for every protocol request
and SHALL reject anonymous, malformed, invalid, expired, or revoked credentials.

#### Scenario: Anonymous MCP request

- **WHEN** a client calls `/mcp` without a bearer key
- **THEN** the system returns an unauthenticated MCP/HTTP error and exposes no tool result

#### Scenario: Valid MCP key

- **WHEN** a client calls `/mcp` with a valid bearer key
- **THEN** the request runs under the key's tenant, scope, and ACL principal

#### Scenario: MCP request uses a session cookie

- **WHEN** a client calls `/mcp` with only a session cookie
- **THEN** the system rejects the request and exposes no tool result

### Requirement: MCP exposes only the MVP tools

The MCP server SHALL expose exactly `search_knowledge`, `get_document`,
`list_collections`, and `ingest_text` in the MVP, with no administrative tools.

#### Scenario: Tool discovery

- **WHEN** an authenticated client lists available tools
- **THEN** the response contains only the four documented MVP tools

#### Scenario: Administrative tool requested

- **WHEN** a client requests an administrative operation through MCP
- **THEN** the system reports that the tool is unavailable and performs no mutation

### Requirement: MCP read tools use tenant and ACL authorization

`search_knowledge`, `get_document`, and `list_collections` SHALL derive tenant
identity and ACL roles from the bearer key, reject client-supplied tenant or ACL
parameters, and use the same authorization services as REST.

#### Scenario: Read tool receives tenant input

- **WHEN** a client includes `tenant_id` or an ACL override in a read-tool request
- **THEN** the request is rejected and no data is returned

#### Scenario: Read tool crosses tenant boundary

- **WHEN** a key requests a collection or document outside its tenant
- **THEN** the tool returns a generic not-found result without cross-tenant data

### Requirement: Search MCP tool mirrors the REST search contract

`search_knowledge` SHALL accept the REST search fields and return the same bounded
ranked results, scores, citations, and empty-result behavior as `POST /v1/search`.

#### Scenario: MCP search succeeds

- **WHEN** an effective-read key submits a valid search query
- **THEN** the tool returns the authorized REST-equivalent search results and metadata

#### Scenario: MCP search is invalid

- **WHEN** a search query exceeds the REST contract bounds
- **THEN** the tool returns a stable validation error and performs no retrieval

#### Scenario: Search tool receives tenant or ACL input

- **WHEN** a client includes tenant or ACL override fields in `search_knowledge`
- **THEN** the tool returns a validation error and performs no retrieval

### Requirement: Document MCP tool returns ACL-filtered chunks

`get_document` SHALL return authorized document metadata and cursor-paginated chunks
using the same visibility and ready-state rules as the REST document surfaces.

#### Scenario: Document chunks are visible

- **WHEN** an effective-read key requests a visible ready document
- **THEN** the tool returns metadata and only SQL-authorized chunks with the next cursor

#### Scenario: Document chunks are hidden

- **WHEN** a key lacks ACL overlap with a document's chunks
- **THEN** the tool returns no protected chunk content and follows the REST not-found policy

### Requirement: Collection MCP tool is tenant-scoped

`list_collections` SHALL return only collections belonging to the key's tenant and
shall use the existing bounded collection response shape.

#### Scenario: Collections are listed

- **WHEN** an effective-read key calls `list_collections`
- **THEN** the response contains only current-tenant collections

### Requirement: Text ingestion MCP tool enforces ingest scope and ACL

`ingest_text` SHALL require the `ingest` scope, accept REST-equivalent text,
collection, metadata, and ACL fields, and permit only ACL labels held by the key.
It SHALL enqueue ingestion using the existing asynchronous document behavior.

#### Scenario: Text ingestion succeeds

- **WHEN** an ingest-scoped key supplies valid text, collection, and held ACL labels
- **THEN** the system creates a queued document and returns the REST-equivalent accepted response

#### Scenario: Text ingestion lacks scope

- **WHEN** a read-only key calls `ingest_text`
- **THEN** the tool returns a stable forbidden error and creates no document or job

#### Scenario: Text ingestion broadens ACL

- **WHEN** a key supplies a label outside its ACL roles
- **THEN** the tool returns a stable forbidden error and persists no document or job

#### Scenario: Text ingestion exceeds a tool bound

- **WHEN** `ingest_text` receives text beyond the documented ingestion limit, metadata over 8 KiB, more than 64 labels, or a label over 64 characters
- **THEN** the tool returns a validation error before hashing, persistence, embedding, or queueing

### Requirement: MCP tool payloads have explicit bounded schemas

Each MVP tool SHALL reject unknown fields and use the documented REST-equivalent
field types, required fields, pagination envelope, and bounded limits.

#### Scenario: Tool receives an unknown field

- **WHEN** a client includes a field outside the selected tool schema
- **THEN** the tool returns a stable validation error and performs no protected work

#### Scenario: Document tool paginates chunks

- **WHEN** `get_document` receives a valid cursor and bounded limit
- **THEN** it returns the REST-equivalent chunk page and opaque next cursor

### Requirement: MVP tool fields are explicitly defined

The four tools SHALL use these JSON fields: search uses `query`, optional
`collection_ids`, `top_k`, and `rerank`; document uses `document_id`, `cursor`, and
`limit`; collections uses `cursor` and `limit`; ingestion uses `text`,
`collection_id`, optional `title`, `metadata`, `acl_roles`, and `idempotency_key`.
Ingestion retries SHALL follow the idempotency contract.

#### Scenario: Ingestion retry uses an idempotency key

- **WHEN** `ingest_text` is retried with the same tenant-scoped `idempotency_key` and identical payload
- **THEN** the tool returns the original safe accepted result without creating a second document or job

#### Scenario: Ingestion retry references a hard-deleted document

- **WHEN** `ingest_text` is retried with the same unexpired tenant-scoped `idempotency_key` and identical payload after the document referenced by the stored result has been hard-deleted
- **THEN** the tool returns the generic `not_found` error without document or job data and creates no document, job, or raw object

#### Scenario: Tool omits a required field

- **WHEN** a tool request omits a required field such as `query`, `document_id`, or ingestion `text`
- **THEN** the tool returns a validation error and performs no protected work

### Requirement: MCP tool errors are stable and non-sensitive

MCP tool failures SHALL include a machine-readable code, generic message, and
request identifier, and SHALL omit SQL, stack traces, secrets, credentials, and
excluded document content.

#### Scenario: Protected service fails

- **WHEN** a tool dependency fails during execution
- **THEN** the tool returns a service-unavailable error with a request identifier and no internal details

#### Scenario: Tool error is serialized

- **WHEN** a tool rejects authentication, authorization, validation, not-found, rate-limit, or dependency failure
- **THEN** the response contains only the stable error code, generic message, request ID, and bounded details allowed by the REST error envelope

### Requirement: MCP responses are not cacheable

Every MCP success and error response SHALL include `Cache-Control: no-store` and
the existing request ID correlation header where the transport supports headers.

#### Scenario: MCP call succeeds

- **WHEN** an authenticated client completes any MVP tool call
- **THEN** the response is marked `no-store` and contains the propagated or generated request ID

### Requirement: The stdio wrapper proxies to HTTP only

The stdio entrypoint SHALL read `TALIPOT_URL` and `TALIPOT_API_KEY` from the
environment, proxy MCP calls to `/mcp`, and never connect directly to PostgreSQL,
storage, or application internals.

#### Scenario: Stdio client starts

- **WHEN** a local MCP client starts the stdio wrapper with the required environment
- **THEN** the wrapper proxies tool discovery and calls over HTTP using the bearer key

#### Scenario: API key is passed on the command line

- **WHEN** a client supplies the API key through process arguments instead of the environment
- **THEN** the wrapper does not accept or log the argument as a credential

#### Scenario: Legacy environment variables are supplied

- **WHEN** a client supplies only `RAG_BRAIN_URL` or `RAG_BRAIN_API_KEY`
- **THEN** the wrapper fails with a missing Talipot configuration error and does not start

### Requirement: MCP calls are audited and rate-limited

Every authenticated MCP tool call SHALL be rate-limited by key and tenant and SHALL
record the tool, key identifier, tenant, result count when available, latency, and
request identifier without recording secrets or full document content.

#### Scenario: Tool call succeeds

- **WHEN** an authenticated client completes a tool call
- **THEN** the system records a sanitized success audit event and returns the result

#### Scenario: Tool call exceeds rate limit

- **WHEN** a key or tenant exceeds the MCP limit
- **THEN** the system returns a retryable rate-limit error before tool execution
