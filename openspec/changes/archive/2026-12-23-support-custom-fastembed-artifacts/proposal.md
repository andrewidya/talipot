# Proposal

## Why

The configured `intfloat/multilingual-e5-small` profile is not a built-in FastEmbed model in the pinned runtime, so the worker cannot start even when the model artifact is present. The ingestion and retrieval paths need one explicit custom-model registration and a reproducible, checksum-verified local artifact layout.

## What Changes

- Register `intfloat/multilingual-e5-small` as a custom FastEmbed model with mean pooling, normalization, dimension `384`, and the existing pinned revision.
- Add a provisioning command that downloads the ONNX model and tokenizer files at the pinned revision into the configured local artifact directory.
- Generate and verify a SHA-256 manifest for the embedding artifact before it is loaded by ingestion or query retrieval.
- Preserve fail-closed worker startup when the artifact is missing, incomplete, mismatched, or corrupted.
- Keep the existing optional reranker behavior unchanged; retrieval continues to fall back to RRF when reranking is unavailable.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `knowledge/ingestion`: the pinned embedding profile must be registered and loaded from the verified custom artifact.
- `knowledge/retrieval`: query embedding must use the same registered and verified profile as ingestion.

## Impact

- Backend model loading and worker startup under `backend/app/core/ml_models.py`.
- New model artifact provisioning module and CLI under `backend/app/`.
- Direct `huggingface-hub` dependency in `backend/pyproject.toml` and lockfile.
- Embedding and retrieval tests, configuration tests, and developer documentation.
- No OpenAPI, database schema, migration, pgvector index, or frontend changes.

## In Scope

- Custom registration and verified local provisioning for the existing embedding profile.
- Reuse of that profile by both ingestion embeddings and retrieval query embeddings.
- Safe failure behavior and tests for missing, mismatched, and corrupted artifacts.

## Out of Scope

- Automatic model downloads during API or worker startup.
- Changes to the reranker artifact or reranking fallback semantics.
- Switching embedding models, changing vector dimensions, or reindexing existing documents.
- New API endpoints or UI controls for model management.

## Decisions Requiring User Approval

None. The user approved retaining the existing `multilingual-e5-small` profile and implementing option 1.
