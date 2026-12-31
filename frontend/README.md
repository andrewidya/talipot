# Talipot RAG Frontend

React admin console and retrieval playground for Talipot RAG. The frontend uses the
REST contract for generated types and hooks and keeps authorization enforcement in
the backend.

## Stack

- React 19 and TypeScript in strict mode
- Vite 8
- Tailwind CSS 4
- shadcn/ui `base-nova` with `@base-ui/react`
- TanStack Query and Orval-generated API hooks
- React Hook Form and Zod
- Vitest and Testing Library

## Features

- Login, invitations, workspace members, roles, and ACL labels
- Collections and documents with upload, processing, retry, reindex, chunk inspection,
  and CSRF-protected hard-delete with destructive confirmation
- Retrieval Playground with collection filters, top-k, reranking, scores, and citations
- API Keys with owner/admin management, one-time secret reveal, scopes, ACL roles,
  expiry, revocation, and safe error states
- MCP Connections with Streamable HTTP and stdio configuration guidance using
  `${TALIPOT_API_KEY}` placeholders only

Document deletion is server-authorized. Owners and admins see the delete action for
tenant documents; editors see it only when every document ACL label is held by the
current session. Viewers and API keys never receive a delete action. Successful
deletion invalidates the documents list and detail cache; `401`, `403`, `404`, and
generic server failures use safe, actionable messages.

## Development

From the repository root:

```bash
make setup-frontend
make dev-frontend
```

The console serves on `http://localhost:5173`. Configure the backend origin with
the project environment configuration before using authenticated features.

## Production Image

Export `VITE_API_BASE_URL` and `VITE_API_TRUSTED_ORIGINS` for the trusted HTTPS API,
then build the static frontend image from the repository root:

```bash
docker build -f frontend/Dockerfile -t talipot/frontend:release \
  --build-arg VITE_API_BASE_URL --build-arg VITE_API_TRUSTED_ORIGINS frontend
docker run --rm -p 8080:8080 talipot/frontend:release
```

The multi-stage image builds the application with Node and serves only the
resulting static assets through Nginx. It runs as UID `10001` on port `8080` and
provides `/healthz`. The release workflow builds and scans the image but does not
push or deploy it.

## Contract-First API

Do not add manual `fetch` or `axios` calls or duplicate API interfaces. Import
generated hooks and types from `src/api/generated/`. When the OpenAPI contract
changes, run from the repository root:

```bash
make generate
```

The generated client is written to `src/api/generated/index.ts` and must not be
hand-edited.

## Commands

```bash
npm run dev
npm run lint
npm run typecheck
npm run test
npm run build
npm run format:check
```

Before completing frontend work, run `npm run lint && npm run typecheck && npm run
test && npm run build`. Every data view must cover loading, empty, error,
permission-denied, expired-session, and mutation-pending states where applicable.

Release E2E verification uses Playwright with synthetic API responses:

```bash
npx playwright install chromium
npm run test:e2e
npm run test:e2e:artifacts
npm run test:coverage
```

See [`../docs/release/phase-7-verification.md`](../docs/release/phase-7-verification.md)
for the complete release checklist.

## Security Rules

- Never store session, CSRF, invitation, or API-key secrets in browser storage, URLs,
  logs, analytics, or client bundles.
- API-key secrets are displayed once and are never embedded in MCP snippets.
- Render document and user-controlled content as text.
- Treat role checks as UX only; backend authorization remains mandatory.
- Handle `401` by clearing session-dependent state and redirecting to sign-in.
- Destructive document actions require explicit confirmation and are never optimistic.
