# Wireframes — Talipot RAG Admin Console

Status: Draft
Last updated: 2026-12-29
Related: `docs/design-system.md`, `docs/design-tokens.md`,
`docs/rbac-matrix.md`, `docs/api-conventions.md`

## 1. Scope

These are structural wireframes for the 11 MVP admin pages. They define regions,
hierarchy, actions, responsive behavior, and the states that must be designed
before implementation.

They are not visual mockups. Color, type, spacing, and component styling come from
`docs/design-tokens.md`.

## 2. Baseline Shell

Desktop baseline: 1440px. Sidebar 240px expanded, 64px collapsed. Topbar 56px.
Content max 90rem with 32px gutters.

```text
┌──────────────────┬─────────────────────────────────────────────────────────┐
│ Talipot RAG        │ Breadcrumb / workspace badge       Theme  Account menu  │
│ [<] collapse     ├─────────────────────────────────────────────────────────┤
│                  │ Page header                                             │
│ Dashboard        │ Title                                      [Primary]     │
│ Documents        │ One-sentence description                                │
│ Playground       │                                                         │
│ Collections      ├─────────────────────────────────────────────────────────┤
│ API Keys         │ Optional filter bar                                     │
│ MCP Connections  │                                                         │
│ Members          │ Content                                                 │
│ Audit            │                                                         │
│ Settings         │                                                         │
│                  │                                                         │
│ User / tenant    │                                                         │
└──────────────────┴─────────────────────────────────────────────────────────┘
```

Shell rules:

- Sidebar is collapsible in the MVP. The toggle has an accessible label and
  persists the collapsed state.
- Active nav item uses `--sidebar-accent` with `aria-current="page"`.
- Topbar contains breadcrumbs, workspace badge, theme toggle, and account menu.
- Main content is a `<main>` landmark with a skip link from the top of the page.
- Mobile: sidebar becomes a sheet; topbar shows menu, workspace, and account.
- Data tables scroll horizontally on small screens. They do not become cards.

## 3. Page Access

| Page | Anonymous | Viewer | Editor | Admin | Owner |
|---|---|---|---|---|---|
| Login | Yes | Redirect | Redirect | Redirect | Redirect |
| Accept Invite | Yes, with valid token | Yes | Yes | Yes | Yes |
| Dashboard | No | Read | Read | Read | Read |
| Documents | No | Read visible docs | Create/update/delete ACL-contained docs | Manage metadata + ACL + delete | Manage metadata + ACL + delete |
| Playground | No | Search own ACL | Search own ACL | Search own ACL | Search own ACL |
| Collections | No | Read | Read | Create/update/delete | Create/update/delete |
| API Keys | No | No | No | Manage | Manage |
| MCP Connections | No | No | No | Read/copy | Read/copy |
| Members | No | No | No | Invite/update/remove non-owner | Full, last-owner guard |
| Audit | No | No | No | Read | Read |
| Settings | No | Read safe settings | Read safe settings | Read/update workspace settings | Full |

Denied pages return a permission state that does not reveal hidden resources.

## 4. Login

```text
┌──────────────────────────────────────────────────────────┐
│                        Talipot RAG                         │
│                                                          │
│                 ┌──────────────────────┐                 │
│                 │ Sign in              │                 │
│                 │ Use your workspace   │                 │
│                 │ account.             │                 │
│                 │                      │                 │
│                 │ Email                │                 │
│                 │ [__________________] │                 │
│                 │ Password             │                 │
│                 │ [__________________] │                 │
│                 │                      │                 │
│                 │ [ Sign in          ] │                 │
│                 │                      │                 │
│                 │ error alert here     │                 │
│                 └──────────────────────┘                 │
│                                                          │
│              No self-serve signup in MVP.                │
└──────────────────────────────────────────────────────────┘
```

- Centered card, max 400px, no app shell.
- Fields: email, password. Persistent labels, autocomplete attributes.
- Primary action: Sign in. No secondary marketing links.
- Error alert: invalid credentials, rate limited, session expired, workspace
  unavailable. Use generic wording for invalid credentials.
- Loading: button spinner and disabled fields; keep values.
- Rate-limited state shows retry guidance without exposing whether the account
  exists.

## 5. Accept Invite

```text
┌──────────────────────────────────────────────────────────┐
│                        Talipot RAG                         │
│                                                          │
│            ┌──────────────────────────────┐              │
│            │ Join Acme Knowledge          │              │
│            │ You were invited as Editor.  │              │
│            │                              │              │
│            │ Role       Editor            │              │
│            │ ACL labels [finance] [legal] │              │
│            │ Invite     expires in 6 days │              │
│            │                              │              │
│            │ [ Accept invitation       ]  │              │
│            │                              │              │
│            │ invalid / expired notice     │              │
│            └──────────────────────────────┘              │
└──────────────────────────────────────────────────────────┘
```

- Centered card, max 480px, no app shell.
- Show workspace, role, ACL labels, and expiry before acceptance.
- States: valid, expired, already used, revoked, malformed token, accepting,
  accepted.
- Invalid states do not reveal whether a workspace or member exists.
- Acceptance requires authentication or creates a session through the invite
  flow, per API contract. Do not invent a second auth path in the UI.

## 6. Dashboard

```text
Page header: Dashboard                         [Upload document]
Workspace health at a glance.

┌────────────┐ ┌────────────┐ ┌────────────┐ ┌────────────┐
│ Ready      │ │ Processing │ │ Failed     │ │ Queries 24h│
│ 1,284      │ │ 12         │ │ 3          │ │ 8,420      │
└────────────┘ └────────────┘ └────────────┘ └────────────┘

┌──────────────────────────────┐ ┌──────────────────────────────┐
│ Queue health                 │ │ Recent documents             │
│ queued / processing / failed │ │ name  status  updated         │
│ retry guidance               │ │ ...                           │
└──────────────────────────────┘ └──────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│ Query volume (last 7 days)                                   │
│ [chart]                                                      │
└──────────────────────────────────────────────────────────────┘
```

- Primary action: Upload document. Secondary: View failed documents.
- Four stat cards at `xl`, two at `md`, one at mobile.
- Queue health: queued, processing, failed, oldest queued age. Link to filtered
  Documents.
- Recent documents: 5 rows, status badge, collection, updated time.
- Query volume chart: 7 days. If metrics unavailable, show a partial-data notice
  instead of a broken chart.
- Empty workspace: replace panels with a single empty state and Upload action.
- No document content or query text appears on the dashboard.

## 7. Documents

```text
Page header: Documents                         [Upload document]
Ingest, inspect, and repair workspace documents.

[Search name........] [Collection v] [Status v] [ACL label v] [Clear]

┌──────────────────────────────────────────────────────────────────────────┐
│ Name                    Status       Collection   ACL        Chunks  ... │
├──────────────────────────────────────────────────────────────────────────┤
│ Q4 security review.pdf  [Ready]      Security     finance    42      ... │
│ Vendor policy.docx      [Processing] Legal        legal      12      ... │
│ Broken scan.pdf         [Failed]     Operations   ops        0       ... │
└──────────────────────────────────────────────────────────────────────────┘

Detail sheet (opens from row):
┌──────────────────────────────┐
│ Q4 security review.pdf       │
│ Ready · 42 chunks            │
│ Metadata                     │
│ Ingestion timeline           │
│ ACL labels                   │
│ [Inspect chunks] [Retry]     │
│ [Delete]                     │
└──────────────────────────────┘
```

- Primary action: Upload document. Upload opens a dropzone dialog or dedicated
  upload surface; max 25 MB per file, supported formats only.
- Filter bar: search, collection, status, ACL label, date. Clear-all.
- Table columns: name, status, collection, ACL labels, chunk count, updated,
  row actions. Numeric values right-aligned and monospace where appropriate.
- Row actions: Inspect, Retry (failed only), Delete (with confirm). No inline
  editing of ACL for editors.
- Detail sheet: metadata, ingestion timeline, chunk count, chunk inspector,
  retry, delete. ACL changes are admin/owner only and confirmed.
- Delete opens a destructive confirmation dialog naming the document and stating
  that metadata, ingestion data, and the private source file are permanently
  removed. Editors see the action only when every document ACL label is held.
- During deletion the confirm button is disabled. On `204`, close the dialog,
  invalidate list/detail data, and remove the row. `403`, `404`, and session
  expiry use safe messages without exposing hidden resources.
- Upload progress is per file. Failed files show reason and retry.
- Empty state: "No documents yet." with Upload action.
- Filtered-empty: "No documents match these filters." with Clear filters.
- Cross-tenant or missing document ID: same not-found state.

## 8. Playground

```text
Page header: Playground
Test retrieval with the same authorization path as the API.

┌─────────────────────────────┬─────────────────────────────────────────────┐
│ Query                       │ 12 results · 184 ms total                   │
│ [textarea]                  │ retrieval 96 ms · rerank 72 ms · total ...  │
│                             │                                             │
│ Collection [All v]          │ ┌─────────────────────────────────────────┐ │
│ ACL labels [finance]        │ │ #1 0.91  Q4 security review.pdf         │ │
│ Top K [10]                  │ │ chunk 4 · [finance] [legal]             │ │
│ [x] Rerank                  │ │ excerpt ...                             │ │
│                             │ │ [Open citation] [Copy chunk ID]         │ │
│ [Run search]                │ └─────────────────────────────────────────┘ │
│                             │                                             │
│ Request preview / curl      │ ┌─────────────────────────────────────────┐ │
│ [copy]                      │ │ #2 0.84 ...                             │ │
└─────────────────────────────┴─────────────────────────────────────────────┘
```

- Split layout at `lg`; stacked below.
- Left panel: query textarea (reading size, max 2000 chars), collection, ACL
  filter, top-k (max 50), rerank toggle, Run search, request preview.
- Right panel: result count, latency breakdown, result cards.
- Result card: rank, score, document title, chunk index, ACL labels, excerpt,
  citation action, copy chunk ID. No generated answer.
- States: idle, running, results, no results, ACL-filtered empty, timeout, rate
  limited, error.
- No-results copy distinguishes "no match" from "filtered by ACL" when the API
  can tell. Never imply hidden content exists.
- Request preview uses a placeholder key, never a real secret.

## 9. Collections

```text
Page header: Collections                       [New collection]
Group documents and configure chunking.

┌──────────────────────────────────────────────────────────────────────────┐
│ Name              Documents   Chunk size   Overlap   Created      Actions│
├──────────────────────────────────────────────────────────────────────────┤
│ Security          128         800          120       2026-11-02   ...    │
│ Legal             64          600          80        2026-10-18   ...    │
└──────────────────────────────────────────────────────────────────────────┘

Create / edit dialog:
┌──────────────────────────────┐
│ New collection               │
│ Name [____________________]  │
│ Description [_____________]  │
│ Chunk size [800]             │
│ Overlap [120]                │
│ Embedding model  E5 small    │
│ [Cancel] [Create collection] │
└──────────────────────────────┘
```

- Primary action: New collection.
- Table: name, document count, chunk size, overlap, created, actions.
- Create/edit dialog: name, description, chunk size, overlap. Embedding model is
  read-only in MVP.
- Delete is blocked when documents exist; show the blocking count.
- Empty state: "No collections yet." with New collection.
- Validation: chunk size and overlap bounds; overlap must be less than chunk size.

## 10. API Keys

```text
Page header: API Keys                          [Create key]
Scoped credentials for REST and MCP clients.

┌──────────────────────────────────────────────────────────────────────────┐
│ Name          Prefix       Scopes        ACL roles     Last used   ...   │
├──────────────────────────────────────────────────────────────────────────┤
│ Agent prod    tlpt_ab12...  read          finance       2 min ago   ...   │
│ Ingest bot    tlpt_cd34...  ingest        legal         1 day ago   ...   │
└──────────────────────────────────────────────────────────────────────────┘

Create dialog:
┌──────────────────────────────────────┐
│ Create API key                       │
│ Name [__________________________]    │
│ Scopes [x] read  [ ] ingest          │
│ ACL labels [finance] [legal]         │
│ Expiry [Never v]                     │
│ [Cancel] [Create key]                │
└──────────────────────────────────────┘

Secret reveal (one time):
┌──────────────────────────────────────┐
│ Copy this key now                    │
│ tlpt_ab12_secret...        [Copy]     │
│ It cannot be shown again.            │
│ [I have stored it]                   │
└──────────────────────────────────────┘
```

- Primary action: Create key.
- Table: name, prefix, scopes, ACL roles, last used, expiry, status, actions.
- Create form: name, scopes (`read`, `ingest`), ACL labels, expiry.
- Secret reveal is a blocking dialog with a one-time value and explicit copy
  feedback. Dismissing requires acknowledgement.
- Revoke requires confirmation with the key name and immediate-effect warning.
- Empty state explains that keys are needed for REST/MCP clients.
- No admin scope in the MVP.

## 11. MCP Connections

```text
Page header: MCP Connections
Connect MCP clients to this workspace.

[ Streamable HTTP ] [ stdio ]

Endpoint
https://api.example.com/mcp                    [Copy]

Authentication
Authorization: Bearer ${TALIPOT_API_KEY}     [Copy]

Client configuration
┌──────────────────────────────────────────────┐
│ { "mcpServers": { ... } }                    │
│                                      [Copy]  │
└──────────────────────────────────────────────┘

Setup steps
1. Create an API key with read scope.
2. Set TALIPOT_API_KEY in the client environment.
3. Add the configuration and run a search tool.
```

- Tabs: Streamable HTTP and stdio.
- Show endpoint, auth header, and copyable client config. Never show a real key.
- stdio example reads the key from the environment, never argv.
- States: no read-scoped key, copy failure, connection denied guidance.
- No live secret manager, no database access from the browser.

## 12. Members

```text
Page header: Members                           [Invite member]
Manage roles, ACL labels, and pending invites.

┌──────────────────────────────────────────────────────────────────────────┐
│ Member              Role      ACL labels        Status     Last active   │
├──────────────────────────────────────────────────────────────────────────┤
│ ana@example.com     Owner     finance, legal    Active     2 min ago     │
│ budi@example.com    Editor    finance            Active     1 hour ago    │
│ citra@example.com   Viewer    legal              Pending    —             │
└──────────────────────────────────────────────────────────────────────────┘

Invite dialog:
┌──────────────────────────────────────┐
│ Invite member                        │
│ Email [__________________________]   │
│ Role [Editor v]                      │
│ ACL labels [finance] [legal]         │
│ [Cancel] [Create invite link]        │
└──────────────────────────────────────┘

Invite link reveal:
┌──────────────────────────────────────┐
│ Invite link created                  │
│ https://.../invite/...     [Copy]    │
│ Share it securely. Expires in 7 days.│
│ [Done]                               │
└──────────────────────────────────────┘
```

- Primary action: Invite member.
- Table: member, role, ACL labels, status, last active, actions.
- Invite dialog: email, role, ACL labels. No email delivery in MVP; show a one-time
  copyable link after creation.
- Row actions: Edit role/ACL, Revoke invite, Remove member. Owner protection and
  last-owner guard apply.
- Role/ACL changes explain the resulting access and require confirmation.
- Pending invites show expiry and revoke.
- Empty state: "No members yet."; the owner still sees themselves.

## 13. Audit

```text
Page header: Audit
Read-only record of administrative and authorization events.

[Actor v] [Action v] [Result v] [Resource v] [Date range] [Clear]

┌──────────────────────────────────────────────────────────────────────────┐
│ Time                 Actor          Action              Target    Result  │
├──────────────────────────────────────────────────────────────────────────┤
│ 2026-12-16 10:42:11  ana@...        member.role_changed   budi@...  ok      │
│ 2026-12-16 10:40:02  api:tlpt_ab12   search.denied         doc_123   denied  │
└──────────────────────────────────────────────────────────────────────────┘

Detail sheet:
┌──────────────────────────────┐
│ event id / request id        │
│ actor / action / target      │
│ result / timestamp           │
│ redacted metadata JSON       │
└──────────────────────────────┘
```

- Read-only. No edit or delete actions.
- Filters: actor, action, result, resource type, date range. Clear-all.
- Table: time, actor, action, target, result, request ID. Monospace for IDs.
- Detail sheet: redacted metadata, request ID, timestamp, result, reason.
- Empty state: "No audit events yet."
- Filtered-empty: "No events match these filters." with Clear filters.
- Never show secrets, tokens, passwords, or document content.
- Export is post-MVP.

## 14. Settings

```text
Page header: Settings
Workspace configuration and preferences.

┌──────────────────────────────────────────────────────────────┐
│ Workspace                                                    │
│ Name [Acme Knowledge________________]                        │
│ Slug acme-knowledge                                          │
│                                                              │
│ Retrieval defaults                                           │
│ Top K [10]   [x] Rerank by default                           │
│                                                              │
│ Retention                                                    │
│ Audit retention [90 days]                                    │
│                                                              │
│ Appearance                                                   │
│ Theme [System v]                                             │
│                                                              │
│ Danger zone                                                  │
│ Transfer ownership / Delete workspace                        │
└──────────────────────────────────────────────────────────────┘

[Unsaved changes]                            [Discard] [Save]
```

- Sections: Workspace, Retrieval defaults, Retention, Appearance, Danger zone.
- Save bar appears when dirty; saving disables the form and preserves values.
- Admin can read/update workspace settings; owner-only actions are clearly marked.
- Theme control is also available in the topbar. Keep the two in sync.
- Danger-zone actions require explicit confirmation and are post-MVP unless the
  API contract supports them. Disabled actions explain why.
- Permission state for viewers/editors: no access to settings.

## 15. Responsive Rules

- `>= 1024px`: sidebar visible, content grid as drawn.
- `768-1023px`: sidebar sheet, page gutters 24px, two-column grids collapse to one
  where needed, tables scroll.
- `< 768px`: topbar with menu, page gutters 16px, forms single column, actions wrap
  below titles, tables scroll horizontally.
- Dialogs become full-width sheets on mobile.
- Never hide primary actions behind overflow menus on mobile.
- Chunk reading max width remains 46rem; code blocks scroll horizontally.

## 16. Acceptance

- [ ] All 11 pages have a structural wireframe.
- [ ] Every page names its primary action and key regions.
- [ ] Every page references the common state matrix.
- [ ] Responsive behavior is defined for desktop, tablet, and mobile.
- [ ] Permission behavior matches `docs/rbac-matrix.md`.
- [ ] No page introduces a second design language or a new primitive.
- [ ] No page relies on color alone for status, score, or permission.
