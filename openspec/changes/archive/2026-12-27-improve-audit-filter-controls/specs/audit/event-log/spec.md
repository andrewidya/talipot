# Spec Delta

## MODIFIED Requirements

### Requirement: Audit filters and pagination

The audit read surface SHALL support filtering by actor, action, result, resource type,
and date range, with bounded pagination. Filters MUST NOT widen tenant scope. The Audit
Log console SHALL expose Result as a fixed-value selection, Action as a searchable
selection of every supported complete action value, and Actor ID as an exact-match
text filter.

#### Scenario: Filter by result

- **WHEN** an admin selects `denied` in the Result control
- **THEN** the system returns only denied events from the current workspace

#### Scenario: Result control lists known outcomes

- **WHEN** an admin opens the Result control
- **THEN** the available choices include `All`, `ok`, `denied`, `failed`, and `error`

#### Scenario: Clearing the result filter

- **WHEN** an admin selects `All` in the Result control
- **THEN** the audit request omits the result filter and events are not restricted by result

#### Scenario: Search and select an action

- **WHEN** an admin types into the Action control and selects an available action
- **THEN** the control submits the complete selected action value as the action filter

#### Scenario: Action catalog is complete

- **WHEN** an admin opens the Action control
- **THEN** it exposes every action value supported by the audit taxonomy, including
  the current `mcp.<tool>` actions, and exposes no incomplete action fragments as
  selectable values

#### Scenario: Typing an action fragment clears the active filter

- **WHEN** an admin edits the Action control with a fragment without selecting a complete action
- **THEN** the active action filter is cleared and the fragment is not submitted to the API

#### Scenario: Action search has no match

- **WHEN** an admin types an Action fragment that matches no supported action value
- **THEN** the control shows that no actions match and submits no action filter

#### Scenario: Audit filters are keyboard accessible

- **WHEN** an admin focuses, opens, navigates, selects, or clears Result and Action controls with a keyboard
- **THEN** the controls perform the same filter state changes as pointer interaction

#### Scenario: Actor ID remains exact-match

- **WHEN** an admin enters an Actor ID
- **THEN** the system returns only events whose actor identifier exactly equals the entered value

#### Scenario: Filtering cannot cross tenants

- **WHEN** an admin supplies a tenant filter different from the session tenant
- **THEN** the system ignores the supplied tenant and returns only current-workspace
  events
