# Proposal

## Why

Talipot users cannot recover forgotten passwords or change passwords from the console. Accepting an invitation as an existing account can also overwrite that account's global password and profile.

## What Changes

Change types: **Added, Modified**.

### In Scope

- Add self-service password change for signed-in users, with current-password verification.
- Add manual, single-use reset links: authorized managers issue them for lower-role active members; owners can also issue them from eligible pending invitations for former members. Require a valid session and current-password proof when each console issuance commits, and invalidate outstanding console-issued links when the issuer or target loses role or membership eligibility.
- Add an infrastructure-authorized emergency CLI for one account per invocation, including a locked-out sole owner and legacy former members without reliable removal evidence.
- Provide a public confirmation page for delivered links and guidance on contacting a manager. Keep authorized issuance and link delivery separate so automated email can be added later.
- Require a replacement password different from the current password. Apply account-wide session revocation, link invalidation, and redacted audit records to successful credential changes.
- **BREAKING:** invitees choose whether to create an account or use an existing one. Existing accounts must use their current password; invitation acceptance no longer updates their password or profile. Preview, validation, rate limits, and failed acceptance do not disclose account state.

### Out of Scope

- Automated email, a public reset-request API, and a separate infrastructure operator web console.
- Public signup, workspace switching, external identity providers, MFA, and granting workspace access through password recovery.
- Inferring the last role of a former member from incomplete legacy audit history.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `identity/authentication`: Password change, reset token lifecycle and confirmation, and credential verification for existing invitees.
- `identity/workspace-access`: Reset issuance authority, former-member eligibility, and invitation-dependent validity.
- `audit/event-log`: Password lifecycle events and secret redaction.

## Impact

Expected implementation files:

| Area | Files |
|---|---|
| Contract and generated outputs | `contracts/openapi.yaml`, `backend/talipot/schemas/generated/models.py`, `frontend/src/api/generated/index.ts` |
| Database and migration | `backend/alembic/versions/<timestamp>_<revision>_password_recovery.py`, `backend/talipot/models/{__init__,password_reset,member_removal}.py` |
| Backend | `backend/talipot/api/v1/{auth,invitations,members}.py`, `backend/talipot/services/{auth,audit,invitations,members,password_recovery}.py`, `backend/talipot/core/config.py`, `backend/talipot/main.py` |
| Frontend | `frontend/src/app/router.tsx`, `frontend/src/components/layout/app-shell.tsx`, `frontend/src/features/auth/{login-page,accept-invitation-page,account-security-page,reset-password-page}.tsx`, `frontend/src/features/members/{members-page,issue-password-reset-dialog}.tsx`, `frontend/src/features/audit/audit-filter-options.ts`, `frontend/src/lib/api-client.ts`, `frontend/nginx.conf` |
| Tests | `backend/tests/{test_contract,test_auth,test_invitations,test_members,test_audit,test_password_recovery,test_password_recovery_migration}.py`, `frontend/src/features/auth/{login-page,accept-invitation-page,account-security-page,reset-password-page}.test.tsx`, `frontend/src/features/members/members-page.test.tsx`, `frontend/src/features/audit/audit-page.test.tsx`, `frontend/src/lib/api-client.test.ts` |
| Operational guidance | `docs/{product,security,rbac-matrix,api-conventions}.md` |

## Compatibility Impact

- **Classification:** Breaking for the existing-account invitation flow; other password lifecycle operations are additive. No existing user, credential, or membership data is rewritten by migration.
- **Affected consumers:** Console invitees with existing accounts and clients of `POST /v1/invitations/{token}/accept`. Clients send the invitee's selected flow. The existing-account flow uses the current password and cannot update the profile; the account-creation flow still requires a new password and profile.
- **Rollout:** Regenerate clients and deploy the console with the API; communicate the semantic change to direct consumers. Existing valid links remain usable under the new verification rule. Do not offer the old overwrite behavior as a compatibility path. Legacy former members without role evidence use the emergency CLI.
- **Approval:** Approved by the requester during exploration. An invitation must not grant the holder authority to rewrite an existing account's credentials or profile.

## Decisions Requiring User Approval

None.
