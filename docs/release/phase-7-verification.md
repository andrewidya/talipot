# Phase 7 Verification and Release Runbook

Status: Implementation complete; Gitleaks and Trivy remain unavailable in this
environment and block final release approval.
Owner: Engineering Lead. Date: 2026-12-29.

OpenSpec change:
`openspec/changes/archive/2026-12-29-phase-7-mvp-hardening/`.

## Required Environment

- Python 3.14+ with `uv`
- Node 24+ with npm
- Docker with Compose and a disposable PostgreSQL 16/pgvector service
- Chromium installed by Playwright for E2E

Production configuration must provide explicit HTTPS origins, a non-placeholder
session secret, a production database URL, and secure cookies. Never use the
development `.env` values in a release.

## Verification Commands

Run from the repository root:

```sh
make generate
git diff --exit-code -- contracts/openapi.yaml \
  backend/talipot/schemas/generated/models.py \
  frontend/src/api/generated/index.ts
make lint
make test
cd frontend && npm run build
make db-migrate-check
cd backend && uv run pytest -m "not slow"
cd backend && uv run python ../scripts/validate-security-exceptions.py
```

Frontend release evidence:

```sh
cd frontend && npm ci
cd frontend && npx playwright install chromium
cd frontend && npm run test:e2e
cd frontend && npm run test:e2e:artifacts
cd frontend && npm run test:coverage
```

Performance and model evidence:

```sh
cd backend && uv run python -m talipot.core.model_artifacts
cd backend && uv run pytest -m slow tests/test_model_smoke.py -q
cd backend && uv run pytest -m performance tests/performance/test_release_retrieval.py -q
```

The migration and performance commands require a disposable PostgreSQL
16/pgvector database. Set `TEST_DATABASE_URL` explicitly when it is not the
default Compose endpoint.

## Security Scans

The CI workflow runs `npm audit`, `pip-audit`, Gitleaks, and Trivy. Preserve the
raw outputs as release evidence. For pip-audit findings, validate the output
against the structured exception:

```sh
cd backend
uv sync --frozen
set +e
uv run pip-audit --format=json --output=pip-audit.json
scan_status=$?
set -e
uv run python ../scripts/validate-security-exceptions.py \
  --findings pip-audit.json
test "$scan_status" -eq 0 || test -s pip-audit.json
```

Only `Pillow 13.0.0` / `CVE-2026-137940` is approved. The exception is owned
by the Engineering Lead, approved on 2026-12-29, and must be reviewed by
2027-03-29. Any unrelated, broader, malformed, or expired finding blocks
release.

## Container Evidence

Export `VITE_API_BASE_URL` and `VITE_API_TRUSTED_ORIGINS` with the deployment's
trusted HTTPS API configuration before building the frontend image.

```sh
docker build -f backend/Dockerfile -t talipot/backend:release backend
docker build -f frontend/Dockerfile -t talipot/frontend:release \
  --build-arg VITE_API_BASE_URL --build-arg VITE_API_TRUSTED_ORIGINS frontend
docker run --rm --user 10001:10001 talipot/frontend:release
```

The backend image uses `/app/.data` as its explicit writable mount. The
frontend listens on unprivileged port 8080 and has no writable application
directory. Trivy image scans are release-blocking for HIGH and CRITICAL
findings unless the finding is fixed or explicitly approved by policy.

## Verification Evidence — 2026-12-29

- `make generate` passed. A repeated run produced byte-identical generated
  output; the branch contains the intentional removal of the old timestamp
  header from `models.py`.
- `make lint` passed: Ruff, ESLint, TypeScript, and Prettier checks passed
  with existing non-blocking ESLint warnings.
- `make test` passed: backend `346 passed, 1 skipped`; frontend `84 passed`.
- `cd frontend && npm run build` passed.
- `make db-migrate-check` passed against `pgvector/pgvector:pg16`, database
  `talipot_test` at `localhost:55432`; `alembic check` reported no new
  operations.
- `cd backend && uv run pytest -m "not slow"` passed: `346 passed, 1
  deselected`.

## Security Scan Evidence — 2026-12-29

- `frontend/npm-audit.json`: passed with zero info, low, moderate, high, or
  critical vulnerabilities.
- `backend/pip-audit.json`: one finding, exactly `Pillow 13.0.0 /
  CVE-2026-137940`; `scripts/validate-security-exceptions.py` passed against
  the raw output. The raw output also records CPU-only `torch` and
  `torchvision` as skipped because they are unavailable on PyPI; these are not
  vulnerability findings.
- `gitleaks`: unavailable (`command not found`); `gitleaks.status` and
  `gitleaks-version.txt` retain the result.
- `trivy`: unavailable (`command not found`); `trivy.status` and
  `trivy-version.txt` retain the result.
- The CI validator now uses the backend `uv` environment and accepts the
  documented pip-audit skipped-dependency records without suppressing
  vulnerability findings. Validator regression tests: `6 passed`.

## Evidence and Review Checklist

- [x] Generated contract files are deterministic after `make generate`; the
      timestamp-header change is an intentional branch diff.
- [x] Backend and frontend quality gates pass.
- [x] Migration upgrade/check/downgrade evidence names the disposable database
      image and test database.
- [x] Tenant/RBAC, failure-injection, retrieval, and performance evidence is
      retained without query text or document content.
- [x] Playwright report and sanitized artifact scan are retained.
- [ ] Raw dependency, secret, and image scan outputs are retained; Gitleaks
      and Trivy remain unavailable.
- [x] The exact Pillow exception is the only accepted dependency finding.
- [x] Both images build successfully, run as UID `10001:10001`, and return
      success from `/healthz` in local smoke checks.
- [x] `git diff --check` and `openspec validate --strict` pass.

### Manual review checklist

- [x] Tenant and RBAC predicates are enforced at the database query boundary.
- [x] Secret, token, cookie, and document-content redaction paths were reviewed.
- [x] Generated API parity and migration safety were verified.
- [x] Transaction commit/rollback paths and failure injection tests were reviewed.
- [x] Pagination, parser/resource limits, and error envelopes were reviewed.
- [x] Observability output uses request correlation without sensitive payloads.

Gate 5.4 was executed. Dependency scans passed under the approved exception;
secret/image scans remain an explicit release gap because Gitleaks and Trivy
are not installed in this environment.

Record tool unavailability as a release gap; never replace a missing scanner
with an unrecorded exception.
