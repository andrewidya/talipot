# Design

## Context

The Audit page in `frontend/src/features/audit/` currently uses three text
inputs and passes their values directly to the generated
`useListAuditEvents` hook. The backend applies exact equality for `actor`,
`action`, and `result`, and the audit endpoint already enforces tenant scope,
RBAC, and bounded cursor pagination.

See `proposal.md` and the `audit/event-log` spec delta for the approved
observable behavior.

## Goals / Non-Goals

**Goals:**

- Make the existing exact-match semantics discoverable through appropriate
  controls.
- Let users find a complete Action value without typing its entire name.
- Preserve query-key behavior, cursor reset behavior, manual refresh, and
  existing loading, empty, and error states.
- Keep the implementation within the audit feature folder and existing
  generated-hook boundary.

**Non-Goals:**

- Do not add server-side partial matching, new API parameters, or a global
  audit search query.
- Do not change the Actor ID filter semantics.
- Do not add polling, streaming, or automatic refresh.

## Decisions

### Result uses a fixed-value select

Use the existing base-nova Select primitive for `All`, `ok`, `denied`,
`failed`, and `error`. Selecting `All` stores an empty filter value so the
generated request omits `result`; selecting another option stores the complete
result value.

This is preferred over a free-text input because result values are a small
categorical set and exact matching is the intended API behavior. The option
list is kept in the audit feature rather than changing the API contract.

### Action uses a searchable exact-value combobox

Expose the complete current audit action taxonomy through a searchable,
keyboard-accessible combobox. The catalog is owned by
`frontend/src/features/audit/audit-filter-options.ts` and includes the static
actions currently emitted by the backend:
`acl_label.created`, `api_key.authentication_denied`, `api_key.created`,
`api_key.create_denied`, `api_key.listed`, `api_key.list_denied`,
`api_key.revoked`, `api_key.revoke_denied`, `auth.login_failed`,
`auth.login_succeeded`, `auth.logout`, `authorization.denied`,
`bootstrap.completed`, `chunk.accessed`, `chunk.access_denied`,
`collection.created`, `collection.updated`, `collection.deleted`,
`document.deduplicated`, `document.ingestion_failed`,
`document.ingestion_ready`, `document.ingestion_retry`,
`document.metadata_listed`, `document.metadata_read`, `document.reindex`,
`document.retry`, `document.uploaded`, `invite.accepted`, `invite.created`,
`invite.revoked`, `member.access_changed`, `member.acl_changed`,
`member.removed`, `member.role_changed`, `search.completed`, `search.failed`,
`workspace.settings.denied`, and `workspace.settings.updated`. It also includes
the four dynamic MCP actions: `mcp.search_knowledge`, `mcp.get_document`,
`mcp.list_collections`, and `mcp.ingest_text`.

The combobox keeps local search text separate from the selected filter value.
Editing the search text clears the active action filter, while only selecting
an option submits a complete action value. A fragment with no matches displays
an empty result state and submits no action filter.

If the existing UI primitives do not provide the required combobox behavior,
add the official base-nova `Command` and `Popover` primitives through the
project's shadcn workflow. Do not introduce a separate combobox dependency or
manual transport code.

This is preferred over server-side substring matching because it preserves the
existing API semantics, avoids broad or ambiguous audit queries, and makes
action taxonomy discoverable.

### Actor ID remains a text filter

Keep Actor ID as an exact-match text input. Actor IDs are technical identifiers,
and changing them to partial matching would alter approved behavior and could
produce unnecessarily broad audit results.

### Filter state and pagination remain unchanged

All control changes continue to update the existing filter state and clear the
cursor when a filter changes. The generated `useListAuditEvents` hook remains
the only data-fetching path; no API client or generated file is edited.

## Risks / Trade-offs

- [Risk] The Action option catalog can become stale as new audit actions are
  introduced. → Keep the catalog centralized in
  `audit-filter-options.ts`, test the current supported action values, and make
  future action additions update the catalog in the same change.
- [Risk] Clearing an active Action selection while searching can briefly show
  unfiltered results. → Treat the search text as local combobox state and make
  the selected filter transition explicit in the UI and tests.
- [Risk] Adding combobox primitives can change frontend component inventory. →
  Use the existing base-nova primitives and avoid adding a runtime dependency;
  verify lint, typecheck, tests, and build.

## Migration Plan

No data or deployment migration is required. Deploy the frontend change
alongside the unchanged audit API. Rollback consists of reverting the frontend
commit; existing query parameters and backend behavior remain compatible.

## Database / SQL Impact

No DB/pgvector impact. No tables, columns, constraints, indexes, distance
operators, or query plans change.

## Security / Authorization

No security impact. The backend remains responsible for owner/admin
authorization and tenant predicates. The frontend sends only the same bounded
filter values as before; no secrets, tokens, or protected audit metadata are
introduced. Verification remains the existing audit authorization and tenant
isolation tests plus frontend parameter assertions.

## Compatibility and Quality

- Contract parity: no OpenAPI or generated-client changes.
- Pagination: existing cursor reset and filter preservation remain intact.
- Error handling: existing loading, empty, filtered-empty, forbidden, expired
  session, and generic error states remain unchanged.
- Observability: no new audit events or logging are introduced.
- Verification: run the focused audit page tests, then frontend lint,
  typecheck, full test suite, and production build.

## Decisions Requiring User Approval

None. The Result select, Action searchable exact-value combobox, and unchanged
Actor ID behavior were approved before this design.
