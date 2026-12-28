# observability Specification

## Purpose

Provides safe operational visibility into a workspace's knowledge state,
retrieval activity, ingestion queue, and worker availability without exposing
document content, search queries, credentials, or another tenant's data.

## Requirements

### Requirement: Operational summary is role-scoped and tenant-scoped

The system SHALL provide an authenticated, role-scoped operational summary
containing only current-tenant metrics. Owners and admins receive the full
snapshot and bounded activity summary. Editors and viewers receive only
read-only metrics for ACL-visible collections and documents.

#### Scenario: Authorized manager reads the summary

- **WHEN** an owner or admin requests the operational summary
- **THEN** the response contains current-tenant counts for members, collections,
  documents by ingestion status, chunks, and active API keys, plus bounded
  activity metrics

#### Scenario: Read-only member requests limited operational metrics

- **WHEN** an editor or viewer requests the operational summary
- **THEN** the system returns read-only counts for ACL-visible collections and
  documents grouped by ingestion status, without activity, worker, member,
  API-key, queue-age, retry, or tenant-wide metric values

#### Scenario: Client supplies another tenant

- **WHEN** a request includes a tenant identifier or tenant override
- **THEN** the system rejects or ignores the override and evaluates only the
  authenticated tenant

### Requirement: Activity windows are bounded

For owners and admins, activity metrics SHALL use a default `24h` window and
accept only `1h`, `24h`, `7d`, or `30d` windows. Editor and viewer responses
contain no activity metrics.

#### Scenario: Window is omitted

- **WHEN** an authorized manager requests activity metrics without a window
- **THEN** the system uses the `24h` window

#### Scenario: Unsupported window is supplied

- **WHEN** a request supplies a window outside the documented choices
- **THEN** the system returns a validation error before metric queries execute

#### Scenario: Snapshot counts are requested

- **WHEN** the summary is generated for any activity window
- **THEN** snapshot counts represent current state and are not restricted to the
  selected activity window

### Requirement: Activity metrics exclude protected content

Activity metrics SHALL contain counts, bounded durations, statuses, and safe
principal identifiers only; they MUST NOT contain search text, document content,
embeddings, secrets, storage paths, or raw authorization data.

#### Scenario: Search activity is summarized

- **WHEN** REST or MCP search activity is included in the summary
- **THEN** the response contains safe counts and latency aggregates without query
  text or retrieved content

#### Scenario: Sensitive metadata exists in an event

- **WHEN** an audit event contains redacted or unsupported metadata
- **THEN** the summary excludes that metadata rather than returning it verbatim

### Requirement: Ingestion health is role-scoped

The operational summary SHALL report bounded queue health for the current tenant
to owners and admins, including queued, processing, ready, failed, derived
retrying, oldest queued-job information, and pending or failed raw-object cleanup
information when available. Editors and viewers MAY receive only ACL-visible
document counts grouped by persisted ingestion status. Persisted ingestion states
remain `queued`, `processing`, `ready`, and `failed`.

#### Scenario: Tenant has queued jobs

- **WHEN** an authorized manager requests ingestion health
- **THEN** the response reports the queued count and age of the oldest eligible
  queued job without exposing document content

#### Scenario: Tenant has no ingestion jobs

- **WHEN** an authorized manager requests ingestion health for an empty queue
- **THEN** the response reports zero active queue counts and a null oldest-job
  value

#### Scenario: Retrying jobs are derived without a new persisted state

- **WHEN** a queued job has a prior attempt and its `run_after` timestamp is in
  the future
- **THEN** the summary includes it in `retrying_count` while the persisted job
  status remains `queued`

#### Scenario: Cleanup queue has pending intents

- **WHEN** an authorized manager requests ingestion health while raw-object
  cleanup intents are pending
- **THEN** the response reports bounded pending and failed cleanup counts and
  the age of the oldest pending cleanup intent without exposing storage keys

#### Scenario: Read-only member sees visible document statuses

- **WHEN** an editor or viewer requests the summary
- **THEN** the response includes only counts for documents visible through the
  principal's ACL labels and does not include queue age, retry counts, cleanup
  counts, or worker state

### Requirement: Worker liveness is persisted and reported

Each supervised worker process SHALL publish a bounded heartbeat including its
worker role, restart count, and bounded failure metadata, and the operational
summary SHALL identify workers whose most recent heartbeat is stale.

#### Scenario: Worker heartbeat is current

- **WHEN** a supervised worker process publishes a heartbeat within the
  configured liveness window
- **THEN** the worker role is reported as healthy with its last heartbeat timestamp

#### Scenario: Worker heartbeat becomes stale

- **WHEN** a supervised worker process stops publishing heartbeats beyond the
  configured liveness window
- **THEN** the worker role is reported as stale and the summary remains available

#### Scenario: Worker metadata is inspected

- **WHEN** an authorized manager views worker status
- **THEN** the response contains only worker identifier, role, status, timestamps,
  bounded capacity metadata, restart count, and stable failure metadata

#### Scenario: Worker repeatedly fails

- **WHEN** a supervised worker repeatedly fails to start or process work
- **THEN** the summary exposes a stable failure code and bounded restart metadata
  without stack traces, storage keys, document content, or secrets

### Requirement: Partial observability sections are explicit

Each independently computed summary section SHALL include an `available` or
`unavailable` status. An unavailable section MUST include only a stable error code
and MUST NOT include database or internal failure details.

#### Scenario: Activity section is unavailable

- **WHEN** activity aggregation fails while snapshot metrics succeed
- **THEN** the response marks only the activity section `unavailable` with a
  stable error code and returns the available snapshot section

#### Scenario: Worker section is unavailable

- **WHEN** worker heartbeat data cannot be read while tenant metrics succeed
- **THEN** the response marks only the worker section `unavailable` and returns
  the remaining safe sections

### Requirement: Observability failures are partial and safe

Failure of one non-critical metric source SHALL not expose protected data or make
healthy summary sections unavailable when they can be returned safely.

#### Scenario: Database dependency fails

- **WHEN** the summary cannot read its required tenant-scoped data
- **THEN** the system returns the standard `503` error envelope with a request ID
  and no database details
