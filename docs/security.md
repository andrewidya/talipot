# Security

Status: Active
Last updated: 2026-12-29
Related: `docs/product.md`, `docs/rbac-matrix.md`, `docs/architecture.md`,
`docs/api-conventions.md`, `docs/testing-strategy.md`

## 1. Scope

This document defines the MVP security model for Talipot RAG. It is not a
certification and does not claim SOC 2, ISO 27001, or HIPAA compliance.

## 2. Security Objectives

- Confidentiality: no cross-tenant access and no ACL bypass.
- Integrity: only authorized principals mutate knowledge and access policy.
- Availability: bounded query, upload, and ingestion cost.
- Accountability: security-relevant actions are auditable.
- Least privilege: every principal gets the minimum access required.

## 3. Security Invariants

These must never be violated. A change that breaks one is a release blocker.

1. Tenant identity comes from the authenticated principal only.
2. Every tenant-owned query includes a `tenant_id` predicate.
3. ACL filtering happens in SQL before vector or keyword ranking.
4. There is no ACL bypass, including for `owner` and `admin`.
5. Metadata visibility never grants content access.
6. Cross-tenant resource access returns `404`.
7. Secrets, API keys, session tokens, and invite tokens are never logged.
8. Cookie-authenticated mutations require a valid CSRF token.
9. MCP tools use the same authorization path as REST endpoints.
10. Editors cannot broaden ACL labels or mutate hidden documents.
11. API keys are tenant-bound, scoped, hashed at rest, and revocable.
12. Administrative actions and authorization denials are audited.
13. Hard deletion removes dependent database records transactionally and never
    allows a late worker to recreate them.

## 4. Assets

| Asset | Sensitivity |
|---|---|
| Tenant documents and chunks | High |
| ACL labels, memberships, and roles | High |
| Sessions, CSRF tokens, invite tokens | High |
| API keys and key metadata | Critical |
| Audit events | High |
| Embeddings and retrieval index | High |
| Raw document storage | High |
| Availability of API and worker | Medium |
| Model files and dependency artifacts | Medium |

## 5. Actors and Trust Boundaries

Actors:

- Anonymous internet client.
- Authenticated `viewer`, `editor`, `admin`, or `owner`.
- Malicious or compromised tenant member.
- Service API key and MCP client.
- Operator with database or infrastructure access.
- Supply-chain attacker.

Trust boundaries:

- Browser to API.
- API client to API.
- MCP client to MCP endpoint.
- Web/worker to PostgreSQL.
- Web/worker to document storage.
- Web/worker to model files.
- Operator to infrastructure.

## 6. Threat Model

| Threat | Scenario | Control | Verification |
|---|---|---|---|
| Cross-tenant IDOR | Principal guesses another tenant's document ID | Tenant from principal; 404 on cross-tenant | Two-tenant integration tests |
| ACL bypass | Permission filter runs after ranking or is skipped | SQL prefilter before ranking; no bypass | ACL retrieval tests; query builder tests |
| Privilege escalation | Editor grants itself a broader ACL label | Writers assign only held labels; ACL changes admin-only | RBAC matrix tests |
| Metadata leak | Viewer lists titles of restricted documents | ACL-filtered metadata; owner/admin metadata access audited | Metadata visibility tests |
| Session theft | XSS or network attacker steals cookie | `httpOnly`, `Secure`, `SameSite=Lax`, CSP, no tokens in localStorage | Session tests; frontend review |
| CSRF | Attacker submits mutation with victim cookie | Session-bound CSRF header; origin checks | CSRF tests |
| API key leakage | Key in logs, URL, or client bundle | Bearer header only; hashed storage; redaction; rate limit | Secret scanning; log review |
| Invite replay | One-time link reused or leaked | Hashed token, single use, expiry, role/ACL bound | Invite lifecycle tests |
| Malicious upload | Parser exploit or resource exhaustion | Size limit, MIME sniffing, parser limits, allowlist | Upload security tests |
| SQL injection | Query or sort parameter injects SQL | Parameterized SQL; allowlisted sort/filter | Injection tests |
| MCP auth bypass | MCP app mounted without verifier | Custom verifier; no anonymous access; shared authz | MCP auth tests |
| Prompt injection | Document content instructs the client LLM | Treat retrieved content as untrusted; citations; client responsibility | Documented limitation; client guidance |
| Audit tampering | Attacker edits or deletes audit rows | Append-only access, no API mutation, restricted DB role | Migration and permission tests |
| Supply chain | Malicious dependency or model artifact | Lockfiles, pinning, audits, checksums | CI scans |
| Storage exposure | Bucket or directory is publicly readable | Private bucket, least-privilege credentials, no listing | Deployment checklist |
| Expensive query DoS | Huge `top_k`, long query, rerank abuse | Limits, rate limits, candidate caps | Rate limit and validation tests |
| Tenant enumeration | Different responses reveal other tenants | Uniform 404 for cross-tenant IDs | API tests |
| Delete/worker race | Ingestion completion runs after a document delete | Shared document/job lock order and worker fencing | Concurrency tests |
| Orphaned raw object | Database deletion commits before storage deletion | Durable cleanup outbox with leases and retries | Cleanup failure tests |

## 7. Authentication

Sessions:

- 256-bit random session token; only a hash is stored.
- Cookie: `httpOnly`, `Secure` in production, `SameSite=Lax`, scoped path.
- Idle timeout and absolute expiry.
- Rotate session on login, privilege change, and tenant switch.
- Revoke server-side on logout.
- CSRF token bound to the session; sent as `X-CSRF-Token` on mutations.

API keys:

- Format: `tlpt_<prefix>_<secret>`.
- Public prefix for lookup; secret hashed with Argon2id.
- Secret shown once; never retrievable again.
- Tenant-bound, scoped (`read`, `ingest`), ACL-bound, optionally expiring.
- Revocation takes effect immediately.
- Argon2id verification, last-used tracking, and per-key/per-tenant rate limiting.

Invitations:

- 256-bit random token; only a hash is stored.
- Single use, expiring, bound to tenant, role, and ACL labels.
- Only `owner`/`admin` may create or revoke.
- Acceptance is audited.

Password recovery:

- Password changes and confirmed resets require a different replacement
  password and revoke all sessions for the account, across workspaces.
- Console issuance requires an active session, CSRF proof, and the issuer's
  current password. Owners and admins may issue links for active members of
  strictly lower role in the same workspace. Only owners may issue links for
  returning members with a pending invitation and recorded removal below owner.
- Reset tokens are stored only as hashes, expire after 15 minutes, and are usable
  once. A new link replaces any previously active link for that account.
  Console links are invalidated when eligibility is lost; a returning-member
  link is also unusable once its invitation is revoked, accepted, or expired.
- The browser removes the token fragment before submitting the token in the
  confirmation body. Reset responses use `Cache-Control: no-store` and
  `Referrer-Policy: no-referrer`. Passwords, reset tokens, and reset URLs must
  never appear in logs or audit metadata.

### Infrastructure Password Recovery

The deployment's break-glass procedure must authorize the operator and supply
`TALIPOT_RECOVERY_OPERATOR_AUTHORIZED=1` and `TALIPOT_RECOVERY_OPERATOR_ID` from
trusted infrastructure. An application role or console session does not confer
operator access.

In the backend runtime with the production configuration loaded, run:

```sh
python -m talipot.cli password-reset --email user@example.com
```

The CLI validates production configuration, accepts one existing account per
invocation, and prints the link once after commit. Verify the recipient out of
band and deliver the link manually. Keep stdout out of shared logs and tickets.

Login protection:

- Rate limit by IP and account identifier.
- Generic error messages to avoid account enumeration.
- Audit failures without logging submitted credentials.

## 8. Authorization

Authorization uses three dimensions:

1. System role: `owner`, `admin`, `editor`, `viewer`.
2. ACL labels: which chunks a principal may retrieve.
3. API key scopes: `read`, `ingest`.

Rules:

- Deny by default.
- Tenant and ACL predicates are part of the query builder, not optional.
- Metadata visibility follows ACL for `editor`/`viewer`.
- `owner`/`admin` may inspect metadata for administration; content still follows
  ACL and metadata access is audited.
- Editors may only write documents visible to them and assign ACL labels they
  hold.
- Only `owner`/`admin` may change ACL labels after creation.
- API keys cannot perform administrative operations.
- MCP tools use the same policy helpers as REST.
- No post-fetch permission filtering.

## 9. Tenant Isolation

- `tenant_id` is present on every tenant-owned table.
- Composite indexes lead with `tenant_id`.
- Cross-tenant IDs return `404`.
- Storage keys are prefixed by tenant and generated server-side.
- Worker jobs carry `tenant_id` and validate it before loading a document.
- Audit events are tenant-scoped.
- Integration tests use two tenants for every resource family.

## 10. Data Protection

In transit:

- TLS for browser, API, MCP, database, and storage connections.
- HSTS at the reverse proxy.

At rest:

- Encrypted PostgreSQL volume and object storage in production.
- Backups encrypted and access-controlled.
- Model cache mounted read-only where possible.

Deletion and retention:

- Document deletion hard-deletes metadata, chunks, and ingestion jobs in one
  transaction, writes a tenant-scoped audit event, and persists a raw-object
  cleanup intent in that transaction.
- Raw-object deletion is asynchronous and retryable. A cleanup failure never
  restores deleted database records or makes the document readable again.
- The cleanup reconciler checks for other references to a shared storage key before
  deleting bytes. Stale cleanup leases cannot complete a newer claim.
- Audit events are retained 90 days by default.
- Backups expire per infrastructure retention policy.
- No soft delete in MVP; audit preserves the action record.

## 11. Input and Upload Safety

- Maximum 25 MB per file.
- MIME sniffing plus extension allowlist.
- Parser time and memory limits.
- Uncompressed-size limit for archive-like formats such as DOCX.
- Server-generated storage keys; sanitized filenames.
- No URL ingestion in MVP, so no SSRF surface.
- Reject empty or unknown ACL labels.
- Reject unsupported and malformed files with stable error codes.
- Malware scanning is post-MVP.

## 12. MCP Security

- Bearer API key required; no anonymous access.
- Custom token verifier or ASGI middleware; do not rely on OAuth defaults.
- Read tools never accept tenant or ACL parameters.
- `ingest_text` may only assign ACL labels held by the key.
- No administrative tools in MVP.
- Tool calls are audited with tool name, key ID, result count, and latency.
- Tool success, authorization denial, validation failure, and dependency failure use
  stable machine codes and request IDs without protected content.
- stdio wrapper reads the API key from the environment, never from argv.
- stdio wrapper never connects to the database.
- MCP errors do not expose stack traces, SQL, or secrets.

## 13. Frontend Security

- No API keys or session secrets in client bundles.
- Session cookie is `httpOnly`; never store auth tokens in localStorage.
- React escaping is mandatory; avoid `dangerouslySetInnerHTML`.
- Chunk content is rendered as text, not HTML.
- CSP at the proxy: `default-src 'self'`, `frame-ancestors 'none'`, and
  `connect-src` restricted to the frontend origin and its configured API origin.
  The frontend Docker build uses Vite's production environment for both Nginx
  and the browser client, including `frontend/.env.production` when present.
  Set `VITE_API_BASE_URL` and `VITE_API_TRUSTED_ORIGINS` as build arguments for
  release deployments. The build rejects a missing or untrusted HTTPS origin.
- `X-Content-Type-Options: nosniff`.
- CORS allowlist, no wildcard with credentials.
- API key display is one-time; copy action does not persist the key.
- No document content in browser logs or analytics.

## 14. Rate Limiting and DoS Resistance

- Login attempts: per IP and account.
- API and MCP: per key and per tenant.
- `top_k` maximum 50; query maximum 2000 characters.
- Candidate pools and rerank depth are capped.
- Upload size and parser limits.
- Worker concurrency and model memory caps.
- `429` responses include `Retry-After`.
- The MVP limiter is database-backed; a distributed limiter remains a scaling concern.

## 15. Logging, Audit, and Monitoring

Logs:

- JSON with `request_id`, `tenant_id`, `actor_id`, `route`, `status`,
  `latency_ms`, and `error_code`.
- Never log `Authorization`, `Cookie`, `X-CSRF-Token`, API keys, invite tokens,
  passwords, or full document content.

Audit:

- Append-only `audit_events`.
- Login, logout, invite lifecycle, role/ACL changes, key lifecycle, content
  mutation, workspace settings, REST search outcomes, authorization denials, and
  MCP calls.
- No update or delete API for audit rows.
- Access to audit data is restricted to `owner`/`admin`.
- Search telemetry excludes query text, retrieved content, embeddings, secrets,
  and authorization headers.

Monitoring:

- Alert on spikes in `401`, `403`, `429`, ingestion failures, and worker lag.
- Alert on repeated cross-tenant probes.
- Use the session-only operational summary for bounded ingestion, activity, and
  worker visibility; partial failures expose stable codes only.

## 16. Secrets and Key Management

- No secrets in the repository; `.env.example` contains placeholders only.
- MVP uses environment variables or the platform secret store.
- `SESSION_SECRET` rotation invalidates sessions by design.
- API key rotation: create new key, deploy, revoke old key.
- Session, invite, CSRF, and API key secrets are stored hashed.
- Database and storage credentials use least-privilege accounts.
- Model downloads are pinned and verified by checksum where supported.

## 17. Supply Chain and Model Security

- Commit lockfiles: `backend/uv.lock`, `frontend/package-lock.json`.
- Pin MCP SDK and model revisions.
- Run `pip-audit`, `npm audit`, Gitleaks, and container scans in CI.
- Known dependency findings remain release-blocking unless a time-bounded,
  approved security exception explicitly documents the risk and mitigation.
- The sole approved exception is `Pillow 13.0.0` / `CVE-2026-137940`,
  owned by Engineering Lead, approved 2026-12-29, and reviewed by 2027-03-29.
  `security/dependency-exceptions.yaml` is validated against raw pip-audit
  output; unrelated or broader findings are never suppressed.
- Build container images from pinned bases; run as non-root.
- Do not accept user-supplied model identifiers in MVP.
- Model cache is read-only at runtime.

## 18. Deployment Hardening

- TLS termination and HSTS at the proxy.
- Database and storage on private networks.
- Database user cannot create extensions or alter schema at runtime.
- Migrations run as a separate step.
- Containers run as non-root with a read-only root filesystem where possible.
- The backend image exposes `/app/.data` as its only explicit writable mount.
  The frontend image serves on unprivileged port 8080 with security headers and
  no writable application directory.
- No debug mode in production.
- Error responses do not expose stack traces.
- Backups are encrypted and restore-tested.

## 19. Incident Response

1. Detect via audit alerts, error spikes, or report.
2. Contain: revoke API keys, terminate sessions, rotate secrets, restrict network.
3. Assess scope using `request_id` and audit events.
4. Eradicate the cause and patch.
5. Recover and verify tenant isolation.
6. Notify affected parties according to policy.
7. Write a post-incident review with follow-up tasks.

Session revocation for administrators is P1; API key and invite revocation are MVP.

## 20. Security Testing

Security verification is defined in `docs/testing-strategy.md`. Minimum coverage:

- Two-tenant isolation for every resource.
- ACL prefilter and no-bypass tests.
- Role escalation and metadata visibility tests.
- CSRF, session rotation, key revocation, invite replay.
- Upload validation and parser limits.
- SQL injection attempts on query and sort parameters.
- MCP auth, scope, and ACL tests.
- Dependency, secret, and container scans.

## 21. Out of Scope for MVP

- MFA and SSO.
- BYOK and field-level encryption.
- Malware scanning and DLP.
- SOC 2, ISO 27001, and HIPAA certification.
- Third-party penetration test.
- Service-level prompt injection prevention.
- PostgreSQL row-level security as defense-in-depth.
- WAF and bot management.

## 22. Open Decisions

- Future external identity provider selection.
- MFA timeline.
- Manual administrator session revocation outside password changes and resets.
- PostgreSQL RLS as a second isolation layer.
- KMS or secret manager choice.
- Malware scanning timeline.
- Audit retention and legal hold.
- Data residency requirements.
- Deployment-specific approval and access policy for break-glass operators.
