# ADR 0002: Time-Bounded Pillow Security Exception

## Status

Approved on 2026-12-29; review required by 2027-03-29.

## Decision

Retain the raw dependency-scan finding for `Pillow 13.0.0` / `CVE-2026-137940`
as an explicit, 90-day exception owned by the Engineering Lead. The exception
does not suppress unrelated findings and is valid only for the exact package,
version, and vulnerability recorded in
`security/dependency-exceptions.yaml`.

## Rationale

The current document-processing dependency graph requires a short remediation
window to upgrade and validate a fixed Pillow version without weakening parser
limits or the release evidence trail.

## Compensating Controls

- Dependency scans run normally and retain raw output.
- Parser execution remains bounded by file, block, text, page, and timeout
  limits.
- The exception validator rejects expiry, malformed metadata, package/version
  mismatches, and unrelated vulnerabilities.
- Engineering Lead reviews the exception on 2027-03-29.

## Removal Condition

Remove this record when a fixed Pillow version is available and validated.
Until then, a new exception requires explicit approval and a new review date.
