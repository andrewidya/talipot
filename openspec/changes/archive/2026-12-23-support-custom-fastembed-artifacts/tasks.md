# Tasks

## 1. Backend Model Runtime

- [x] 1.1 Add custom registration for `intfloat/multilingual-e5-small` with the pinned ONNX source, mean pooling, normalization, and dimension `384`; add runtime tests proving registration occurs before construction and preserves the approved profile. Verified with `cd backend && uv run pytest tests/test_embeddings.py -q`.
- [x] 1.2 Add a model artifact provisioning CLI using `huggingface-hub` that downloads the pinned revision to a temporary directory, writes a SHA-256 manifest, and atomically installs the artifact; add tests for required files, revision metadata, path traversal protection, and interrupted-download safety. Verified with `cd backend && uv run pytest tests/test_model_artifacts.py tests/test_embeddings.py -q`.
- [x] 1.3 Wire the verified artifact loader into both ingestion and retrieval embedding startup paths without changing reranker fallback behavior; add tests for missing, mismatched, corrupted, and valid artifacts. Verified with `cd backend && uv run pytest tests/test_embeddings.py tests/test_retrieval.py tests/test_worker_startup.py -q`.
- [x] 1.4 Add the direct `huggingface-hub` dependency and document the provisioning command, expected artifact paths, pinned revision, and local-only runtime behavior; verify `uv lock` and the documented command are consistent. Verified with `cd backend && uv lock --check`.
- [x] 1.5 Reset ingestion attempts when an authorized retry or reindex starts a new processing cycle; add a regression test proving a max-attempts job becomes claimable again. Verified with `cd backend && uv run pytest tests/test_ingestion_api.py -q`.

## 2. Verification

- [x] 2.1 Provision the pinned embedding artifact locally and verify the generated manifest and model smoke test load successfully. Verified with `cd backend && uv run python -m app.core.model_artifacts` and a real `TextEmbedding` smoke test returning dimension `384`.
- [x] 2.2 Run `make lint`, `make test`, `make db-migrate-check`, dependency scanning, and secret scanning; record any unavailable tooling and verify the worker can start without claiming jobs before the artifact is provisioned. Verified: `make lint`, `make test`, `make generate`, `make db-migrate-check`, and `npm audit --audit-level=high` passed; the missing-artifact worker smoke test failed startup as required; `pip-audit` and `gitleaks` were unavailable.

## Workflow follow-up

- Archive the OpenSpec change after implementation review and verification are complete.
