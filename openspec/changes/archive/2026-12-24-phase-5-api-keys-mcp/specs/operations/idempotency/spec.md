# Spec Delta

## ADDED Requirements

### Requirement: API-key creation supports tenant-scoped idempotency
API-key creation SHALL support the existing `Idempotency-Key` semantics, scoped by
tenant and route, with a 24-hour retention period. The idempotency record MUST NOT
store the returned API-key secret.

#### Scenario: API-key creation is retried
- **WHEN** an authorized creator retries an identical key-creation request with the same idempotency key
- **THEN** the system returns the original creation response without creating another active key

#### Scenario: API-key response is replayed
- **WHEN** a committed key creation is replayed during its retention period
- **THEN** the response follows the approved one-time secret policy and does not disclose the secret a second time

#### Scenario: Idempotency storage is inspected
- **WHEN** an operator reads the committed idempotency record for a key creation
- **THEN** it contains only safe response metadata and no full token, secret, hash, or authorization header

#### Scenario: Creation is retried while in flight
- **WHEN** an identical request arrives before the first creation transaction commits
- **THEN** the retry waits for or receives the committed safe response and never receives a second secret

### Requirement: API-key idempotency rejects payload changes
Reusing an API-key creation idempotency key with a different canonical payload SHALL
return `409 conflict` and SHALL NOT create or revoke any key.

#### Scenario: Key scope changes on retry
- **WHEN** a client reuses a creation idempotency key with different scopes or ACL roles
- **THEN** the system returns `409` and leaves key state unchanged
