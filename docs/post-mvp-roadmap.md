# Talipot Post-MVP Roadmap

The [MVP roadmap](mvp-roadmap.md) records the completed implementation baseline.
This roadmap covers what comes next. Use the [roadmap status](roadmap-status.md)
for owners, blockers, and delivery evidence.

Release numbers are planning labels. Scope and sequencing can change with pilot
feedback, operational evidence, and team capacity. Talipot remains a headless
retrieval service; chat, answer generation, and LLM orchestration are outside
this roadmap. Tenant isolation, ACL filtering before ranking, and REST/MCP
authorization parity apply to every milestone.

## Reprioritizing Work

Milestones describe the default order of investment. Work from a later release,
or work that is absent from the roadmap, can ship earlier when waiting would
leave a security or reliability issue open, block a pilot or customer rollout, or
miss a time-sensitive requirement.

Record the reason, owner, smallest useful scope, and any displaced work in the
[urgent work log](roadmap-status.md#urgent-work). Ship independently when
possible; update milestone scope or sequencing only where the decision changes
the plan. Urgency changes scheduling, while the applicable review, testing, and
release gates still apply.

## 1.0 — Production Readiness

- **Problem and outcome:** A deployable build exists, but operators need evidence
  that they can release, monitor, and recover it. A first production deployment
  should be repeatable from the runbook.
- **Scope:** Close the documented Gitleaks and Trivy evidence gap for the release
  candidate; review the existing dependency exception; document deployment,
  upgrade, rollback, and backup/restore for PostgreSQL and the current document
  store. Add operational signals and alerts for retrieval latency, queue age,
  ingestion failures, and stale workers. Keep diagnostics free of credentials,
  query text, and document content.
- **Dependencies and non-goals:** Requires a release candidate and a staging
  environment. Use one supported deployment path; object storage is planned for
  1.2, and Kubernetes support is not required.
- **Exit evidence:** Required CI gates pass for the candidate and scan outputs
  are retained. Staging exercises deploy, upgrade, rollback, and restore; a
  smoke test confirms that restored documents are retrievable with the expected
  access controls. An operator can detect a stalled worker or aging queue.
- **Measure:** Record restore time, recovered data age, and the baseline for
  retrieval p95 and ingestion success rate.

## 1.1 — Retrieval Quality

- **Problem and outcome:** Existing release checks cover latency and isolation.
  Add a repeatable way to explain whether a retrieval change improves ranking
  for realistic queries.
- **Scope:** Build a versioned corpus and golden-query runner. Report
  Precision@5, Recall@k, citation validity, and p95 latency with and without
  reranking. Compare chunking, embedding, and ranking changes against a
  baseline. Start with a report; add a dashboard once the evaluation is used
  regularly.
- **Dependencies and non-goals:** Reuse the release performance fixtures and
  add a labeled, approved corpus. No per-collection embedding models in the
  first iteration. Use synthetic or approved data, with tenant and ACL cases
  in the corpus and no private content in shared artifacts.
- **Exit evidence:** A baseline can be reproduced in CI; the report identifies
  the corpus and retrieval configuration; an intentional regression is detected;
  every returned citation resolves to an authorized chunk.
- **Measure:** Precision@5 of at least 0.80 and 100% citation validity. Track
  recall from the first run and use the existing p95 targets of 800 ms without
  rerank and 1.5 s with rerank at 10,000 chunks per tenant, on a documented
  benchmark environment.

## 1.2 — Content Operations

- **Problem and outcome:** Knowledge admins need to import and refresh more
  content without uploading and tracking every document individually.
- **Scope:** Start with an S3-compatible storage adapter and migration/restore
  plan. Follow with bulk ingestion and per-file outcomes, document versioning,
  scheduled reindex, and ingestion-status webhooks. Preserve idempotency across
  import retries and the existing hard-delete and cleanup guarantees.
- **Dependencies and non-goals:** Verify storage migration and recovery before
  broadening ingestion. Agree on retention and citation behavior before
  versioning. Public sharing and external-source connectors are outside this
  milestone.
- **Exit evidence:** Storage and cleanup pass tenant-isolation and failure-path
  tests. Interrupted imports can resume without duplicates; a failed refresh
  preserves the last usable version. Webhook delivery is authenticated and
  retryable, with no document content in its payload.
- **Measure:** Track supported-file ingestion success against the 99% product
  target, time from upload to searchable, and duplicate rate on retry.

## 1.3 — Enterprise Access

- **Problem and outcome:** Organizations need to administer access across
  workspaces with fewer manual steps and a clear audit trail.
- **Scope:** Start with OIDC and explicit workspace switching. Add email
  delivery for invitations and account recovery, configurable audit retention,
  and tenant-scoped audit exports. Prioritize SAML and SCIM if pilot customers
  require them.
- **Dependencies and non-goals:** Decide identity linking, role mapping, and
  session revocation before external login. Billing and public signup remain
  outside scope.
- **Exit evidence:** Login, workspace switching, and deprovisioning preserve
  tenant boundaries. Access revocation invalidates affected sessions. Audit
  exports are authorized, tenant-scoped, and preserve redaction rules.
- **Measure:** Record time to onboard a member and time for deprovisioning to
  take effect; require zero cross-tenant exposure in release checks.

Manual password recovery and password changes are
[tracked separately as urgent work](roadmap-status.md#password-recovery-and-change).
Email delivery for invitations and account recovery remains in 1.3.

## 2.0 — Scale and Ecosystem

- **Problem and outcome:** Grow ingestion throughput and reduce agent
  integration effort while preserving predictable latency and access controls.
- **Scope:** Add tenant quotas and usage visibility; prioritize Python and
  TypeScript SDKs, evaluate additional MCP resources, and use opt-in retrieval
  feedback to improve the evaluation corpus. Consider worker autoscaling or a
  dedicated queue if measured backlog exceeds the existing worker design's
  capacity.
- **Dependencies and non-goals:** Requires 1.0 operational baselines, 1.1
  retrieval evaluation, and real workload measurements before queue changes.
  No infrastructure rewrite without a demonstrated bottleneck.
- **Exit evidence:** A representative agent completes its first scoped search
  using the integration guide. SDK and MCP changes pass compatibility and
  authorization checks. Load tests demonstrate target throughput without
  regressing retrieval latency or tenant isolation.
- **Measure:** Keep time to first successful MCP search under 10 minutes. Set
  throughput, queue-age, and quota targets from pilot measurements before
  committing to infrastructure changes.
