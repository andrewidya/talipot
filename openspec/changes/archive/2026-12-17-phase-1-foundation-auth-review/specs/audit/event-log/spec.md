# Spec Delta

## ADDED Requirements

### Requirement: Audit persistence failures are observable without leaking secrets
When an audit write fails, the system MUST preserve the documented state-change or
denial behavior and emit sanitized operational evidence sufficient to detect and
diagnose the failure without recording credentials, tokens, or protected content.

#### Scenario: Required audit write fails during a mutation
- **WHEN** a state-changing authentication or administrative action cannot persist its required audit event
- **THEN** the action is rolled back, a generic failure is returned, and a sanitized failure signal is emitted

#### Scenario: Denial audit write fails
- **WHEN** a denied administrative action cannot persist its audit event
- **THEN** the denial remains enforced and a sanitized operational failure signal is emitted

### Requirement: Audit storage is append-only at the database boundary
The deployed application database principal MUST be unable to update or delete audit
events through the application data path, and schema verification MUST detect a
violation of append-only behavior.

#### Scenario: Application attempts to mutate an audit event
- **WHEN** an application path attempts to update or delete an existing audit event
- **THEN** the database rejects the mutation and the original event remains unchanged

#### Scenario: Migration verification checks audit immutability
- **WHEN** the Phase 1 schema is upgraded on a disposable database
- **THEN** verification confirms the audit append-only constraint or privilege boundary is present

### Requirement: Audit action taxonomy remains requirement-complete
Audit records MUST distinguish role changes, ACL label changes, invitation actions, and
member removal sufficiently for authorized readers to identify the administrative action
that occurred.

#### Scenario: Role-only member change is recorded
- **WHEN** an authorized principal changes a member's role without changing labels
- **THEN** the audit event identifies a role-change action and its target

#### Scenario: ACL-only member change is recorded
- **WHEN** an authorized principal changes a member's ACL labels without changing role
- **THEN** the audit event identifies an ACL-change action and its target
