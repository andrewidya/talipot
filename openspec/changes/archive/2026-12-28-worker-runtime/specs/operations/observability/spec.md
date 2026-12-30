# Spec Delta

## MODIFIED Requirements

### Requirement: Ingestion health is role-scoped

The operational summary SHALL report bounded queue health for the current tenant
to owners and admins, including queued, processing, ready, failed, derived
retrying, oldest queued-job information, and pending or failed raw-object cleanup
information when available. Editors and viewers MAY receive only ACL-visible
document counts grouped by persisted ingestion status. Persisted ingestion states
remain `queued`, `processing`, `ready`, and `failed`.

#### Scenario: Tenant has queued jobs

- **WHEN** an authorized manager requests ingestion health
- **THEN** the response reports the queued count and age of the oldest eligible queued job without exposing document content

#### Scenario: Tenant has no ingestion jobs

- **WHEN** an authorized manager requests ingestion health for an empty queue
- **THEN** the response reports zero active queue counts and a null oldest-job value

#### Scenario: Retrying jobs are derived without a new persisted state

- **WHEN** a queued job has a prior attempt and its `run_after` timestamp is in the future
- **THEN** the summary includes it in `retrying_count` while the persisted job status remains `queued`

#### Scenario: Cleanup queue has pending intents

- **WHEN** an authorized manager requests ingestion health while raw-object cleanup intents are pending
- **THEN** the response reports bounded pending and failed cleanup counts and the age of the oldest pending cleanup intent without exposing storage keys

#### Scenario: Read-only member sees visible document statuses

- **WHEN** an editor or viewer requests the summary
- **THEN** the response includes only counts for documents visible through the principal's ACL labels and does not include queue age, retry counts, cleanup counts, or worker state

### Requirement: Worker liveness is persisted and reported

Each supervised worker process SHALL publish a bounded heartbeat including its
worker role, restart count, and bounded failure metadata, and the operational
summary SHALL identify workers whose most recent heartbeat is stale.

#### Scenario: Worker heartbeat is current

- **WHEN** a supervised worker process publishes a heartbeat within the configured liveness window
- **THEN** the worker role is reported as healthy with its last heartbeat timestamp

#### Scenario: Worker heartbeat becomes stale

- **WHEN** a supervised worker process stops publishing heartbeats beyond the configured liveness window
- **THEN** the worker role is reported as stale and the summary remains available

#### Scenario: Worker metadata is inspected

- **WHEN** an authorized manager views worker status
- **THEN** the response contains only worker identifier, role, status, timestamps, bounded capacity metadata, restart count, and stable failure metadata

#### Scenario: Worker repeatedly fails

- **WHEN** a supervised worker repeatedly fails to start or process work
- **THEN** the summary exposes a stable failure code and bounded restart metadata without stack traces, storage keys, document content, or secrets
