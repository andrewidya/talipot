# Design

## Context

The application pins `fastembed==0.9.1` and the `intfloat/multilingual-e5-small`
profile at revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`. FastEmbed exposes
this profile as a custom model rather than a built-in model, while the existing
runtime passes the model name directly to `TextEmbedding`. The runtime also
requires local-only loading and a repository-specific checksum manifest.

## Goals / Non-Goals

**Goals:**

- Register the existing E5-small profile with FastEmbed's custom-model API.
- Provision only the ONNX model and tokenizer files needed by that registration.
- Pin downloads to the existing immutable revision and verify local SHA-256 files.
- Make the same runtime usable by ingestion and retrieval query embedding.
- Keep missing or invalid artifacts fail-closed for the required embedding runtime.

**Non-Goals:**

- Download models during API or worker startup.
- Change the embedding model, vector dimension, collection configuration, or database schema.
- Change the optional reranker or its RRF fallback behavior.

## Decisions

1. **Use FastEmbed custom registration.** Register the profile once before constructing
   `TextEmbedding`, with mean pooling, normalization, dimension `384`, source
   `intfloat/multilingual-e5-small`, and model file `onnx/model.onnx`. This preserves
   the existing profile and avoids a vector migration. A model switch was rejected
   because it would require reindexing and change retrieval compatibility.

2. **Use an explicit provisioning command.** A backend CLI downloads the repository
   snapshot at the pinned revision into a temporary directory, keeps only the ONNX
   model and tokenizer/config files, calculates SHA-256 entries, writes the manifest,
   and atomically renames the completed directory into the configured artifact path.
   Startup auto-download was rejected because it makes service readiness depend on
   network availability and complicates multi-process startup.

3. **Keep verification in the runtime.** The loader always validates the manifest
   and every listed file before local-only model construction. Provisioning is not
   trusted merely because it ran successfully.

4. **Use one profile object for both paths.** Ingestion and query embedding call the
   same registration and artifact loader, preventing a model or tokenizer mismatch
   between stored vectors and search vectors.

## Risks / Trade-offs

- [Risk] The initial provisioning download is large and requires outbound access to
  Hugging Face. -> Use an explicit command with progress and a clear failure; runtime
  remains local-only afterward.
- [Risk] A process can observe a partially provisioned directory. -> Download in a
  unique temporary directory and atomically replace the target only after manifest
  verification.
- [Risk] The artifact can be deleted after provisioning. -> Runtime verification
  fails before claim or query embedding, rather than producing incompatible vectors.
- [Risk] The Hugging Face repository may change its file layout at a future revision.
  -> The revision is immutable and provisioning validates the required paths before
  writing the manifest.

## Migration Plan

1. Add the custom registration and provisioning command.
2. Run the provisioning command from `backend/` so the default `.data` paths resolve
   consistently.
3. Run worker and API model smoke tests; no database migration is required.
4. Roll back by removing the new provisioning/runtime code and deleting the local
   artifact directory. Existing database vectors remain compatible because the
   profile does not change.

## SQL / pgvector Impact

No DB/pgvector impact. Tables, columns, constraints, vector dimension, index type,
operator class, and distance operator are unchanged.

## Security / RBAC

No security impact to authorization or tenant isolation. Model downloads use a
public pinned repository and must not log credentials. Artifact verification fails
closed, and model paths or download exceptions are not returned through HTTP errors.

## Decisions Requiring User Approval

None.
