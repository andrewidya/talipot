# RBAC Matrix

Status: Active
Last updated: 2026-12-29
Applies to: Admin UI, HTTP API, MCP tools, background workers.

## 1. Purpose

This document is the single source of truth for authorization. Any endpoint, MCP
tool, UI action, or query that disagrees with this matrix is a defect.

## 2. Principals

| Principal | Authentication | Tenant source |
|---|---|---|
| Human member | Server-side session via httpOnly cookie | Session record |
| Service API key | Bearer token | Key record |
| MCP client | Bearer API key | Key record |
| Background worker | Internal | Job payload, validated against tenant |

Rules:

- Tenant identity is derived from the authenticated principal, never from a
  request body, query parameter, or header supplied by the client.
- A principal may belong to multiple tenants only by holding separate sessions or
  keys; one request is scoped to exactly one tenant.

## 3. System Roles

| Role | Purpose | Constraints |
|---|---|---|
| `owner` | Full workspace control | At least one owner per tenant; cannot be invited, only transferred |
| `admin` | Operate workspace | Cannot delete/transfer tenant, remove owner, or grant `owner` |
| `editor` | Manage knowledge content | Cannot manage members, keys, settings, or audit |
| `viewer` | Read and search | Cannot mutate content or access secrets |

## 4. ACL Role Labels

System roles govern operations. ACL labels govern which chunks a principal can
retrieve.

- Documents and chunks have `allowed_roles text[]`, non-empty.
- Default label set: `{public}`.
- Members have `acl_roles text[]`, assigned by `owner`/`admin`.
- API keys have `acl_roles text[]`, set at creation.
- A principal retrieves a chunk only when:
  `tenant_id = principal.tenant_id AND allowed_roles && principal.acl_roles`.
- Empty `allowed_roles` is invalid and must be rejected at write time.
- ACL changes apply immediately to subsequent queries; no authorization cache.
- MVP uses a tenant-global ACL label registry managed by `owner`/`admin`.
  Collection-scoped labels are post-MVP.

Write rules:

- A writer may assign only ACL labels it holds.
- Only `owner`/`admin` may broaden or change ACL labels on an existing document.
- `editor` may update, delete, or reindex only documents visible to it. Hidden
  resources return `404`.
- `owner`/`admin` may manage metadata, ACL, and deletion for any document in the
  tenant, but content access remains ACL-filtered and every such action is
  audited.

Visibility rules:

- `editor`/`viewer` may list and read metadata only for documents visible to them.
  Hidden documents return `404` on direct access and are omitted from lists.
- `owner`/`admin` may list and read all document metadata for administration.
  Metadata access by `owner`/`admin` is audited.
- Document content and chunks always follow ACL filtering; metadata visibility
  never grants content access.

Examples:

| Principal ACL roles | Chunk allowed roles | Visible |
|---|---|---|
| `{public, eng}` | `{public}` | Yes |
| `{public, eng}` | `{hr}` | No |
| `{hr}` | `{hr, finance}` | Yes |
| `{public}` | `{finance}` | No |

## 5. Authorization Invariants

1. Every read and write includes `tenant_id` from the principal.
2. Deny by default; absence of an explicit allow is a denial.
3. Cross-tenant resource IDs return `404`, not `403`, to avoid enumeration.
4. Chunk retrieval filters tenant and ACL in SQL before vector or keyword ranking.
5. There is no ACL bypass in MVP, including for `owner` and `admin`. Break-glass
   access is post-MVP and must be audited.
6. API key secrets are hashed at rest, shown once, and identified by a prefix.
7. Invitation tokens are hashed, single-use, and expiring.
8. Sessions are server-side, revocable, `httpOnly`, `Secure`, `SameSite=Lax`, and
   mutations require a CSRF token.
9. A principal cannot grant a system role equal to or higher than its own.
   Ownership is transferred through a dedicated flow, never by role assignment.
10. MCP tools enforce the same scopes and ACL rules as HTTP endpoints.
11. Every admin action and authorization denial is audited.
12. Rate limits apply per API key and per tenant.

## 6. Human Role Matrix

Legend: ✅ allowed, ❌ denied, ⚠️ conditional. Operational summary scope is shown
as `full` or `ACL-visible`; backend authorization remains authoritative.

### 6.1 Workspace and Members

| Capability | Owner | Admin | Editor | Viewer |
|---|---|---|---|---|
| View workspace | ✅ | ✅ | ✅ | ✅ |
| Read workspace settings | ✅ | ✅ | ✅ | ✅ |
| Update workspace settings | ✅ | ✅ | ❌ | ❌ |
| Delete or transfer workspace | ✅ | ❌ | ❌ | ❌ |
| List members | ✅ | ✅ | ❌ | ❌ |
| Invite member | ✅ | ⚠️ | ❌ | ❌ |
| Change member role or ACL | ✅ | ⚠️ | ❌ | ❌ |
| Remove member | ✅ | ⚠️ | ❌ | ❌ |
| Change own password | ✅ | ✅ | ✅ | ✅ |
| Issue a reset link for an active member | ⚠️ | ⚠️ | ❌ | ❌ |
| Issue a reset link for a returning member | ⚠️ | ❌ | ❌ | ❌ |
| View audit log | ✅ | ✅ | ❌ | ❌ |
| View operational summary | ✅ full | ✅ full | ✅ ACL-visible | ✅ ACL-visible |

`⚠️` Admin may act only on non-owner members and may not grant `owner`.

Active-member reset issuance requires a different account with a strictly lower
role in the same workspace. Returning-member issuance requires an active pending
invitation, no active membership in that workspace, and recorded removal with a
role below owner. Both require reauthentication with the issuer's current
password. Emergency CLI issuance requires separate infrastructure authorization.

### 6.2 Content

| Capability | Owner | Admin | Editor | Viewer |
|---|---|---|---|---|
| List ACL labels | ✅ | ✅ | ✅ | ✅ |
| List/read collections | ✅ | ✅ | ✅ | ✅ |
| Create collection | ✅ | ✅ | ✅ | ❌ |
| Update collection metadata/chunking | ✅ | ✅ | ✅ | ❌ |
| Delete collection | ✅ | ✅ | ❌ | ❌ |
| List/read document metadata | ✅ | ✅ | ⚠️ | ⚠️ |
| Upload/ingest document | ✅ | ✅ | ⚠️ | ❌ |
| Update document metadata | ✅ | ✅ | ⚠️ | ❌ |
| Update document ACL | ✅ | ✅ | ❌ | ❌ |
| Delete document | ✅ | ✅ | ⚠️ | ❌ |
| Reindex document | ✅ | ✅ | ⚠️ | ❌ |
| Inspect chunks | ⚠️ | ⚠️ | ⚠️ | ⚠️ |
| Search/retrieval | ⚠️ | ⚠️ | ⚠️ | ⚠️ |

`⚠️` Metadata, content, and chunk access are ACL-filtered. Editor writes are
limited to documents visible to the editor and ACL labels the editor holds.
Hidden resources return `404`.

### 6.3 Access and Operations

| Capability | Owner | Admin | Editor | Viewer |
|---|---|---|---|---|
| Manage ACL label registry | ✅ | ✅ | ❌ | ❌ |
| List API keys | ✅ | ✅ | ❌ | ❌ |
| Create or revoke API key | ✅ | ✅ | ❌ | ❌ |
| View MCP connections | ✅ | ✅ | ✅ | ❌ |
| Manage MCP connection settings | ✅ | ✅ | ❌ | ❌ |
| Update retrieval/settings | ✅ | ✅ | ❌ | ❌ |
| Manage rate limits | ✅ | ✅ | ❌ | ❌ |
| Issue reset for lower-role active member | ✅ | ✅ | ❌ | ❌ |
| Issue reset for eligible returning member | ✅ | ❌ | ❌ | ❌ |
| Infrastructure break-glass reset CLI | ❌ | ❌ | ❌ | ❌ |

## 7. API Key Scopes

API keys are tenant-bound. MVP has no `admin` scope; administrative actions require
a human session.

| Scope | Allows | Denies |
|---|---|---|
| `read` | `search_knowledge`, list/read documents, `get_document`, list/read collections, read chunks | Ingestion, deletion, member/key/settings management |
| `ingest` | Everything in `read`, plus `ingest_text`, create and reindex documents | Deletion, PATCH, ACL mutation, member/key/settings management |

API keys cannot delete documents, even when they have the `ingest` scope.

Key record fields:

- `tenant_id`
- `name`
- `prefix` (public identifier)
- `secret_hash`
- `scopes`
- `acl_roles`
- `last_used_at`
- `expires_at` (optional)
- `revoked_at` (nullable)

Rules:

- Secret is shown once at creation.
- Revocation takes effect immediately.
- Keys cannot be moved between tenants.
- Keys cannot exceed the creating admin's ACL roles.
- A key with `ingest` may mutate only documents visible to its `acl_roles`;
  hidden resources return `404`.
- A key may assign only ACL labels it holds and may not change ACL labels after
  document creation.
- Administrative operations are unavailable to API keys.

## 8. MCP Tool Authorization

| Tool | Required scope | Tenant scope | ACL filter |
|---|---|---|---|
| `search_knowledge` | `read` | Key tenant | Yes |
| `get_document` | `read` | Key tenant | Yes |
| `list_collections` | `read` | Key tenant | Not applicable |
| `ingest_text` | `ingest` | Key tenant | Caller supplies ACL labels |

`ingest_text` may only assign ACL labels contained in the key's `acl_roles`.

No administrative MCP tools are exposed in MVP.

## 9. Sensitive Operations

| Operation | Additional control |
|---|---|
| View API key secret | Only at creation; never retrievable later |
| Create/revoke API key | Audit event required |
| Invite/remove member | Audit event required; invite token hashed |
| Change role or ACL | Audit event required; escalation check |
| Delete collection/document | Audit event required; destructive confirmation in UI |
| Auth failure | Audit event with rate limiting |
| Password change/reset | Current-password proof for changes and console issuance; changes and confirmed resets revoke all account sessions and are audited atomically |

## 10. Audit Requirements

Events:

- Login success/failure, logout.
- Invite created, accepted, revoked.
- Password changed; reset issued, denied, or confirmed.
- Member role/ACL changed, member removed.
- API key created, revoked.
- Document ingested, updated, deleted, reindexed.
- Collection created, updated, deleted.
- ACL changed.
- Authorization denied.
- Settings changed.
- REST search success and failure outcomes with bounded metadata.
- Worker heartbeat and operational summary data contain no document content.
- MCP tool invocation (at least tool name, key id, result count, latency).

Fields:
`event_id`, `timestamp`, `tenant_id`, `actor_type`, `actor_id`, `action`,
`resource_type`, `resource_id`, `result`, `request_id`, `ip`, `user_agent`.

Never log secrets, raw API keys, invite tokens, reset tokens or links, or full
document content.

## 11. Verification Matrix

| Authorization decision | Verification |
|---|---|
| Cross-tenant read returns `404` | Integration test with two tenants |
| Viewer cannot upload | API test expects `403` |
| Editor cannot invite | API test expects `403` |
| Admin cannot grant `owner` | API test expects `403` |
| Admin cannot modify owner | API test expects `403` |
| Editor cannot change ACL | API test expects `403` |
| Editor cannot mutate hidden document | API test expects `404` |
| Editor cannot assign ACL label it lacks | API test expects `403` |
| Editor/viewer cannot list hidden metadata | List omits hidden documents |
| Editor/viewer cannot read hidden metadata | API test expects `404` |
| Metadata visibility does not grant content | Chunk/search test returns empty |
| Admin metadata access is audited | Assert audit row after read |
| `ingest` key cannot change ACL | API test expects `403` |
| `read` key cannot ingest | API test expects `403` |
| ACL mismatch returns empty | Retrieval test with disjoint labels |
| Empty `allowed_roles` rejected | Schema/validation test |
| Revoked key rejected | Auth test expects `401` |
| Reused invite rejected | Auth test expects `410` |
| Missing CSRF token rejected | Session test expects `403` |
| Viewer/API key cannot delete | API test expects `403` |
| Editor deletes only ACL-contained document | API test covers `204` and `403` |
| Deletion is fenced against late ingestion completion | Worker test preserves deleted state |
| Cleanup intent is atomic with deletion | Failure-path test rolls back both records |
| MCP tool scope enforced | MCP test expects tool error |
| Audit event emitted | Assert audit row after action |

## 12. Open Questions

- Should owners/admins ever get audited break-glass chunk access?
- Maximum ACL labels per principal.
- Semantics for renaming or deleting an ACL label.
- Whether `viewer` may export search results.
