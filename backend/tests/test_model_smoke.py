from __future__ import annotations

from pathlib import Path

import pytest

from talipot.core.config import EMBEDDING_DIMENSION, get_settings
from talipot.core.ml_models import load_embedding_runtime


@pytest.mark.slow
def test_pinned_embedding_model_smoke() -> None:
    settings = get_settings()
    if not Path(settings.embedding_manifest_path).is_file():
        pytest.skip("pinned model artifact is not provisioned in this environment")

    runtime = load_embedding_runtime()
    vectors = list(runtime.model.embed(["query: release smoke"], batch_size=1))

    assert len(vectors) == 1
    assert len(vectors[0]) == EMBEDDING_DIMENSION
