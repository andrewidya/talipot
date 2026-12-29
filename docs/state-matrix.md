# State Matrix — Talipot RAG Admin Console

Status: Draft
Last updated: 2026-12-29
Related: `docs/wireframes.md`, `docs/design-system.md`,
`docs/api-conventions.md`, `docs/testing-strategy.md`

## 1. Purpose

Every screen must define what the user sees for loading, empty, error, partial,
permission, and mutation states. This matrix is the shared checklist for design,
implementation, and tests.

Rules:

- Never show a blank page while data is loading.
- Never show a success state before the server confirms it.
- Never reveal whether a hidden resource exists.
- Every error state offers a next step: retry, go back, clear filters, or contact
  the owner.
- Status is never communicated by color alone.

## 2. State Vocabulary

| State | Meaning | Required UI |
|---|---|---|
| `initial-loading` | First data request in flight | Skeleton matching final layout |
| `refreshing` | Data exists and is being refreshed | Keep content, subtle progress, `aria-busy` |
| `empty` | Request succeeded, no resources exist | Empty state with primary action |
| `filtered-empty` | Request succeeded, filters exclude everything | Empty state with Clear filters |
| `partial` | Some widgets failed or are unavailable | Per-widget error/notice, keep healthy widgets |
| `error` | Request failed | Error panel with Retry |
| `forbidden` | Authenticated but not allowed | Permission state, no hidden data |
| `not-found` | Missing or inaccessible resource | Same 404 state for both cases |
| `rate-limited` | Server rejected due to quota | Retry-after guidance, no auto-loop |
| `offline` | Browser or network unavailable | Offline banner, retry when online |
| `stale` | Cached data may be outdated | Timestamp + Refresh |
| `success` | Mutation confirmed | Toast/inline confirmation, refreshed data |

## 3. App-Level States

| State | Trigger | Behavior |
|---|---|---|
| Auth loading | Session check on boot | Full-page shell skeleton; no login flash |
| Unauthenticated | No valid session | Redirect to Login; preserve safe return path |
| Session expired | 401 during use | Clear client cache, redirect, explain expiry |
| Workspace unavailable | Tenant missing/suspended | Blocking state with sign-out and support path |
| Maintenance | Server 503 with maintenance code | Banner + retry; no data mutation |
| Offline | `navigator.onLine === false` or network error | Offline banner; disable mutations that need server |
| Route not found | Unknown path | Not-found page inside shell if authenticated |
| Route forbidden | Role cannot access page | Forbidden page inside shell, no sidebar data leak |

## 4. Page Matrix

`I` = initial loading, `E` = empty, `F` = filtered empty, `X` = error,
`P` = forbidden/permission, `A` = partial.

| Page | I | E | F | X | P | A |
|---|---|---|---|---|---|---|
| Login | Boot skeleton | n/a | n/a | Credential/network error | n/a | n/a |
| Accept Invite | Invite check skeleton | n/a | n/a | Invalid/expired/used/revoked | n/a | n/a |
| Dashboard | Stat + panel skeletons | Workspace empty state | n/a | Per-panel retry | No page access | Metrics unavailable |
| Documents | Table skeleton | No documents + Upload | No matches + Clear | Table error + Retry | No page access | Some uploads failed |
| Playground | n/a | Idle prompt | No results + Clear filters | Search error + Retry | No page access | Rerank unavailable |
| Collections | Table skeleton | No collections + New | No matches + Clear | Table error + Retry | No page access | Count unavailable |
| API Keys | Table skeleton | No keys + Create | No matches + Clear | Table error + Retry | Read-only/no access | Last-used unavailable |
| MCP Connections | Config skeleton | No read key guidance | n/a | Config load error | No page access | Copy/clipboard unavailable |
| Members | Table skeleton | Owner only + Invite | No matches + Clear | Table error + Retry | No page access | Pending invite expiry unknown |
| Audit | Table skeleton | No events | No matches + Clear | Table error + Retry | No page access | Metadata redacted |
| Settings | Form skeleton | n/a | n/a | Load error + Retry | Safe read-only for editor/viewer; no mutation | Some fields unavailable |

## 5. Data Table Contract

Every table must implement:

- `initial-loading`: 5-8 skeleton rows, stable column widths.
- `refreshing`: existing rows stay; toolbar shows subtle spinner; `aria-busy`.
- `empty`: icon, one-sentence explanation, primary action if allowed.
- `filtered-empty`: explanation + Clear filters, never the create action as the
  only escape.
- `error`: in-table error row or panel with Retry; keep filter values.
- `forbidden`: no table render, no counts, no hidden row placeholders.
- `not-found`: for detail routes, use the same state for missing and unauthorized.
- `row-pending`: row actions disabled; keep row visible; show progress.
- `pagination`: loading next page keeps previous page visible; error offers retry.
- `sort`: preserve sort and filters in URL where practical.
- `stale`: show last-updated time and a refresh action.

Numeric values are right-aligned. IDs and timestamps use monospace. Long names
truncate with a title or detail affordance.

## 6. Mutation States

| Phase | UI |
|---|---|
| Idle | Enabled action |
| Validating | Inline field errors; submit disabled only for known invalid input |
| Submitting | Button spinner, disabled duplicate action, preserve input |
| Success | Toast or inline confirmation; refresh affected data; close dialog |
| Field error | Keep dialog open; focus first invalid field; map server errors |
| Server error | Keep dialog open; show retryable error; preserve values |
| Conflict | Explain conflict; offer reload or merge path |
| Forbidden | Close or disable form; explain required role |
| Rate limited | Show retry-after; do not auto-retry in a loop |
| Timeout | Offer retry; state whether the action may have succeeded |

Rules:

- Destructive actions require a confirmation naming the resource.
- Invite creation, upload, and other non-idempotent actions must use the API
  contract's idempotency behavior.
- Optimistic updates are allowed only when rollback is clear. Default to
  server-confirmed updates.
- Disable the submit button during flight, but do not clear user input on failure.
- After success, refresh the list or detail from the server; do not trust the
  mutation response alone when the contract does not guarantee full state.
- Document deletion is never optimistic. While submitting, disable duplicate
  actions; on success close the dialog, invalidate list/detail data, and remove
  the deleted row. A `404` means the document is no longer available.

## 7. Ingestion States

Document status values: `queued`, `processing`, `ready`, `failed`, `retrying`.

| Status | Badge | Detail | Allowed actions |
|---|---|---|---|
| `queued` | Neutral + clock | Queue position/age if available | Inspect, cancel if supported |
| `processing` | Accent + spinner | Stage and progress if available | Inspect |
| `ready` | Teal + check | Chunk count, completed time | Inspect, delete |
| `failed` | Red + alert | Reason, attempt count | Inspect, retry, delete |
| `retrying` | Amber + rotate | Next attempt if available | Inspect |

Polling:

- Poll the documents list only while a visible row is `queued`, `processing`, or
  `retrying`.
- Pause polling when the tab is hidden.
- Stop after terminal state or repeated failures; offer manual refresh.
- Never poll faster than the API contract permits.
- Upload progress is per file. A failed file does not fail the whole batch unless
  the contract says so.

## 8. Forms

- Persistent labels; no placeholder-only labels.
- Inline validation on blur, then on change after first error.
- Server field errors map to fields; unknown errors go to a form-level alert.
- `aria-describedby` connects help text and errors to inputs.
- Dirty form guard on navigation when changes would be lost.
- Save bar appears on dirty; saving disables fields but preserves values.
- Success clears dirty state and shows a confirmation.
- Read-only mode uses plain text or disabled controls with an explanation, not
  hidden fields.
- Theme control in Settings and topbar stays in sync.

## 9. Destructive Actions

| Action | Confirmation | Guard |
|---|---|---|
| Delete document | Type-free confirm with document name | Owner/admin, or editor whose ACL roles contain every document label |
| Delete collection | Confirm; blocked when documents exist | Shows blocking count |
| Revoke API key | Confirm with key name; immediate effect | Admin/owner |
| Remove member | Confirm with member identity | Cannot remove last owner |
| Change member role | Confirm with resulting access | Cannot demote last owner |
| Revoke invite | Confirm with invite identity | Admin/owner |
| Delete workspace | Strong confirm + typed slug | Owner only, post-MVP unless contract supports |

Cancel is always available and focused safely. Destructive confirmations never
default-focus the destructive button.

## 10. Polling and Freshness

- Dashboard metrics: refresh every 30 seconds while visible; include manual refresh.
- Operational summary widgets show a last-updated timestamp and retain healthy
  widgets when another summary section is unavailable.
- Documents: refresh every 5 seconds while an active ingestion row is visible.
- Audit: manual refresh; no background polling.
- Playground: no polling.
- Members and settings: manual refresh; refetch after mutations.
- Show "Updated just now" or a timestamp when data is older than the refresh window.
- Do not stack overlapping requests; cancel or ignore stale responses.

## 11. Permission States

- `forbidden` pages never render counts, names, or row skeletons from hidden data.
- A disabled action includes a reason and the required role.
- Cross-tenant resource IDs return the same not-found state as missing IDs.
- API key scope failures explain the missing scope, not the hidden resource.
- ACL-filtered search results are labeled as filtered; never imply that hidden
  documents exist.
- Unauthenticated users are redirected without leaking the attempted resource name.

## 12. Accessibility States

- Loading regions use `aria-busy="true"` and a text status.
- Toasts and async results use a polite live region; errors use assertive only when
  action is required.
- Focus moves to the first error on validation failure.
- Dialogs trap focus, restore focus on close, and close on Escape unless submitting.
- Status badges include text, not only color or icon.
- Charts have a text summary and data table alternative.
- Respect `prefers-reduced-motion`; spinners remain but avoid decorative motion.
- Keyboard users can reach filters, table actions, pagination, and dialogs.

## 13. Acceptance

- [ ] Every page implements its row in the page matrix.
- [ ] Every table implements the data table contract.
- [ ] Every mutation implements the mutation state table.
- [ ] Ingestion polling starts and stops correctly.
- [ ] Forbidden and not-found states do not leak hidden data.
- [ ] Destructive confirmations name the resource and protect the last owner.
- [ ] Loading, empty, error, and success are verified in tests or manual QA.
- [ ] Screen reader and keyboard checks cover dialogs, tables, and errors.
