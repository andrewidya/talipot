# Design

## Context

The repository currently uses `RAG Brain` in active product text and uses
`rag_brain`, `RAG_BRAIN`, `rbk`, `rag_session`, and the Python `app` namespace in
runtime code. The REST contract is the source of truth for generated models and
the frontend client. Authentication and MCP configuration are externally
observable, while the database rename is an operational migration over an
unchanged schema.

## Goals / Non-Goals

**Goals:**

- Make `Talipot RAG` and the `talipot` namespace canonical in all active code,
  configuration, generated artifacts, and documentation.
- Preserve PostgreSQL data while moving the local deployment to the Talipot
  database, role, Compose project, and volume names.
- Make new API keys, sessions, MCP snippets, and error messages use only the new
  identifiers.
- Keep REST paths, MCP tool names, authorization behavior, and database schema
  unchanged.

**Non-Goals:**

- Supporting old `rbk_` credentials or `RAG_BRAIN_*` variables after the rename.
- Rewriting archived OpenSpec history.
- Renaming architectural directories `backend/` and `frontend/`.
- Changing embedding, retrieval, RBAC, or database table/index behavior.

## Decisions

### Canonical naming map

The implementation uses this fixed mapping:

| Concern | Talipot value |
|---|---|
| Display brand | `Talipot RAG` |
| Slug | `talipot` |
| Python package | `talipot` |
| Environment prefix | `TALIPOT` |
| API key prefix | `tlpt` |
| Session cookie | `talipot_session` |
| Logger namespace | `talipot.*` |
| Database and role | `talipot` |
| Compose project/container | `talipot`, `talipot-db` |
| Volume | `talipot_pgdata` |

### Python namespace rename

Rename `backend/app/` to `backend/talipot/` and update imports, module entrypoints,
generated-schema output, Makefile commands, tests, and active instructions. This
is preferred over leaving a compatibility `app` package because the request is a
full technical rename and there are no supported external Python consumers at
this stage.

### Contract-first API-key and MCP changes

Update `contracts/openapi.yaml` first for the `tlpt_` pattern and
`TALIPOT_*` MCP configuration fields, then run `make generate`. Generated files
remain excluded from manual edits. Backend parsing and frontend snippets are
updated only after the contract changes.

### PostgreSQL preservation migration

Use a dump/restore migration instead of relying on changed `POSTGRES_*`
environment values against an existing volume. Compose initialization variables
only create the database and role for a fresh cluster, so the migration will:

1. Stop application and worker processes and take a verified custom-format dump
   from the existing database.
2. Start the Talipot Compose database with `talipot_pgdata` and the `talipot`
   database/role.
3. Restore the dump, verify extensions, migrations, row counts, and a sample
   tenant-scoped retrieval path.
4. Update the connection URL and remove the old local volume only after the
   restore is verified.

The implementation will document these commands without executing destructive
volume removal. Rollback is to stop the Talipot services, restore the old
environment and Compose configuration, and use the original volume/dump.

### Existing credentials

Old sessions are intentionally invalidated by changing the cookie name. Existing
API-key rows and metadata remain in the database, but their complete old tokens
cannot be recovered from Argon2id hashes and cannot be transformed safely into
`tlpt_` tokens. The migration will revoke old key records where appropriate and
document that administrators must create replacement keys.

### Database and pgvector impact

There is **no DB/pgvector schema impact**: no tables, columns, constraints,
extensions, vector indexes, operator classes, or distance operators change. The
impact is limited to database/role names, Compose volume identity, connection
configuration, and data transfer. Verification uses `alembic check`, dump/restore
round-trip checks, row counts, and a retrieval smoke test.

### Security and authorization

There is no authorization policy change. Session-authenticated users retain the
same roles and tenant boundaries; API-key principals retain the same scopes and
ACL restrictions. The new key format is parsed before lookup, old formats fail
closed with generic `401`, and no secret or hash is logged or copied into the
frontend. Security verification covers old-key rejection, new-key acceptance,
cookie attributes, legacy-cookie rejection, MCP environment validation, and
tenant/RBAC regression tests.

## Risks / Trade-offs

- [Existing API clients use `rbk_` keys] -> Reject them explicitly and document
  replacement-key creation before deployment.
- [Browser sessions disappear after deployment] -> Treat the cookie change as an
  intentional sign-in boundary and show the existing generic unauthenticated
  flow.
- [A restore can omit data or extensions] -> Use a custom-format dump, verify
  restore success, compare row counts, run `alembic check`, and exercise a
  tenant-scoped retrieval request before removing the old volume.
- [Generated files drift from the contract] -> Run `make generate` after the
  OpenAPI edit and include generated diffs in review.
- [Residual old identifiers remain in active files] -> Run a tracked-file search
  that excludes `openspec/changes/archive/` and fail verification on any old
  runtime or branding identifier.
- [Renaming the Python namespace creates import gaps] -> Use a complete import
  search, run backend tests, worker/module smoke checks, and the frontend/API
  generation pipeline before completion.

## Migration Plan

1. Apply source, contract, generated-code, configuration, and documentation
   changes in the feature worktree.
2. Run static checks and tests without deleting the existing database volume.
3. Execute the documented dump/restore procedure in a disposable or local
   environment and verify data and migrations.
4. Deploy Talipot configuration and require replacement API keys.
5. Keep the old dump/volume available until post-migration verification passes;
   remove it only as an explicit operator action.

Rollback restores the pre-rename branch/configuration and points the application
back to the original database/user and volume. Any replacement API keys created
after the rename must be recreated in the old environment if rollback is needed.

## Open Questions

None.

## Decisions Requiring User Approval

None.
