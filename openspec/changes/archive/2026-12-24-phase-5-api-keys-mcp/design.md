# Design

## Context

See `proposal.md` for the motivation and scope. The current application already
has session-based principals, shared `Principal` authorization data, tenant- and
ACL-filtered retrieval services, database-backed rate limits, request IDs, and
append-only audit events. REST and MCP must use those same service boundaries.

The backend is contract-first and generated schemas must come from
`contracts/openapi.yaml`. The MCP adapter is a new boundary hosted by the existing
FastAPI application; it must not create a database or authorization path of its own.

## Goals / Non-Goals

**Goals:**

- Provide secure tenant-bound API keys with one-time secret disclosure and immediate revocation.
- Resolve sessions and API keys into one authorization context without weakening existing RBAC or ACL predicates.
- Expose the four approved MCP tools over Streamable HTTP and a stdio-to-HTTP proxy.
- Keep key lifecycle, MCP calls, denials, and rate limits observable and redacted.
- Preserve REST contract parity, cursor pagination, generic errors, and no-store behavior.

**Non-Goals:**

- OAuth, dynamic MCP client registration, or external identity providers.
- Direct stdio access to application services, PostgreSQL, or storage.
- Administrative MCP tools, resources, prompts, or a separate MCP data model.
- A dedicated API-key rotation endpoint or automatic key replacement workflow.

## Decisions

### One API-key model and one principal resolver

Add an `api_keys` table and an API-key service that parses the `rbk_<prefix>_<secret>`
token, looks up the public prefix, verifies the full token against an Argon2id hash,
checks expiry/revocation, and returns the tenant, key ID, scopes, and ACL roles.
The REST dependency layer will accept either the current session cookie or an
`Authorization: Bearer` key and will expose one principal shape to collections,
documents, chunks, retrieval, audit, and rate-limit code.

The key's system role is not a substitute for a human role. The shared principal
context carries `auth_type` (`session` or `api_key`), an optional `user_id`, an
optional `api_key_id`, tenant ID, ACL roles, and requested scopes. API-key
principals have no human RBAC role and are never accepted by generic
administrative role checks. Key authorization is limited by `read`/`ingest` scopes
and ACL labels; key principals cannot administer members, labels, settings, keys,
or audit data. `ingest` is persisted exactly as requested but has effective `read`
permission through one shared scope predicate.

Bearer authentication is accepted only on explicitly documented bearer-or-session
routes. Session-only routes reject bearer principals, and bearer-only MCP routes
reject sessions. A request containing both a session cookie and bearer credential
is rejected as ambiguous rather than selecting one silently.

The route matrix is: bearer-or-session for collection reads, document listing and
reads, chunk reads, search, document upload, and document reindex; session-only for
workspace, members, invitations, labels, audit, usage, API-key management, and MCP
connection info; bearer-only for `/mcp`. Cookie-authenticated mutations in the first
class retain CSRF, while bearer mutations use the bearer credential and never require
a CSRF token.

**Alternative considered:** Add separate API-key checks inside every endpoint.
Rejected because duplicated checks would make tenant and ACL enforcement drift and
would allow REST and MCP to disagree.

### Argon2id for API-key verification, SHA-256 only for lookup-safe identifiers

The full token is generated from a random 8-12 character alphanumeric prefix and
32 random bytes encoded as unpadded Base64URL. The database stores the public prefix
and an Argon2id hash of the complete `rbk_<prefix>_<secret>` token. The parser splits
only the fixed prefix segments so `_` inside the Base64URL secret remains valid.
The prefix is indexed for lookup but is not treated as a credential. Secrets, hashes,
authorization headers, and one-time responses are excluded from logs and audit
metadata.

**Alternative considered:** Reuse the existing SHA-256 helper used for session and
CSRF token lookup. Rejected because API keys are long-lived bearer credentials and
require memory-hard offline-attack resistance.

### SQL-level tenant and ACL enforcement remains mandatory

The existing query builders will receive the resolved key principal, not raw client
tenant or ACL values. Retrieval continues to include tenant and ACL-overlap
predicates before vector or keyword ranking. Document and chunk reads use the same
visibility predicates; metadata visibility never grants chunk access. `ingest_text`
validates that requested labels are a subset of the key ACL roles before invoking the
existing asynchronous ingestion service.

**Verification:** PostgreSQL integration tests with two tenants, disjoint ACL labels,
read and ingest keys, owner/admin sessions without matching ACL labels, and `EXPLAIN
ANALYZE` checks for representative retrieval queries.

### API contract and key lifecycle

Add session-only, CSRF-protected management operations:

- `POST /v1/api-keys`: create a key, accepting a bounded name, one or both scopes,
  ACL roles, and optional bounded expiry; return `201` with safe metadata and the
  full secret only in the first committed response.
- `GET /v1/api-keys`: list redacted key metadata with bounded cursor pagination and
  no secret, hash, credential, or other-tenant data.
- `DELETE /v1/api-keys/{key_id}`: revoke a key immediately and idempotently within
  the tenant, returning `204` for an existing local key and `404` for another tenant.
- `GET /v1/mcp/info`: return non-secret MCP endpoint and connection guidance for
  the console, including environment variable names but never a key value.

Creation supports the existing `Idempotency-Key` behavior. The idempotency record
stores only safe metadata and never the secret. The first committed response adds the
secret after the safe response has been persisted; an idempotent replay returns safe
metadata only. Concurrent retries wait for the committed safe response and never
reveal a second secret. Rotation is explicitly create-new, deploy, then revoke-old,
so clients can maintain overlap and avoid an accidental outage.

**Alternative considered:** A `POST /v1/api-keys/{id}/rotate` endpoint. Rejected for
the MVP because atomic revocation risks outages and overlapping rotation is already
expressed by the create and revoke operations.

### Official MCP Python SDK with a custom bearer verifier

Use the official MCP Python SDK pinned to `mcp==2.4.1`. The tested integration uses
`MCPServer`, `streamable_http_app()`, and `session_manager.run()` in the FastAPI
lifespan. Register only the four approved tools and mount the SDK's Streamable HTTP
ASGI app at `/mcp`; custom bearer verification remains outside the SDK's OAuth
defaults.

The MCP authentication adapter will use the same API-key service as REST. It will
translate the verified key principal into the SDK access context and pass that
context to tool handlers. It will not rely on anonymous defaults or assume the SDK's
OAuth-oriented defaults match the product's bearer-key model.

The stdio module will be a thin HTTP proxy. It reads `RAG_BRAIN_URL` and
`RAG_BRAIN_API_KEY` only from the environment, forwards MCP protocol traffic to
`/mcp`, and never imports the database session or domain persistence services.

**Alternative considered:** Standalone FastMCP. Rejected for this change because the
existing FastAPI host, custom bearer verification, shared principal context, and
explicit lifespan control benefit from the official SDK's mounted ASGI integration.

### Database and migration impact

Add `api_keys`:

- `id` UUID primary key.
- `tenant_id` UUID foreign key to `tenants`, cascading on tenant deletion.
- `name` bounded non-null text.
- `prefix` bounded non-null text with a global unique constraint for lookup.
- `secret_hash` non-null Argon2id string; never returned.
- `scopes` non-null text array constrained to `read` and `ingest`.
- `acl_roles` non-null text array with a non-empty constraint.
- `last_used_at` nullable timestamp.
- `expires_at` nullable timezone-aware timestamp.
- `revoked_at` nullable timezone-aware timestamp.
- Standard `created_at` and `updated_at` timestamps.

Add tenant-leading indexes for key listing and active-key lookup, plus the unique
prefix index. Store requested scopes exactly; scope checks treat `ingest` as also
having `read`. No pgvector column, operator class, HNSW index, GIN index, or distance
operator changes are needed.

**Verification:** Review the timestamped Alembic migration, run upgrade from an empty
database, `alembic check`, inspect constraints/indexes, and run a disposable
downgrade. Verify the model metadata matches the migration before integration.

### Authorization and audit boundaries

- Owners/admins with valid sessions may create, list, and revoke keys in their tenant.
- Editors/viewers and all API keys are denied key administration.
- A key with `read` can retrieve visible collections, documents, chunks, and search results.
- A key with `ingest` inherits read access and can upload documents or reindex a
  document through the documented paths; it cannot delete documents, retry failed
  ingestion, PATCH documents, or change ACLs after creation.
- All key and MCP reads/writes derive tenant identity from the authenticated principal.
- Read tools reject tenant and ACL parameters; `ingest_text` accepts ACL labels only
  after subset validation and uses the same bounded text, metadata, collection, and
  idempotency semantics defined by its tool contract.
- Owners/admins do not bypass content ACL filtering.

Key lifecycle and MCP calls use the append-only audit service. Audit metadata is
bounded to IDs, action/tool, result, request ID, latency, result count, and stable
error codes. Required audit failures roll back state-changing operations; denial
audit failures keep the denial enforced and emit sanitized operational evidence.

### Rate limiting, failure behavior, and response safety

Use the existing database-backed fixed-window limiter with explicit `key:<id>` and
`tenant:<id>` bucket identifiers. Consume the relevant key and tenant buckets before
embedding, ranking, ingestion, reindexing, or MCP tool execution. REST and MCP
rate-limit failures return `429` with `Retry-After`; search retains its
endpoint-specific limit. Authentication failures do not disclose credential state
and do not consume an authenticated key bucket.

All key management, MCP-info, search, document, and MCP responses, including errors,
are `Cache-Control: no-store`. Invalid credentials return generic `401`; scope
failures return generic `403`; cross-tenant resource IDs return `404`; dependency
failures return stable `503` or MCP tool errors. Request IDs are generated or
propagated consistently.

MCP tool inputs enforce REST-equivalent bounds before hashing, embedding, ranking,
persistence, or queueing: text uses the documented ingestion limit, metadata is
bounded to 8 KiB, labels to 64 entries of 64 characters, and pagination cursors and
limits use the shared bounded pagination schema.

### Frontend integration

Add `src/features/api-keys/` for the key table, creation dialog, one-time secret
reveal, copy action, revoke confirmation, expiry display, and loading/empty/error/
mutation-pending states. Add `src/features/mcp/` for connection guidance and
configuration snippets without embedding any API secret.

All data access uses generated hooks and types from `@/api/generated`; no manual
fetch calls or duplicated interfaces are permitted. Use existing shadcn/ui
primitives, add no custom modal primitive, render key values with the technical
monospace style, and ensure keyboard and screen-reader states are covered.

## Risks / Trade-offs

- [Long-lived bearer credential exposure] -> One-time display, Argon2id hashing, prefix-only lookup, no-store responses, redacted logs, immediate revocation, and secret-scanning tests.
- [Authorization drift between REST and MCP] -> One key resolver, shared services, shared policy predicates, and parity tests for every tool.
- [Selective ACL retrieval leakage] -> Keep tenant and ACL predicates in SQL before candidate ranking and test two-tenant selective queries.
- [MCP SDK authentication mismatch] -> Use the official SDK's custom verifier/middleware boundary, test missing/invalid/revoked/expired keys, and keep stdio on the HTTP path.
- [Rate-limit contention] -> Use separate key and tenant buckets with bounded keys and verify rollback/commit behavior under concurrent requests.
- [Idempotent secret replay ambiguity] -> Persist only safe response data and explicitly suppress secret re-disclosure on replay.
- [Contract/generated-client drift] -> Lint and regenerate after every OpenAPI change, then assert generated files are clean.
- [Migration failure] -> Review SQL manually, run empty-database upgrade, `alembic check`, and disposable downgrade before integration.
- [Frontend secret retention] -> Keep the secret in transient component state only, never query cache, storage, URL, analytics, or logs; test unmount and navigation behavior.
- [Ambiguous authentication source] -> Reject requests that contain both session and bearer credentials and test every route class explicitly.
- [MCP payload bypass] -> Validate tool payloads before domain work and cover oversized text, metadata, labels, cursors, and limits in protocol tests.

## Migration Plan

1. Add the OpenAPI schemas, exact API-key lifecycle operations, route security declarations,
   standard errors, no-store response headers, and MCP connection info contract.
2. Generate backend and frontend clients with `make generate`.
3. Apply the timestamped `api_keys` migration and verify upgrade, constraints, indexes, and downgrade on a disposable database.
4. Deploy the backend with API-key management, bearer resolution, MCP HTTP mount, and rate-limit configuration enabled.
5. Deploy the frontend API Keys and MCP Connections pages.
6. Create a key, validate REST and MCP read/ingest flows, then monitor `401`, `403`, `404`, `429`, MCP, and audit signals.

Rollback removes or disables the new routes and MCP mount while preserving the
existing session paths. Do not downgrade after keys have been issued without an
operational decision to revoke them first; a schema rollback would remove the key
records and invalidate all API-key credentials.

## Decisions Requiring User Approval

None. The API-key format, explicit non-administrative principal, requested-scope
storage with effective read for `ingest`, upload/reindex ingestion scope, official
MCP Python SDK, REST-shaped MCP payloads with cursor pagination, ambiguous mixed-auth
rejection, and create-new/revoke-old rotation flow are approved.
