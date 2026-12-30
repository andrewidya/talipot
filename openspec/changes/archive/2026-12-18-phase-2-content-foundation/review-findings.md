# Review Findings

## Resolved Findings

### Medium: Content router body limit is too broad

- Collections and document metadata routes now use the normal 64 KiB router. Only the
  document upload router allows multipart overhead above the 25 MiB file limit.
- HTTP tests cover oversized collection JSON and a file exactly at the configured limit.

### Medium: Upload rate limiting is process-local

- Upload limits now use PostgreSQL-backed fixed-window buckets shared across workers and
  restarts. A trusted ASGI peer address is limited before multipart parsing, followed by
  tenant and principal limits after authentication.
- Tests cover independent limiter instances and pre-parse rejection of malformed bodies.

### Medium: Empty idempotency keys are accepted

- Idempotency headers are trimmed and non-null blank values return `422` before
  reservation. Collection and upload tests cover blank, whitespace-only, and valid keys.

### Medium: Upload transport cannot be aborted

- Uploads now pass an `AbortSignal` through the generated transport function. Cancel and
  close abort the request, unlock the dialog, and ignore late responses.
- Frontend tests cover cancellation, close behavior, and stale late responses.

### Low: Frontend MIME validation is extension-only

- Client validation now uses extension and browser MIME as an early hint, accepts generic
  browser MIME values, and preserves backend sniffing as authoritative.
- Frontend tests cover MIME/extension mismatches and `application/octet-stream`.

### Follow-up: Content denial audit coverage

Authenticated collection/document denials for `403`, `404`, `415`, and `422` now write
sanitized `authorization.denied` events, including validation and hidden-resource paths.

### Follow-up: Idempotency replay headers

Collection and new-document idempotency replays now restore the required `Location`
header from the persisted response body.

### Follow-up: Frontend retry and session states

Collections and Documents now handle session-query failures and expose a Retry action
that refetches the relevant generated queries.

### Follow-up: Collection update timestamps

Collection `updated_at` now uses SQLAlchemy `onupdate` semantics and is verified after
an update mutation.

### M3: Payload-too-large response contract

`PayloadTooLarge` now uses `application/json` with `ErrorEnvelope`; generated clients
were regenerated.

### M4: Runtime OpenAPI parity

Collections and Documents routes now declare operation IDs and response statuses in
FastAPI. A contract test compares runtime `app.openapi()` operation IDs and response
sets with the OpenAPI contract.

## Verification Snapshot

- Backend: 87 tests passed.
- Frontend: 36 tests passed, typecheck and build passed.
- Redocly, Ruff, and Alembic checks passed.
- `npm audit`: zero vulnerabilities.
- `pip-audit` and `gitleaks` were unavailable in the environment.
