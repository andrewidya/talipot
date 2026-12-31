# Product Brief — Talipot RAG

Status: Draft
Owner: TBD
Last updated: 2026-12-29

## 1. Summary

Talipot RAG is a headless, multi-tenant knowledge retrieval service for AI agents
and internal applications. It ingests documents, chunks and embeds them, and
exposes scoped retrieval over HTTP and MCP with citations, relevance scores, and
role-based access control.

It is not a chatbot. The product owns ingestion, indexing, retrieval, access
control, and observability. Answer generation belongs to the client.

## 2. Problem

Teams keep knowledge in PDFs, Office documents, Markdown, and internal wikis.
Agents need reliable retrieval, but existing tools either bundle an opinionated
chat UI, lack tenant isolation, or apply access control after retrieval.

The result: agents hallucinate, restricted content leaks, and operators cannot
diagnose why retrieval failed.

## 3. Vision

Connect any agent to the right knowledge, with citations and least privilege, in
minutes.

## 4. Positioning

- Headless retrieval layer, not an end-user chat product.
- MCP-first: streamable HTTP for remote clients, stdio wrapper for local clients.
- HTTP API for custom integrations.
- Admin console for ingestion, access control, keys, and diagnostics.
- Role-scoped operational visibility for ingestion, retrieval activity, and worker
  availability without exposing protected content.
- Retrieval-only: returns chunks, scores, and citations; no generated answers.

## 5. Personas

### 5.1 Agent / Platform Engineer (primary)

Integrates agents with internal knowledge. Cares about auth, latency, citation
quality, stable contracts, and MCP compatibility.

### 5.2 Knowledge Admin (primary)

Uploads and organizes documents, monitors ingestion, inspects chunks, and fixes
failures. Cares about status visibility and retrieval quality.

### 5.3 Workspace Owner / Admin (primary)

Manages members, roles, API keys, and usage. Cares about least privilege,
revocation, and auditability.

### 5.4 Security / Compliance Reviewer (secondary)

Reviews tenant isolation, access logs, key lifecycle, and retention. Cares about
provable denial and audit trails.

## 6. Jobs To Be Done

- When I connect an agent to internal knowledge, I want a scoped MCP endpoint with
  citations, so answers are trustworthy and do not leak restricted documents.
- When I onboard documents, I want ingestion status and chunk inspection, so I can
  fix failures and trust what is retrievable.
- When I manage a workspace, I want least-privilege roles and revocable keys, so
  access is auditable.
- When retrieval quality drops, I want scores, filters, and latency breakdowns, so
  I can tune without guessing.

## 7. Product Principles

1. Headless first; the admin UI is an operations surface, not the product.
2. Contract-first: OpenAPI is the source of truth.
3. Tenant isolation is non-negotiable.
4. Retrieval quality over feature breadth.
5. Observable by default: every request is traceable.
6. Calm technical UX: dense data, clear states, no decoration for its own sake.
7. Deny by default; access must be explicit.

## 8. Core Flows

1. First-run setup creates a workspace and its owner.
2. Owner invites members and assigns system roles plus ACL role labels.
3. Editor creates a collection, uploads documents, and waits for `ready`.
4. Admin creates an API key with scopes and ACL roles, then connects an MCP client.
5. Agent calls `search_knowledge`; results are tenant- and ACL-filtered, with
   document title, chunk index, score, and citation metadata.
6. If ingestion fails, operator inspects the error, fixes the source, and retries.
7. An authorized operator can permanently delete a document; database records are
   removed immediately and the private source file is cleaned asynchronously.
8. A signed-in user changes their password in Account → Security. A locked-out
   user obtains a one-time link from an eligible workspace manager or an authorized
   infrastructure operator, sets a new password, and signs in separately.

## 9. MVP Scope

### In Scope

- Multi-tenant workspaces, members, invitations via one-time link, and roles.
- Cookie-based admin sessions with CSRF protection.
- Password changes and manual recovery through authorized console issuance or an
  infrastructure-only emergency CLI.
- Collections with chunking configuration.
- Document ingestion for PDF, DOCX, Markdown, HTML, and plain text.
- Async ingestion with status, retry, and idempotency by content hash.
- Chunk inspector with metadata and ACL labels.
- Hybrid retrieval: pgvector cosine + keyword search, reciprocal rank fusion,
  cross-encoder rerank, citations, and scores.
- Chunk-level ACL filtering in SQL before ranking.
- API keys with `read` and `ingest` scopes.
- MCP streamable HTTP endpoint and stdio wrapper.
- Audit log and usage metrics.
- Hard-delete document lifecycle with ACL/RBAC enforcement, auditability, and
  durable raw-object cleanup.
- Admin console: Login, Accept Invite, Dashboard, Documents, Playground,
  Collections, API Keys, MCP Connections, Members, Audit, Settings.

### Out of Scope

- Answer generation, chat UI, and LLM orchestration.
- Billing and subscription management.
- SSO/SAML and external identity providers.
- Email delivery; invitations and password resets use copyable one-time links.
- Public password reset requests.
- Semantic chunking and custom parsers beyond supported formats.
- Webhooks, public sharing, annotations, and feedback loops.
- Evaluation harness and golden-query dashboards.
- Per-collection embedding models.
- Mobile clients.

## 10. Functional Requirements

- FR-1: Every resource belongs to exactly one tenant.
- FR-2: Human access uses a server-side session referenced by an httpOnly cookie.
- FR-3: Members have one system role and zero or more ACL role labels; only
  `owner`/`admin` manage the tenant ACL label registry.
- FR-4: Documents and chunks carry a non-empty ACL label set; writers may assign
  only labels they hold, and only `owner`/`admin` may change labels after creation.
- FR-5: Retrieval filters by tenant and ACL intersection before ranking.
- FR-6: Ingestion is asynchronous, retryable, and idempotent by content hash.
- FR-7: API keys are tenant-bound, hashed at rest, scoped, and revocable.
- FR-8: MCP tools enforce the same authorization rules as HTTP endpoints.
- FR-9: Every admin action and authorization failure is audited.
- FR-10: All API behavior is defined in `contracts/openapi.yaml`.
- FR-11: Document metadata visibility follows ACL for `editor`/`viewer`;
  `owner`/`admin` may inspect metadata for administration, but metadata access
  never grants content access and is audited.
- FR-12: Operational summaries are tenant-scoped and role-scoped; editors/viewers
  receive only ACL-visible collection/document counts and ingestion statuses.
- FR-13: Workspace settings expose only an approved safe deployment allowlist;
  mutations are owner/admin-only, CSRF-protected, atomic, and audited.
- FR-14: REST search telemetry records bounded outcomes without query text,
  retrieved content, embeddings, credentials, or authorization headers.
- FR-15: Authorized human sessions can hard-delete documents in any ingestion state;
  deletion removes dependent database records, audits the action, and persists a
  retryable raw-object cleanup intent atomically.
- FR-16: Ingestion finalization cannot recreate a document after deletion commits,
  and replaying an idempotent ingestion result for a deleted document returns
  not-found without recreating it.

## 11. Non-Functional Requirements

- Search p95 <= 800 ms for top-20 without rerank at 10k chunks per tenant.
- Search p95 <= 1.5 s with rerank at 10k chunks per tenant.
- Metadata API p95 <= 200 ms.
- Ingestion success rate >= 99% for supported formats.
- API availability target: 99.9% monthly.
- Zero cross-tenant data exposure.
- Max upload size: 25 MB per file.
- Default rate limit: 60 requests/minute per API key, burst 10.
- Audit retention: 90 days by default.

## 12. Success Metrics

- Time to first successful MCP search < 10 minutes.
- Precision@5 >= 0.80 on a curated golden query set.
- Citation validity: 100% of returned citations resolve to an existing chunk.
- Ingestion failure rate < 1%.
- Weekly active API keys and queries per key.
- Zero confirmed cross-tenant incidents.

## 13. Assumptions

- PostgreSQL 16 with pgvector is available.
- Raw documents use local filesystem storage in development and S3-compatible
  storage in production.
- Embeddings and reranking run locally via fastembed; no external LLM is required.
- Admin console is an internal tool, not a public marketing surface.
- Single region for MVP.
- Supported document formats are sufficient for initial customers.

## 14. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| ACL misconfiguration leaks content | Critical | Deny by default, SQL prefilter, RBAC tests, audit |
| Poor retrieval on messy PDFs | High | Chunk inspector, rerank, golden query set |
| Worker backlog delays ingestion | Medium | Queue metrics, retries, backpressure |
| MCP protocol changes | Medium | Isolate MCP adapter from core retrieval |
| Local embedding resource pressure | Medium | Singleton models, concurrency limits |
| Scope creep toward chat product | Medium | Retrieval-only invariant in ADR |

## 15. Open Questions

- Authentication provider: email/password, OAuth, or external IdP.
- Self-serve creation of additional workspaces vs seeded/admin-created.
- Multilingual retrieval requirement.
- Invite delivery: link-only vs email.
- Break-glass access for owners/admins.
- Per-collection embedding model timeline.
