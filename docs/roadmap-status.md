# Talipot Roadmap Status

Last reviewed: 2026-12-31.

The [post-MVP roadmap](post-mvp-roadmap.md) defines outcomes and exit criteria.
This page records delivery status. The [MVP roadmap](mvp-roadmap.md) remains the
record of the completed implementation baseline.

## Milestones

| Milestone | Status | Owner | Risk or dependency | OpenSpec / evidence |
|---|---|---|---|---|
| MVP implementation | Complete | — | Final release approval is tracked under 1.0. | [Phase 7 verification](release/phase-7-verification.md) |
| [1.0 — Production Readiness](post-mvp-roadmap.md#10--production-readiness) | Next | Unassigned | No passing Gitleaks/Trivy results are recorded in the runbook; deployment and recovery need staging evidence. | [Release runbook](release/phase-7-verification.md) |
| [1.1 — Retrieval Quality](post-mvp-roadmap.md#11--retrieval-quality) | Planned | Unassigned | Needs an approved, representative corpus and stable benchmark environment. | — |
| [1.2 — Content Operations](post-mvp-roadmap.md#12--content-operations) | Planned | Unassigned | Storage migration, version retention, and citation behavior need decisions. | — |
| [1.3 — Enterprise Access](post-mvp-roadmap.md#13--enterprise-access) | Planned | Unassigned | Identity linking and revocation rules need agreement; SAML and SCIM depend on pilot demand. | — |
| [2.0 — Scale and Ecosystem](post-mvp-roadmap.md#20--scale-and-ecosystem) | Planned | Unassigned | Queue and scaling decisions depend on workload measurements. | — |

**Status key:** Next = first in sequence; Planned = future work; In progress =
owner assigned and work started; Blocked = scoped work cannot proceed; Complete
= exit evidence recorded.

## Urgent Work

Track items pulled forward from a later milestone or added outside the roadmap.
Use one row per item. If nothing is displaced, record `None` under impact.

| Item | Why now / smallest useful scope | Owner | Status | Milestone impact | Tracking / evidence |
|---|---|---|---|---|---|

When the item ships or is deferred, record the decision and update any affected
milestone above.

## Next Actions

1. Assign a 1.0 owner and record the candidate commit. Confirm passing Gitleaks
   and Trivy runs for that candidate and link the evidence. The
   [release runbook](release/phase-7-verification.md) records the approved Pillow
   exception and its 2027-03-29 review date.
2. Choose the initial deployment path and staging environment; schedule the
   deploy, rollback, and restore exercises.
3. Identify the first evaluation corpus for 1.1 and agree on how it can be used
   without exposing private content.

Update this page when an initiative is assigned, starts, is blocked, or ships.
Add links to implementation changes when they exist and link verification
evidence before marking a milestone complete.
