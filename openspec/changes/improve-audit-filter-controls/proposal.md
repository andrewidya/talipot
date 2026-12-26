# Proposal

## Why

The Audit Log currently renders all three filters as free-text inputs while the
backend applies exact-match filtering. This makes the `Result` filter awkward
for a small, known set of values and makes the `Action` filter difficult to use
without knowing the complete action name.

The console should make the intended matching behavior visible: use a select
for categorical result values, a searchable action selector for known action
names, and preserve exact actor-ID lookup.

## What Changes

- **Modified** Audit Log filter controls:
  - Replace the Result text input with a dropdown containing `All`, `ok`,
    `denied`, `failed`, and `error`.
  - Replace the Action text input with a searchable combobox backed by the
    current audit action catalog; its selected value is an exact action name.
  - Keep Actor ID as an exact-match text input.
- Preserve the existing tenant-scoped API filtering, cursor pagination, manual
  refresh behavior, and exact-match backend semantics.
- Add frontend tests for the Result options, searchable Action selection, and
  unchanged Actor ID behavior.

## In Scope

- Audit Log filter control semantics and labels.
- Clear indication that Result and Action selections submit complete values.
- Keyboard-accessible Result and Action controls.
- Regression coverage for filter parameters passed to the generated audit hook.

## Out of Scope

- Partial, substring, fuzzy, or case-insensitive server-side filtering.
- Changes to Actor ID matching.
- Background polling or live audit-event streaming.
- Changes to the audit API contract, database schema, tenant isolation, RBAC,
  pagination, or generated API files.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `audit/event-log`: Define the Audit Log's Result, Action, and Actor ID filter
  control behavior while preserving exact server-side filtering.

## Impact

### Contract

- No OpenAPI endpoint or schema change is expected.
- No generated client or generated model change is expected.

### Database/Migration

- None.

### Backend

- No backend behavior change is expected; existing exact-match predicates
  remain the source of truth.

### Frontend

- `frontend/src/features/audit/audit-page.tsx`
- `frontend/src/features/audit/audit-filter-options.ts`
- Existing shadcn/ui primitives or a new searchable combobox primitive if the
  current UI primitives cannot provide the required behavior.

### Tests

- `frontend/src/features/audit/audit-page.test.tsx`

## Decisions Requiring User Approval

None. The approved scope is: Result as a fixed-value dropdown, Action as a
searchable exact-value combobox, and Actor ID unchanged.
