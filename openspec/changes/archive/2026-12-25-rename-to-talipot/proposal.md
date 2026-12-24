# Proposal

## Why

The current `RAG Brain` name is an explicitly temporary working name and is
embedded in user-facing branding, API credentials, runtime configuration, and
repository metadata. The product has a confirmed identity, so the pre-MVP stage
is the appropriate point to make the rename before external adoption increases
compatibility cost.

## What Changes

- **BREAKING** Rename the product brand from `RAG Brain` to `Talipot RAG`.
- **BREAKING** Rename technical identifiers to the `talipot` namespace, including
  the Python package, logger names, database/user, Compose project/container,
  volume, repository folder, and active project instructions.
- **BREAKING** Replace `RAG_BRAIN_*` environment variables with `TALIPOT_*`.
- **BREAKING** Replace `rbk_<prefix>_<secret>` API keys with
  `tlpt_<prefix>_<secret>` API keys.
- **BREAKING** Replace the `rag_session` cookie with `talipot_session`; existing
  browser sessions must sign in again.
- Preserve PostgreSQL tenant and content data through a database/role/volume
  migration rather than resetting the development database.
- Preserve archived OpenSpec artifacts as historical records; only active
  specifications and documentation are updated.
- Regenerate API clients and backend schemas from the updated OpenAPI contract.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `identity/api-keys`: change the approved API-key prefix from `rbk` to `tlpt`
  while preserving the existing secret storage and authorization model.
- `identity/authentication`: change the session cookie identifier to
  `talipot_session` and require re-authentication for sessions using the old
  cookie name.
- `mcp/access-surface`: change the stdio proxy configuration variables to
  `TALIPOT_URL` and `TALIPOT_API_KEY`.

## Impact

### Contract

- `contracts/openapi.yaml` metadata, API-key pattern, and MCP configuration
  examples.
- Generated backend Pydantic schemas and frontend API client.

### Database and migration

- PostgreSQL database, role, Compose volume, and local connection URL.
- Existing tenant, document, chunk, audit, and configuration data must remain
  available after migration.
- Existing API-key records remain as metadata, but old `rbk_` secrets cannot be
  recovered or transformed from Argon2id hashes and must be recreated.

### Backend

- Rename `backend/app/` to `backend/talipot/` and update all imports, entrypoints,
  tests, tooling paths, and package metadata.
- Update FastAPI, MCP, bootstrap, worker, logging, settings, and authentication
  identifiers.

### Frontend

- Update visible brand, document title, package metadata, snippets, tests, and
  starter assets that are part of the product shell.

### Documentation and project metadata

- Update active README, AGENTS, design, security, architecture, wireframe, and
  OpenSpec configuration references.
- Leave `openspec/changes/archive/` unchanged.

## In Scope

- Full active codebase and configuration rename described above.
- Generated artifact regeneration.
- Database preservation procedure and verification.
- Tests for new API-key, cookie, MCP configuration, and namespace behavior.

## Out of Scope

- Changes to REST route paths, MCP tool names, database table schemas, or domain
  authorization behavior.
- Rewriting archived OpenSpec proposals, designs, tasks, or historical specs.
- Introducing a marketing site or new visual identity beyond replacing the
  confirmed product name in the existing console.

## Decisions Requiring User Approval

None. The product name, identifiers, full Python namespace rename, data
preservation requirement, and historical archive policy were approved.
