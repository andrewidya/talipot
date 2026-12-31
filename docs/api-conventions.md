# API Conventions

Status: Active
Last updated: 2026-12-29
Related: `contracts/openapi.yaml`, `docs/architecture.md`, `docs/rbac-matrix.md`

## 1. Principles

- Contract-first: `contracts/openapi.yaml` is the source of truth.
- REST for management and retrieval; MCP for agent tools.
- Tenant identity comes from the authenticated principal.
- Deny by default.
- Stable machine-readable error codes.
- Generated clients are never hand-edited.

## 2. Base Path and Versioning

- REST base path: `/v1`.
- MCP endpoint: `/mcp`.
- Health endpoints are unversioned: `/healthz`, `/readyz`.
- OpenAPI version: `3.1.0`.
- `info.version` uses semver for the contract.
- Breaking changes require a new path major version.
- Additive changes are allowed in `v1`.
- Deprecations use `Deprecation` and `Sunset` headers.

## 3. Authentication

| Client | Scheme | Notes |
|---|---|---|
| Admin UI | `sessionCookie` | httpOnly cookie plus CSRF header |
| API client | `bearerApiKey` | `Authorization: Bearer <key>` |
| MCP client | `bearerApiKey` | Same key model, MCP scopes |

Rules:

- Tenant is derived from the session or key; never from body or query.
- No `X-Tenant-ID` header.
- API keys are never accepted in query strings.
- Read endpoints never accept `acl_roles`.
- Cookie-authenticated mutations require `X-CSRF-Token`.
- The MVP provisions one workspace per deployment and has no tenant-switching endpoint.
- API key format: `tlpt_<prefix>_<secret>`; only the prefix and Argon2id hash are
  persisted. The full secret is returned only by successful creation.

## 4. Resource and Field Conventions

- Resource paths use plural nouns and `snake_case`.
- Foreign keys use `<resource>_id`.
- IDs are UUID strings.
- Timestamps are RFC 3339 UTC with `Z`.
- Server sets `created_at` and `updated_at`; clients cannot set them.
- Enums are lowercase `snake_case`.
- Omitted fields are unchanged in `PATCH`.
- Explicit `null` clears a nullable field; empty array clears an array.
- Request bodies reject unknown fields.
- Response bodies tolerate additive fields.
- `metadata` is a JSON object with an 8 KB serialized limit.
- Document metadata visibility follows ACL for `editor`/`viewer`.
  `owner`/`admin` may read all metadata for administration.

## 5. Endpoint Map

Auth and invitations:

| Method | Path | Auth |
|---|---|---|
| POST | `/v1/auth/login` | Public |
| POST | `/v1/auth/logout` | Session + CSRF |
| POST | `/v1/auth/password` | Session + CSRF |
| POST | `/v1/password-reset/confirm` | Public reset token |
| GET | `/v1/auth/session` | Session |
| GET | `/v1/invitations/{token}` | Public |
| POST | `/v1/invitations/{token}/accept` | Public invitation token and explicit flow |
| POST | `/v1/invitations/{invitation_id}` | Session + CSRF |

Workspace and access:

| Method | Path | Auth |
|---|---|---|
| GET | `/v1/workspace` | Session |
| GET | `/v1/workspace/settings` | Session |
| PATCH | `/v1/workspace/settings` | Session + CSRF |
| GET | `/v1/members` | Session |
| PATCH, DELETE | `/v1/members/{user_id}` | Session + CSRF |
| POST | `/v1/members/{user_id}/password-reset` | Session + CSRF |
| GET, POST | `/v1/invitations` | Session |
| DELETE | `/v1/invitations/{invitation_id}` | Session + CSRF |
| GET, POST | `/v1/acl-labels` | Session |
| DELETE | `/v1/acl-labels/{name}` | Session |

Knowledge:

| Method | Path | Auth |
|---|---|---|
| GET | `/v1/collections` | Session or API key (`read`) |
| POST | `/v1/collections` | Session |
| GET | `/v1/collections/{collection_id}` | Session or API key (`read`) |
| PATCH, DELETE | `/v1/collections/{collection_id}` | Session |
| GET | `/v1/documents` | Session or API key (`read`) |
| POST | `/v1/documents` | Session or API key (`ingest`) |
| GET | `/v1/documents/{document_id}` | Session or API key (`read`) |
| PATCH | `/v1/documents/{document_id}` | Session or API key (`ingest`) |
| DELETE | `/v1/documents/{document_id}` | Session |
| PUT | `/v1/documents/{document_id}/acl` | Session |
| POST | `/v1/documents/{document_id}/reindex` | Session or API key (`ingest`) |
| GET | `/v1/documents/{document_id}/chunks` | Session or API key (`read`) |
| POST | `/v1/search` | Session or API key (`read`) |

Operations:

| Method | Path | Auth |
|---|---|---|
| GET, POST | `/v1/api-keys` | Session |
| DELETE | `/v1/api-keys/{key_id}` | Session |
| GET | `/v1/mcp/info` | Session |
| GET | `/v1/audit-events` | Session |
| GET | `/v1/observability/summary` | Session |

MCP:

| Method | Path | Auth |
|---|---|---|
| POST, GET | `/mcp` | Bearer API key |

## 6. Response Shapes

Single resource:

```json
{
  "id": "018f...",
  "created_at": "2026-12-16T10:00:00Z"
}
```

List:

```json
{
  "items": [],
  "next_cursor": null
}
```

Error:

```json
{
  "error": {
    "code": "forbidden",
    "message": "You do not have permission to perform this action.",
    "details": [],
    "request_id": "req_..."
  }
}
```

Accepted asynchronous operation:

```json
{
  "id": "018f...",
  "status": "queued"
}
```

Headers:

- `Location` for created or accepted resources.
- `X-Request-ID` on every response.
- `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset`.
- `Cache-Control: no-store` on password recovery, session, audit, invitation, search,
  observability, workspace-settings, API-key, and MCP responses.

Observability and settings:

- The observability summary accepts only `1h`, `24h`, `7d`, or `30d`; omitted
  windows default to `24h`.
- The summary is session-only and derives tenant identity from the authenticated
  principal.
- Workspace settings expose only the approved safe deployment allowlist.
- Settings updates accept only the editable workspace name and require CSRF for
  cookie-authenticated mutations.

## 7. Status Codes and Error Codes

| Status | Meaning | Machine code |
|---|---|---|
| 400 | Malformed request | `bad_request` |
| 401 | Missing or invalid credentials | `unauthenticated` |
| 403 | Authenticated but denied | `forbidden` |
| 404 | Not found or cross-tenant | `not_found` |
| 409 | Conflict or idempotency mismatch | `conflict` |
| 410 | Expired or consumed invitation | `gone` |
| 413 | Upload too large | `payload_too_large` |
| 415 | Unsupported media type | `unsupported_media_type` |
| 422 | Validation failure | `validation_error` |
| 429 | Rate limited | `rate_limited` |
| 500 | Internal error | `internal_error` |
| 503 | Dependency unavailable | `service_unavailable` |

Domain codes:

- `document_not_ready`
- `ingest_failed`
- `acl_label_unknown`
- `acl_broadening_denied`
- `invalid_cursor`
- `invite_expired`
- `invite_consumed`
- `key_revoked`
- `session_expired`
- `invalid_reset_link`
- `password_policy`

Validation errors put field-level details in `error.details`.

## 8. Pagination, Filtering, Sorting

- Query parameters: `limit` and `cursor`.
- `limit` default 20, maximum 100.
- Cursor is opaque and encodes `(created_at, id)`.
- Response includes `next_cursor`; `null` means end.
- Sorting uses `sort` with an allowlist per resource; default `-created_at`.
- Filters are explicit parameters; no generic query language.
- Total counts are not returned by default.

## 9. Idempotency

- `Idempotency-Key` is supported on create and ingest endpoints.
- Scope: tenant + route + key.
- TTL: `IDEMPOTENCY_TTL_HOURS`, default 24 hours, accepted range 1–168 hours.
- Same key with a different payload returns `409`.
- Concurrent identical requests are serialized; later requests replay the first
  committed response.
- If the owning transaction rolls back, a later request may execute normally.
- API-key creation replays safe metadata and never discloses its one-time secret a
  second time.
- REST upload and MCP `ingest_text` replay returns generic not-found when the
  document in the stored result was hard-deleted. The stored payload is not
  returned and the document is not recreated.
- Document upload deduplicates by `(tenant_id, collection_id, content_hash)`.
- A duplicate upload returns the existing document with `deduplicated: true`.
- Reindex while a job is active returns `202` with the active job.
- `DELETE` is a hard delete for documents. Missing same-tenant and cross-tenant
  resources return `404`; a committed deletion is not replayed and does not create
  another audit event or cleanup intent.
- Document deletion requires a CSRF-protected console session. Owners/admins may
  delete any tenant document; editors may delete only documents whose complete
  `allowed_roles` set is contained by their ACL roles. API keys are rejected.

## 10. Uploads

`POST /v1/documents` uses `multipart/form-data`.

Fields:

- `file` required.
- `collection_id` required.
- `title` optional.
- `acl_roles` repeated field; defaults to `["public"]`.
- `metadata` optional JSON string.

Rules:

- Maximum 25 MB per file.
- MIME sniffing plus extension allowlist.
- `acl_roles` must be non-empty and contained in the principal's ACL roles.
- Unknown ACL labels return `422`.
- Server computes `content_hash`; clients cannot supply it.
- No URL ingestion in MVP.

## 11. Search Contract

Request:

```json
{
  "query": "cuti tahunan untuk karyawan tetap",
  "collection_ids": ["018f..."],
  "top_k": 8,
  "rerank": true
}
```

Rules:

- `query` length: 1 to 2000 characters.
- `top_k`: 1 to 50, default 8.
- `collection_ids`: optional; empty means all visible collections.
- `rerank`: default false.
- No `tenant_id` and no `acl_roles` in the request.
- No arbitrary metadata filters in MVP.

Response:

```json
{
  "results": [
    {
      "document_id": "018f...",
      "collection_id": "018f...",
      "document_title": "Employee Handbook",
      "chunk_id": "018f...",
      "chunk_index": 3,
      "content": "...",
      "allowed_roles": ["public"],
      "final_score": 0.82,
      "vector_score": 0.79,
      "keyword_score": 0.61,
      "rrf_score": 0.72,
      "rerank_score": 0.91,
      "page_start": 4,
      "page_end": 4,
      "citation": "document:018f0000-0000-0000-0000-000000000000#chunk:3"
    }
  ],
  "rerank_applied": true
}
```

`final_score` is the final ranking score. Component scores are diagnostic and may
be absent when rerank is disabled.

## 12. Async Ingestion

- `POST /v1/documents` returns `202` with document status `queued`.
- `POST /v1/documents/{id}/reindex` returns `202`.
- Statuses: `queued`, `processing`, `ready`, `failed`.
- `failed` documents expose `error_code` and `error_message`.
- Clients poll `GET /v1/documents/{id}`.
- Webhooks are post-MVP.

## 13. MCP Mapping

Tool names:

- `search_knowledge`
- `get_document`
- `list_collections`
- `ingest_text`

Rules:

- Tool fields mirror REST field names.
- Read tools never accept tenant or ACL parameters.
- `ingest_text` accepts `acl_roles`, constrained to the key's ACL roles.
- Tool errors are MCP tool errors, not HTTP envelopes.
- Every stable tool error includes a machine-readable code and `request_id`.
- MCP success and error responses use `Cache-Control: no-store` where the transport
  supports response headers.

## 14. Security Headers and CORS

- CORS allowlist, never `*` with credentials.
- `Cache-Control: no-store` for auth, session, API key, and search responses.
- `X-Content-Type-Options: nosniff`.
- HSTS at the reverse proxy.
- `Authorization`, `Cookie`, and `X-CSRF-Token` are never logged.
- Rate-limit headers are returned on every rate-limited response.

## 15. OpenAPI Authoring Rules

- Every operation has a stable `operationId` in `camelCase`.
- Every operation has tags, summary, and at least one example.
- Reuse components; no inline response schemas.
- Request schemas use `additionalProperties: false`.
- Response schemas remain open for additive fields.
- All operations declare a security scheme.
- Cookie-authenticated mutations declare a required `X-CSRF-Token` header.
- Create and ingest operations declare an optional `Idempotency-Key` header.
- All operations declare standard error responses.
- Pagination parameters and list envelopes are shared components.
- Run `make generate` after every contract change.
- Redocly must pass with zero errors.
- Generated Pydantic and TypeScript files are never hand-edited.

## 16. Compatibility

- Additive fields are non-breaking.
- New enum values are additive; clients must tolerate unknown values.
- Removing or renaming fields requires a new major path version.
- Deprecations include a migration note and sunset date.
- Contract tests verify generated clients compile and key resource shapes stay
  stable.

## 17. Open Questions

- Whether search supports metadata filters in MVP.
- Multipart encoding for repeated `acl_roles`.
- Whether to expose total counts for small lists.

## 18. Invitation Acceptance Transition

`POST /v1/invitations/{token}/accept` now requires an explicit `flow`:

- `create_account`: `email`, `display_name`, and a new password of 12–256
  characters. This flow is valid only when the email has no account.
- `existing_account`: `email` and the account's current password. `display_name`
  must be omitted or `null`; the existing profile and password are preserved.

Invitation preview never reports whether the email already has an account.
Well-formed flow mismatches and incorrect current-password proof return the same
generic status, error code, and message. This is a breaking transition for
direct clients; deploy the API and console together.

## 19. Password Change and Manual Recovery

- `POST /v1/auth/password` requires the current and replacement passwords. It
  returns `204`, revokes all account sessions, and invalidates outstanding reset
  links.
- Both issuance routes require the issuer's `current_password` in addition to
  session and CSRF proof. They return `200` with `reset_url` and `expires_at` for
  manual delivery. Missing and cross-workspace targets use the same `404`.
- `POST /v1/password-reset/confirm` takes `token` and `new_password` in the JSON
  body. It returns `204` and revokes all account sessions without creating a new
  session. Invalid, expired, used, or revoked links return the same
  `invalid_reset_link` error.
- The browser reset URL stores the token in the fragment and clears the fragment
  before submission. Treat the full reset URL as a secret.
