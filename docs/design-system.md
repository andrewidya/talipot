# Design System — Talipot RAG

Status: Draft
Last updated: 2026-12-29
Related: `docs/product.md`, `docs/rbac-matrix.md`, `docs/architecture.md`,
`docs/api-conventions.md`, `docs/security.md`, `docs/testing-strategy.md`,
`docs/design-tokens.md`

## 1. Purpose

The design system defines how the Talipot RAG admin console looks, behaves, and
communicates. It is the contract between product intent, frontend components, and
the token layer in `docs/design-tokens.md`.

The console is an operations surface for ingestion, retrieval diagnostics, access
control, and MCP setup. It is not a marketing site, chat product, or generic
dashboard template.

## 2. Non-goals

- Answer generation UI or chat transcript patterns.
- Consumer onboarding, billing, or marketing pages.
- A component library published outside this repository.
- A custom router, state manager, or charting library.
- Compact density in the MVP; it is designed for later without blocking the
  comfortable layout.

## 3. Design Principles

1. **Calm over decorative.** Neutral surfaces, one accent, quiet borders, and
   restrained motion. Data earns the visual attention.
2. **Operational clarity.** Status, ownership, ACL labels, scores, and latency are
   visible where decisions happen. No hidden critical state.
3. **Density with air.** Comfortable tables and forms, 14px UI text, 44px data
   rows, and generous page gutters. Dense does not mean cramped.
4. **Explain the system.** Empty, loading, failed, and partial states say what
   happened and what to do next.
5. **Trust is visible.** Destructive actions are explicit, secrets are one-time,
   permission changes are confirmed, and audit context is reachable.
6. **Accessible by default.** Keyboard, focus, contrast, semantics, and reduced
   motion are part of the component contract, not a later audit.
7. **One visual language.** REST, MCP, ingestion, and access control use the same
   status vocabulary and layout grammar.

## 4. Visual Direction

The visual language is a calm technical console:

- Cool, lightly teal-tinted neutrals rather than pure gray.
- Deep teal as the only brand accent.
- Strong typography and alignment instead of shadows and gradients.
- Thin borders, low-elevation cards, and restrained elevation for overlays.
- Monospace only for identifiers, keys, code, scores, and latency.
- No full-page illustrations. Empty states use a small icon, a clear sentence,
  and one action.

Light and dark themes are first-class. Dark mode is designed, not inverted.

## 5. Color

The normative values and contrast pairs live in `docs/design-tokens.md`.

### 5.1 Roles

- **Background:** app canvas, lightly tinted.
- **Card / popover:** content surfaces, one step lighter than the canvas in light
  mode and one step lighter in dark mode.
- **Primary:** deep teal for the main action, active navigation, and focus.
- **Accent:** pale teal for selected rows, active nav backgrounds, and subtle
  callouts. Never use accent as a second primary button.
- **Muted:** secondary surfaces and metadata.
- **Destructive:** deletion, revocation, and irreversible actions only.
- **Status:** queued, processing, ready, warning, failed. Status always includes
  text or an icon, never color alone.
- **Charts:** categorical series only. Status colors and chart colors are not
  interchangeable.

### 5.2 Rules

- Use semantic tokens, never raw hex, `rgb()`, or `oklch()` in components.
- Use opacity modifiers on decorative surfaces only. Do not reduce opacity on
  text-bearing primary buttons; use `--primary-hover` and `--primary-active`.
- Do not use color as the only signal for ingestion status, score quality, or
  permission.
- One primary action per page region. Secondary actions use outline or ghost.
- Destructive actions never use teal.
- Charts and status badges must pass the contrast checks in
  `docs/design-tokens.md`.

## 6. Typography

### 6.1 Families

- **Sans:** Geist Variable for all UI, headings, tables, and body copy.
- **Mono:** JetBrains Mono Variable for code, API keys, IDs, chunk indexes,
  scores, latency, and ciphertext-like values.

Add `@fontsource-variable/jetbrains-mono` when the token layer is implemented.
Geist is already installed.

### 6.2 Scale

| Role | Size | Line height | Weight | Usage |
|---|---:|---:|---:|---|
| Micro | 11px | 14px | 500 | Dense metadata, chart labels |
| Caption | 12px | 16px | 400/500 | Helper text, table headers, badges |
| UI | 14px | 20px | 400/500 | Default controls, tables, nav |
| Reading | 16px | 26px | 400 | Chunk content, long descriptions |
| Section title | 18px | 24px | 600 | Card and dialog titles |
| Page title | 22px | 28px | 600 | Page headers |
| Display | 28px | 34px | 600 | Login and empty-workspace hero |

- Body defaults to 14px. Set it on `body`, not on `html`; keep the root at 16px so
  Tailwind spacing remains on a 4px grid.
- Product roles use aliases: `text-ui`, `text-reading`, `text-section`,
  `text-page`, `text-display`. Standard `text-sm` through `text-3xl` remain
  Tailwind/shadcn defaults.
- Headings use 600 maximum. Do not use 700 or 800.
- Do not uppercase sentences. Uppercase is limited to short eyebrow labels with
  wide tracking, and is optional.
- Numeric tables use tabular figures where available.
- Chunk content uses the reading size and a maximum line length of 46rem.

### 6.3 Content width

- Admin content: max 90rem, with responsive page gutters.
- Forms: max 32rem for single-column fields.
- Chunk reading: max 46rem.
- Citations and code blocks: max 46rem, horizontally scrollable when needed.

## 7. Layout and Spacing

### 7.1 App shell

- Sidebar: 240px expanded, 64px collapsed. Collapsible in the MVP with an
  accessible toggle; persist the collapsed state. On mobile it becomes a sheet.
- Topbar: 56px.
- Content: fluid, max 90rem, 16px mobile / 24px tablet / 32px desktop gutters.
- Mobile: sidebar becomes a sheet; topbar remains. Tables scroll horizontally
  rather than collapsing into cards.
- Page header: title, one-sentence description, primary action, optional
  secondary actions. Keep the action group aligned to the title baseline.

### 7.2 Spacing

- Base unit: 4px. Use Tailwind spacing utilities; do not invent a second scale.
- Common gaps: 8px inside controls, 12px between related fields, 16px between
  cards, 24px between sections, 32px between page regions.
- Card padding: 20px desktop, 16px mobile.
- Table row height: 44px. Table header: 40px.
- Control heights: 28px small, 32px default, 36px large.

### 7.3 Grid

- Dashboard: 4 stat cards at `xl`, 2 at `md`, 1 at mobile.
- Documents, keys, members, audit: full-width table with a filter bar.
- Playground: query panel and results split at `lg`; stacked below.
- Settings: single column of sections, max 48rem.

## 8. Shape, Elevation, and Motion

- Radius: 10px base; 6px small controls, 8px inputs/buttons, 10px cards, 14px
  dialogs. Pills are for badges only.
- Borders: 1px. Light mode uses low-contrast dividers; dark mode uses borders
  instead of shadows for structure. Interactive boundaries use
  `--control-border`, not the decorative `--border`.
- Elevation: cards use `shadow-xs`; popovers and dialogs use `shadow-overlay`.
  Avoid stacked shadows and glassmorphism.
- Motion: 120ms for hover/focus, 180ms for popovers/dialogs, 280ms for sheets.
  Use opacity/transform only. Respect `prefers-reduced-motion`.
- No looping decorative animation. Skeleton shimmer is optional and must stop
  under reduced motion.

## 9. Iconography

- Use `lucide-react` at 16px, 20px, or 24px. Match stroke width to size; do not mix
  filled and outline icons in one surface.
- Icons are paired with text except in icon-only buttons, which require an
  accessible label and a tooltip.
- Status icons: clock (queued), spinner/loader (processing), check (ready),
  triangle (warning), x-circle (failed).
- Do not use icons as the only indicator of permission, status, or score.

## 10. Component Inventory

### 10.1 Primitives

All entries below are shadcn registry primitives. Install them with the shadcn CLI
first, keep the generated files in `components/ui/`, then customize tokens and
variants. Do not hand-author a parallel primitive.

| Component | Required variants / states | Notes |
|---|---|---|
| Button | primary, secondary, outline, ghost, destructive, link; sm/md/lg/icon; loading, disabled | One primary per region |
| Input | default, focus, invalid, disabled, read-only | 32px default height |
| Textarea | default, focus, invalid, disabled, resizable | Chunk/query text uses 16px |
| Select | default, focus, invalid, disabled | Base UI popover |
| Checkbox / Switch | checked, unchecked, indeterminate, disabled | Label always present |
| Label | default, required, disabled | 12px medium |
| Badge | neutral, accent, status, outline | Status includes icon/text |
| Tabs | underline, active, disabled | No boxed tabs in the main shell |
| Dialog | default, destructive, form, loading | Focus trap, escape, return focus |
| Sheet / Drawer | detail, filter, mobile nav | 448px desktop |
| Dropdown menu | default, destructive item, disabled | Keyboard navigable |
| Tooltip | default, delayed | Supplements, never replaces labels |
| Table | header, row, selected, hover, empty, loading | 44px rows |
| Pagination | page, prev/next, disabled | Show total when known |
| Progress | determinate, indeterminate | 6px height |
| Skeleton | text, row, card | Reduced-motion safe |
| Alert | info, warning, destructive | Inline, not toast-only |
| Toast | success, error, info | Persistent for actionable errors |
| Separator | horizontal, vertical | Use sparingly |
| Avatar | initials, image, fallback | 24/32px |
| Copy field | default, copied, error | Reveal/copy for secrets |

### 10.2 App components

| Component | Purpose |
|---|---|
| `AppShell` | Sidebar, topbar, content landmark, skip link |
| `SidebarNav` | Workspace switcher, primary nav, footer account menu |
| `PageHeader` | Title, description, actions, breadcrumb slot |
| `FilterBar` | Search, collection, status, ACL, date; clear-all |
| `DataTable` | Sticky header, row actions, selection, empty/loading/error |
| `EmptyState` | Icon, explanation, one primary action |
| `ErrorState` | What failed, next step, request ID, retry |
| `StatusBadge` | Queued, processing, ready, warning, failed |
| `AclLabelGroup` | Label chips with overflow count and tooltip |
| `RoleBadge` | Owner/admin/editor/viewer, neutral unless owner |
| `ScoreBar` | Numeric score plus accessible label and bar |
| `CitationCard` | Document title, chunk index, score, ACL labels, source link |
| `ChunkViewer` | Chunk text, metadata, neighboring chunks, copy |
| `UploadDropzone` | Drag/drop, file picker, constraints, per-file status |
| `SecretReveal` | One-time API key display, copy, dismiss, warning |
| `CopyCodeBlock` | MCP config and curl examples with copy feedback |
| `ConfirmDialog` | Destructive confirmation with consequence text |
| `AuditEventRow` | Actor, action, target, result, time, request ID |
| `MemberRoleEditor` | Role and ACL labels with permission explanation |
| `ThemeToggle` | Light/dark/system, no layout shift |

## 11. Page Patterns

| Page | Layout | Primary action | Key content | Notable states |
|---|---|---|---|---|
| Login | Centered card, no shell | Sign in | Email, password, error, workspace hint | Invalid credentials, locked/rate-limited, session expired |
| Accept Invite | Centered card | Accept invitation | Workspace, role, ACL labels, expiry | Invalid, expired, already used, email mismatch |
| Dashboard | Stat cards + two-column panels | Upload document | Ready/failed counts, queue depth, recent docs, query volume | No documents, worker backlog, partial metrics |
| Documents | Filter bar + table + detail sheet | Upload | Status, collection, ACL, chunks, updated | Queued/processing/ready/failed, retry, hard-delete |
| Playground | Query panel + results | Run search | Query, filters, top-k, results, scores, latency | No results, ACL-filtered note, timeout, rate limit |
| Collections | Table + create/edit dialog | New collection | Document count, chunk config, created | Empty, in use, delete blocked |
| API Keys | Table + create dialog | Create key | Prefix, scopes, ACL roles, last used, expiry | One-time secret, revoked, expired, no keys |
| MCP Connections | Tabs for HTTP/stdio + code blocks | Copy config | Endpoint, auth header, client snippets, test instructions | Missing key, copy failure, connection denied |
| Members | Table + invite dialog | Invite member | Role, ACL labels, status, last active | Pending invite, expired, owner protection |
| Audit | Filter bar + table + detail sheet | Export (later) | Actor, action, target, result, time, request ID | Empty, filtered-empty, metadata redacted |
| Settings | Sectioned form | Save changes | Workspace, retrieval defaults, retention, theme, danger zone | Dirty form, save error, unsaved changes |

### 11.1 Documents

- Upload is the primary action. The table is the default view.
- Status is a badge with icon and text. Failed rows expose the failure reason and
  a retry action.
- ACL labels are always visible in the row or detail sheet. Editors see only
  labels they hold; admins see all labels with an administration marker.
- The detail sheet shows metadata, chunk count, ingestion timeline, and a link to
  the chunk inspector. Chunk content is text, never HTML.
- Owners/admins see a destructive Delete action for every tenant document.
  Editors see it only when all document ACL labels are held by the session.
  Viewers and API-key-authenticated clients never see the action.
- The delete dialog states that metadata, ingestion data, and the private source
  file are permanently removed. It uses server-confirmed mutation only, disables
  duplicate submission, and presents safe `401`, `403`, `404`, and retryable
  failure messages.

### 11.2 Playground

- The query panel includes query text, collection, ACL filter, top-k, and rerank.
- Results show rank, score, document title, chunk index, ACL labels, and citation
  metadata. No generated answer appears.
- Show a compact latency breakdown: retrieval, rerank, total. Use monospace for
  numbers.
- If results are empty, explain whether the cause is no match or ACL filtering.
- Provide a copyable curl example, but never include a real API key.

### 11.3 API Keys and MCP

- The secret is shown once in a modal, with a warning that it cannot be retrieved
  again. Copy feedback is explicit.
- Scopes are checkboxes with plain-language descriptions. `read` and `ingest`
  only; no admin scope in the MVP.
- MCP snippets use `${TALIPOT_API_KEY}` placeholders. The stdio example reads
  the key from the environment, never from argv.
- The MCP page is documentation plus copy actions, not a live secret manager.

### 11.4 Members and Audit

- Owner cannot be removed by another owner without an explicit transfer flow.
  The last owner cannot be demoted.
- Role changes explain the resulting access in one sentence.
- ACL label changes are admin-only and confirmed.
- Audit rows are read-only. Detail metadata is redacted for secrets and tokens.
- Audit filters include actor, action, result, resource type, and time range.

## 12. State Model

### 12.1 Page states

- **Boot:** session check, minimal shell, no content flash.
- **Unauthenticated:** redirect to login; preserve intended path.
- **Forbidden:** explain the missing role or ACL label; do not reveal resource
  existence.
- **Not found:** cross-tenant and missing resources use the same message.
- **Error:** what failed, next step, request ID, retry.
- **Partial:** show available data and mark unavailable panels, rather than
  failing the whole page.

### 12.2 Data states

- Loading: skeleton rows/cards with stable dimensions.
- Empty: explain why it is empty and provide the next action.
- Refreshing: keep existing data, show a subtle progress indicator.
- Error: inline error with retry; preserve filters.
- Filtered-empty: distinguish from true empty and offer clear filters.

### 12.3 Mutation states

- Idle, submitting, success, validation error, conflict, server error.
- Disable the submit button while submitting; keep the form values.
- Do not use optimistic updates for roles, ACL labels, API keys, or deletes.
- Invalidate affected queries after success and show a short toast.
- Destructive actions require a confirm dialog with the exact object name.
- Hard-delete confirmation uses the destructive token, never optimistic row
  removal, and refreshes the list/detail queries only after a `204` response.

### 12.4 Ingestion states

| State | Badge | Behavior |
|---|---|---|
| `queued` | Neutral clock | Poll or refresh; show queue position if available |
| `processing` | Blue spinner | Poll every 3s; announce changes politely |
| `ready` | Teal check | Stop polling; show chunk count and updated time |
| `failed` | Rose x-circle | Show reason, retry, and download/repair guidance |
| `warning` | Amber triangle | Show partial-success note and affected step |

Status changes use an `aria-live="polite"` region. Do not move focus on polling.

## 13. Accessibility

Target: WCAG 2.2 AA.

- Use semantic landmarks: `header`, `nav`, `main`, `aside`, `footer`.
- Provide a skip link to main content.
- Every interactive control is keyboard reachable with a visible focus ring.
- Focus ring: 2px ring with 2px offset; never remove focus outline without a
  replacement.
- Text contrast >= 4.5:1; large text >= 3:1; interactive control boundaries and
  focus >= 3:1. Decorative dividers may be lower contrast.
- Do not use color alone for status, score, validation, or selection.
- Tables use `<caption>`, `<th scope="col">`, and accessible row action labels.
- Forms use persistent labels, not placeholder-only labels. Errors are linked with
  `aria-describedby` and summarized after submit.
- Dialogs trap focus, close on Escape, and return focus to the trigger.
- Async results and ingestion changes use polite live regions.
- Charts provide a text summary or accessible table alternative.
- Respect `prefers-reduced-motion`; no essential information is conveyed by
  motion.
- Support 200% zoom and 320px reflow without horizontal page scroll.
- Touch targets are at least 24x24px; 32px controls are preferred.
- Test with keyboard, a screen reader, and both themes before release.

## 14. Theming

- Theme is controlled by a `.dark` class on `<html>` and `color-scheme`.
- Modes: `system` (default), `light`, `dark`. Persist the preference in
  `localStorage` under a non-sensitive `theme` key.
- Set the class before first paint with a small boot script to avoid a flash.
- Components consume semantic tokens. Do not use `dark:` variants for semantic
  colors; switch tokens instead.
- Dark mode uses a lighter teal primary and a dark primary foreground. Borders
  replace low-value shadows.
- Charts, status badges, code blocks, and citation cards have explicit dark
  values.
- Test every page in both themes. A page is not done until both pass.

## 15. Dev Design Surface

The design surface is available at `/_design` in development only.

- Guard with `import.meta.env.DEV`; no production route, no production nav link.
- No router is required. `main.tsx` selects the dev page when
  `window.location.pathname === '/_design'`; otherwise it renders the app.
- Lazy-load the design page so production builds exclude it. Verify the built
  asset graph after implementation.
- The page renders: color swatches, contrast pairs, type scale, spacing, radii,
  shadows, buttons, inputs, badges, table, dialog, toasts, empty/error states,
  and a light/dark toggle.
- Use representative mock data only. Never include real API keys or document
  content.
- The design surface is a development aid, not a second app. Do not add business
  logic or API calls to it.

## 16. Content and Microcopy

- Sentence case. Verb-first buttons: "Upload document", "Create key", "Retry
  ingestion".
- Use the product vocabulary: workspace, collection, document, chunk, ACL label,
  API key, MCP connection, retrieval.
- Errors state what happened, why if known, and the next step. Include a request
  ID when available.
- Do not use "Oops", "magic", "just", "simply", or exclamation marks.
- Empty states are specific: "No documents yet. Upload a PDF, DOCX, Markdown,
  HTML, or text file to start."
- Confirmations name the object and consequence: "Revoke key `tlpt_...`? Agents
  using it will lose access immediately."
- Technical values use monospace: IDs, key prefixes, scores, latency, chunk
  indexes, HTTP status codes.
- Do not promise answer generation. The console retrieves and cites; the client
  generates.

## 17. Migration From Current Frontend

The current frontend is the Vite starter plus a shadcn button. The migration is
incremental and should not rewrite product logic.

1. Add `tokens.css` and `theme.css`; import them from `index.css`.
2. Replace the default neutral primary and the indigo dark sidebar primary with
   the teal tokens.
3. Set the body to the UI size (14px) while keeping the root at 16px.
4. Add JetBrains Mono to the font imports and map `--font-mono`.
5. Add `/_design` and the token/component preview before building pages.
6. Replace `App.tsx`, `App.css`, and Vite assets with `AppShell` and the first
   real page.
7. Add shadcn primitives with the CLI in this order: button, input, select,
   badge, table, dialog/sheet, toast, then build app compositions. Do not
   hand-author replacements for `components/ui/*`.
8. Run `npm run lint`, `npm run typecheck`, and `npm run build` after the token
   layer and after the shell.

Do not hand-edit generated API files. API types continue to come from
`contracts/openapi.yaml` through `make generate`.

## 18. Acceptance Checklist

- [ ] All colors, type, space, radius, shadow, motion, and layout tokens exist in
      `docs/design-tokens.md`.
- [ ] Light and dark tokens are defined for every semantic and domain role.
- [ ] Contrast pairs pass the recorded thresholds.
- [ ] Components use semantic tokens only; no raw colors.
- [ ] Status and score are not color-only.
- [ ] Focus, keyboard, dialog focus return, and reduced motion are specified.
- [ ] The 11 admin pages have a documented layout and state model.
- [ ] `/_design` is dev-only and excluded from production.
- [ ] `npm run lint`, `npm run typecheck`, and `npm run build` pass when the
      frontend implementation lands.
- [ ] No secret, document content, or API key appears in the design surface.
