# worker-runtime Specification

## Purpose

Provides a supervised, multi-role background runtime that processes durable
asynchronous work safely, keeps ingestion and cleanup resources isolated, and
supports future queue backends without exposing protected tenant data.

## Requirements

### Requirement: One worker service supervises independent worker roles

The system SHALL run one deployable worker service that supervises independently
configured child processes for ingestion, cleanup reconciliation, and future roles.

#### Scenario: Worker service starts configured roles

- **WHEN** the worker service starts with ingestion and cleanup capacities
- **THEN** the supervisor starts separate child processes for each configured role
  and reports each role independently

#### Scenario: One child process exits unexpectedly

- **WHEN** an ingestion or cleanup child process exits unexpectedly
- **THEN** the supervisor records the failure and restarts only that role without
  losing durable work assigned to other roles

#### Scenario: Worker service receives shutdown

- **WHEN** the worker service receives a graceful shutdown signal
- **THEN** the supervisor stops claiming new work, allows bounded active work to
  finish or expire by lease, and stops all child processes

### Requirement: Cleanup intents are durable and tenant-scoped

The system SHALL persist raw-object cleanup intents transactionally with the
document mutation that creates them and SHALL keep all cleanup work tenant-scoped.

#### Scenario: Document deletion creates a cleanup intent

- **WHEN** a document deletion transaction commits
- **THEN** one pending cleanup intent exists with the tenant, document identifier,
  server-generated storage key, retry state, and timestamps

#### Scenario: Cleanup intent persistence fails

- **WHEN** the database cannot persist the cleanup intent
- **THEN** the document deletion transaction rolls back and no cleanup work is
  acknowledged

#### Scenario: Cleanup data is inspected

- **WHEN** an authorized worker processes a cleanup intent
- **THEN** it uses only server-persisted tenant and storage metadata and never logs
  or returns document content, raw bytes, credentials, or authorization data

### Requirement: Cleanup reconciliation is retryable and idempotent

The cleanup reconciler SHALL claim intents with a lease, delete eligible raw objects,
and retry transient failures without creating duplicate cleanup effects.

#### Scenario: Cleanup succeeds

- **WHEN** a reconciler claims a pending intent and the raw object is absent or is
  deleted successfully
- **THEN** the reconciler marks the intent completed and does not retry it

#### Scenario: Cleanup storage failure

- **WHEN** a reconciler cannot delete a raw object
- **THEN** it records a bounded failure, returns the intent to `pending`, releases
  or expires the lease, schedules a bounded retry, and leaves no document
  resource available

#### Scenario: Cleanup worker restarts after claiming work

- **WHEN** a cleanup process stops before completing a claimed intent
- **THEN** the expired lease makes the intent claimable again and a later
  reconciler can complete it

#### Scenario: Storage key has another document reference

- **WHEN** a cleanup intent references a storage key still referenced by another
  document
- **THEN** the reconciler completes the intent without deleting the shared raw object

### Requirement: Worker claims are leased and fenced

Every worker role SHALL claim work with a bounded lease and SHALL reject stale
completion attempts so that a job has at most one authoritative active owner.

#### Scenario: Ingestion lease expires

- **WHEN** an ingestion worker stops renewing its lease
- **THEN** another eligible worker can reclaim the job after the configured lease
  and stale thresholds

#### Scenario: Stale completion is submitted

- **WHEN** a worker submits completion using an expired or superseded lease
- **THEN** the system rejects the stale completion and preserves the current job state

#### Scenario: Cleanup lease expires

- **WHEN** a cleanup worker stops renewing its cleanup lease
- **THEN** another cleanup worker can reclaim the intent without duplicating a
  completed deletion

### Requirement: Worker runtime exposes safe process health

The worker runtime SHALL publish role, lifecycle, heartbeat, capacity, restart
count, and bounded failure metadata without exposing storage paths, document
content, or secrets.

#### Scenario: Role heartbeat is current

- **WHEN** a supervised child publishes a heartbeat within the liveness window
- **THEN** its role is reported as healthy with bounded capacity and last-heartbeat
  metadata

#### Scenario: Role heartbeat becomes stale

- **WHEN** a child stops publishing heartbeats beyond the liveness window
- **THEN** its role is reported as stale and the worker service remains inspectable

#### Scenario: Worker failure is reported

- **WHEN** a child repeatedly fails to start or process work
- **THEN** the runtime reports a stable failure code, restart count, and
  last-failure timestamp without stack traces or protected data
