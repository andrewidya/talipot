# Spec Delta

## ADDED Requirements

### Requirement: Workspace administration collection limits are contract-consistent
Member and invitation collection endpoints MUST enforce the limits and pagination
semantics declared by the API contract, return a truthful continuation cursor, and
remain scoped to the authenticated tenant.

#### Scenario: Collection exceeds the declared limit
- **WHEN** an authorized manager requests a member or invitation collection with an invalid or oversized limit
- **THEN** the system rejects or clamps the request according to the contract and never returns more than the bounded page size

#### Scenario: More records remain
- **WHEN** a tenant-scoped collection has records beyond the returned page
- **THEN** the response includes a cursor that retrieves only the next page from the same tenant

### Requirement: Role controls reflect effective authority without replacing backend authorization
The console MUST expose only role and member actions that the current principal may perform, while the backend MUST continue to enforce the same authority and return no protected data on denial.

#### Scenario: Admin manages a member
- **WHEN** an admin opens member access controls
- **THEN** the console does not offer owner or admin grants and the backend rejects equivalent forged requests

#### Scenario: Last owner edits ACL labels
- **WHEN** the only owner changes a member's ACL labels without changing the owner role
- **THEN** the system permits the ACL-only update while continuing to reject demotion or removal that would leave no owner

### Requirement: Workspace administration inputs are resource-bounded
Workspace administration endpoints MUST bound collection sizes, label counts, label lengths, and invitation fields before database or expensive work.

#### Scenario: Oversized administration request
- **WHEN** a member or invitation mutation contains fields beyond the documented limits
- **THEN** the system returns a validation error and applies no state change

#### Scenario: Unauthorized manager request
- **WHEN** an editor or viewer submits a forged member or invitation mutation
- **THEN** the system returns `403` without returning protected workspace data or performing the mutation
