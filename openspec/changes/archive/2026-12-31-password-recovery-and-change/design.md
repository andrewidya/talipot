# Design

## Context

`User` owns the password and has a globally unique normalized email. `Membership` and `SessionRecord` carry tenant IDs. `remove_member` deletes the membership and revokes sessions in that tenant; `member.removed` does not retain the last role. Invitation acceptance already serializes competing use of an invitation, but updates the existing account in the acceptance transaction. See [proposal.md](proposal.md) for the compatibility change.

## Goals / Non-Goals

- Centralize token issuance, confirmation, and credential mutation while keeping authorization and delivery separate.
- Reuse existing password verification, origin/CSRF controls, database rate limiting, approved application origin, audit storage, and client session cleanup.
- Keep the existing membership model and avoid an email integration, public request endpoint, or reset-driven sign-in in v1.

## Decisions

### Separate authority, issuance, and delivery

| Entry point | Authority and scope | Delivery |
|---|---|---|
| Account → Security | Console session and CSRF; current password; target is the session account | No reset link |
| Members | Console session and CSRF; owner/admin with a strictly lower-role active target in the same tenant; issuer's current password | Copyable link |
| Pending invitations | Console session and CSRF; owner only; active invitation and matching lower-role removal evidence for a target without an active membership in the same tenant; issuer's current password | Copyable link |
| Emergency CLI | Deployment-granted execution access; lookup of one existing account by normalized email; no Talipot session | Show the link once in the operator terminal after commit |
| Public confirmation | Valid reset token alone determines the target; no account, tenant, or membership selector | Accept a new password and direct the user to sign-in |

Keep reset issuance private to these authorized entry points. Client-side eligibility is a UI hint; use tenant-scoped SQL to resolve member targets, invitation targets, and removal evidence. After the issuer passes session, CSRF, role, and password checks, use the same generic `404` for cross-tenant and missing target IDs on both routes. The role on an invitation does not prove the former role. Never let a reset issuer directly set the target's password. Reject API-key credentials for console mutations. Authenticate the operator at the infrastructure boundary; no web route exposes the CLI capability.

Resolve link URLs from the configured trusted application origin, never the request host. The issuer or operator verifies the recipient's identity out of band before sharing. A future verified-email flow can authorize its own requests and use the same issuance and confirmation rules, with a separate delivery adapter and generic public responses. No mail queue or provider is required now.

**Verification:** exercise every allowed and denied actor/target pair, cross-tenant IDs, invalid issuer passwords, invalid CSRF/session state, and CLI recovery without a console session. Assert that denied issuance preserves the previously active link.

### Use one account-scoped token and one credential mutation transaction

- Add a reset record with the account ID, unique token hash, issuance and expiry timestamps, terminal state or timestamps, issuance path, trusted audit tenant, the issuer account ID for console links, and optional source invitation ID. Bind console links to their issuing workspace and index open console links by workspace and issuer for eligibility invalidation. Enforce at most one row without a terminal state per account. Issuance supersedes any previous open row before inserting a new one, including an expired open row.
- Add a latest-removal record keyed by `(tenant_id, user_id)` with a constrained role and removal timestamp. Record it in the same transaction as membership deletion and its audit. Add foreign keys to existing identities and workspace records; constrain invitation provenance and index it for lookup. There is no pgvector index change. Do not backfill roles from incomplete audit rows.
- Serialize console issuance, console-link confirmation, and access changes that can affect eligibility using the issuing workspace row as a shared lock. Take that lock before account locks, lock multiple accounts in account ID order, and acquire any session or invitation locks after the account locks. Confirmation may read token provenance to locate the lock, but must re-read the token and check eligibility and linked invitation state inside the transaction before changing credentials.
- Console issuance takes the issuer's account lock used by credential mutations and locks the issuing session against revocation. Re-read session validity, check its CSRF proof, and verify the password against the current credential while the locks are held. Keep the locks through link replacement and audit commit. Checks made before locking do not authorize issuance. Coordinate session creation with credential writes so an in-flight old-password login cannot create a session that survives the change.
- Account → Security uses the same credential lock as reset confirmation. Lock the requesting session after the account lock, recheck session validity and the submitted CSRF proof against that session, and verify the submitted current password against the locked account before proceeding. Hold the locks through commit. If a reset commits first, stale proof cannot authorize the pending change.
- For role or membership changes, check open console links in the same workspace for which the affected account is the issuer or target. Use the post-change membership state and the original issuance path to determine eligibility. Mark newly ineligible links terminal in the same transaction as the access change and its required audit; restoring access does not reopen them. A rolled-back access change leaves those links unchanged. Emergency CLI links do not depend on a console issuer or membership eligibility.
- After authorization and abuse checks, verify that the proposed replacement does not match the current password under the affected account's credential lock. Reject a match with the standard password-policy error before any token, credential, or session change. On success, replace the password, consume or invalidate reset tokens, revoke all existing sessions by user ID, and write the success audit event in one transaction. Retain tenant-scoped revocation for membership changes. Return an issued link only after issuance and audit commit. Preserve the target profile, memberships, roles, and ACLs.

Account-level locking and database uniqueness are preferred to process-local coordination, which cannot enforce one link or one successful confirmation across workers. Dedicated removal evidence is preferred to using an audit stream whose historical records did not consistently capture the role.

**Verification:** migration round-trip on disposable PostgreSQL; schema assertions for foreign keys and uniqueness; concurrent issuance, confirmation, login, invitation-state, and access-change tests; concurrent issuer password changes and session revocations; a reset committing before a pending authenticated password change; unchanged state on password reuse and audit failure.

### Protect the browser and API flows

- Add contract operations for signed-in password change, member issuance, invitation issuance, and public confirmation. Document session/CSRF requirements, bounded bodies and fields, `no-store`, generic denial responses, and retry guidance. Reuse established password bounds (new password 12–256 characters; current password 1–256 characters) and separate abuse budgets for public confirmation and console verification. Rate-limit before expensive verification, without using raw secrets as keys.
- Use an opaque reset token in the delivered link fragment so it is not sent in HTTP URLs. Read it into memory and replace the visible URL immediately; submit it only in the confirmation request body. The page is non-cacheable and uses a no-referrer policy. Never put the secret into persisted client state, query keys, audit metadata, logs, or analytics. Keep an issued link in the dialog only as long as needed for copying. Refreshing a scrubbed reset page requires reopening the original link.
- Use generated types and hooks in `features/auth`, `features/members`, and the audit action catalog. Use existing shadcn/ui Card, Input, Label, Button, Alert, and Dialog primitives for forms. Handle initial loading, missing-link or empty states, pending submission, expired session, rejection, and success. After successful credential change, clear the cookie and in-memory identity state, remove sensitive queries, and return to sign-in; reset confirmation must not establish a new session.
- Keep the existing invitation URL. Always offer account creation and existing-account acceptance without inferring which applies from the preview or a loaded session. Send the invitee's explicit choice and validate the payload against that choice before consulting account state. Existing-account acceptance requires current-password proof without a prior login or new profile; account creation requires an initial password and profile for an unused email. Return the same generic error and status for a well-formed request with a mismatched flow or bad proof. Keep preview, validation errors, and abuse budgets independent of account existence. A completed acceptance may reveal its outcome to the newly authenticated user.
- Add complete, searchable audit actions for issuance, confirmation, and account password change. Attribute browser actions to the authorized or recovered account and CLI actions to the infrastructure operator context. The supported single-workspace deployment supplies trusted scope for emergency events even after membership removal. Audit denied console issuance in the issuer's workspace when the actor and workspace are safely known, omitting unresolved target identifiers. On denial-audit failure, preserve the original denial and emit a sanitized operational signal. Preserve atomic success audit behavior.

**Verification:** contract tests for bounds and response headers, browser tests for credential cleanup and missing/invalid links, capture-based checks for secret redaction, and tenant-scoped audit tests.

Run the returning-member journey end to end in a disposable environment using the served console and real API. Issue the reset link from Pending invitations, open it in a separate signed-out browser context, and verify that confirmation creates no session. Then accept the still-pending invitation with the replacement password and verify that acceptance establishes the invited membership and session. Keep passwords and link secrets out of test output and artifacts.

## Risks / Trade-offs

- A reset link conveys authority over the account → restrict issuers, require reauthentication in the console, use a short lifetime and one active link, and deliver through a trusted channel.
- A stale membership or invitation can make prior information misleading → authorize in SQL, preserve removal evidence, invalidate ineligible console links with the access change, and recheck eligibility and linked invitations at confirmation.
- A successful commit can be followed by a lost response → do not automatically retry issuance or confirmation in the console; an authorized issuer can deliberately issue a replacement.

## Migration Plan

Deploy the additive migration first. Regenerate clients and deploy API and console together for invite acceptance. Existing valid invitations keep their URLs and use the new credential proof rules. Roll back new data structures only on a disposable copy for verification; an operational rollback must not restore existing-account password overwrite behavior or restore previous credentials. Keep already committed credential changes valid.

## Compatibility Impact

**Breaking**, approved by the requester during exploration. Invite clients send the invitee's selected flow. Existing-account invitees supply their current password and keep their profile; new-account invitees still supply an initial password and profile. Coordinate API/UI rollout and notify direct clients. The rest of the feature adds operations and data structures without rewriting existing credentials or memberships.

## Decisions Requiring User Approval

None.
