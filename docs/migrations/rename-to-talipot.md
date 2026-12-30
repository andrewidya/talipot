# Talipot Database Rename

This procedure preserves the existing PostgreSQL data while moving the local
database from the RAG Brain identifiers to the Talipot identifiers. Do not run
the volume removal step until the restore and application checks pass.

## 1. Capture The Existing Database

Stop the API and worker, then create a custom-format dump from the old database
before changing the Compose configuration:

```bash
docker exec rag-brain-db pg_dump \
  -U "$OLD_DATABASE_USER" \
  -d "$OLD_DATABASE_NAME" \
  --format=custom \
  --file=/tmp/talipot-rename.dump
docker cp rag-brain-db:/tmp/talipot-rename.dump ./talipot-rename.dump
pg_restore --list ./talipot-rename.dump > ./talipot-rename.dump.list
```

Confirm that the dump contains the `vector` extension and the application
tables before continuing. Keep the dump outside the database container until
the migration is verified.

## 2. Start The Talipot Database

After updating `.env` from `rag_brain`/`rag_session` to `talipot`/
`talipot_session`, start a fresh Talipot volume:

```bash
make db-up
docker compose exec db psql -U talipot -d talipot \
  -c 'CREATE EXTENSION IF NOT EXISTS vector'
```

The existing `rag_brain_pgdata` volume is not deleted or reused implicitly.

## 3. Restore And Verify

Restore the dump into the new database, then verify schema and representative
data before starting application processes:

```bash
cat ./talipot-rename.dump | docker compose exec -T db \
  pg_restore -U talipot -d talipot --exit-on-error
make db-migrate-check
docker compose exec db psql -U talipot -d talipot -c \
  "SELECT extname FROM pg_extension WHERE extname = 'vector'"
```

Compare row counts for `tenants`, `documents`, `chunks`, `audit_events`, and
`api_keys` against the old database. Run a tenant-scoped search smoke test and
confirm that the restored service still applies tenant and ACL filtering.

Existing `rbk_` API-key secrets cannot be recovered from their hashes. Keep the
key metadata for audit history, revoke old keys if required by operations, and
create replacement keys with the `tlpt_` format. Existing browser sessions must
sign in again because the cookie is now `talipot_session`.

## 4. Rollback

If restore or application verification fails, stop Talipot processes, restore the
old `.env` and Compose configuration, and start the original `rag-brain-db`
container against `rag_brain_pgdata`. Keep the dump and original volume until
post-migration verification is complete.

Do not run `make db-reset` as part of this procedure. That command removes the
active Docker volume and is not a data-preserving migration step.
