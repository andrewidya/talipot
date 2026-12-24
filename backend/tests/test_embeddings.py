import hashlib
import json

import pytest

import talipot.core.ml_models as ml_models
from talipot.core.config import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EMBEDDING_PREFIX,
    EMBEDDING_REVISION,
    Settings,
)
from talipot.core.ml_models import (
    EmbeddingProfile,
    EmbeddingRuntime,
    EmbeddingRuntimeError,
    EmbeddingRuntimeLoader,
    _verify_pinned_artifact,
)
from talipot.services.embeddings import (
    ChunkEmbeddingInput,
    EmbeddingDimensionError,
    EmbeddingGenerationError,
    EmbeddingResourceLimitError,
    EmbeddingService,
)


class FakeModel:
    def __init__(self, dimension: int = EMBEDDING_DIMENSION) -> None:
        self.dimension = dimension
        self.revision = EMBEDDING_REVISION
        self.calls: list[tuple[list[str], int]] = []

    def embed(self, documents: list[str], batch_size: int) -> list[list[float]]:
        self.calls.append((documents, batch_size))
        return [[float(index)] * self.dimension for index, _ in enumerate(documents)]

    def token_count(self, text: str) -> int:
        return len(text.split())


class FailingModel(FakeModel):
    def embed(self, documents: list[str], batch_size: int) -> list[list[float]]:
        raise RuntimeError("model details must not escape")


def runtime(model: FakeModel | None = None) -> EmbeddingRuntime:
    profile = EmbeddingProfile(
        model=EMBEDDING_MODEL,
        revision=EMBEDDING_REVISION,
        dimension=EMBEDDING_DIMENSION,
        prefix=EMBEDDING_PREFIX,
    )
    return EmbeddingRuntime(model=model or FakeModel(), profile=profile)


def test_embedding_input_has_prefix_and_approved_context_only() -> None:
    model = FakeModel()
    service = EmbeddingService(runtime(model), batch_size=2)

    service.embed(
        [
            ChunkEmbeddingInput(
                title="Runbook",
                heading_path=("Operations", "Deploy"),
                content="Restart the service.",
            )
        ]
    )

    [input_text] = model.calls[0][0]
    assert input_text == (
        "passage: Title: Runbook\nSection: Operations > Deploy\n\nRestart the service."
    )
    for excluded in ("tenant", "acl", "storage", "secret", "content_hash"):
        assert excluded not in input_text.lower()


def test_embeddings_are_batched_and_include_provenance() -> None:
    model = FakeModel()
    service = EmbeddingService(runtime(model), batch_size=2)
    chunks = [
        ChunkEmbeddingInput(content=f"Content {number}", title="Title")
        for number in range(5)
    ]

    results = service.embed(chunks)

    assert [len(call[0]) for call in model.calls] == [2, 2, 1]
    assert all(call[1] == 2 for call in model.calls)
    assert results[0].provenance.model == EMBEDDING_MODEL
    assert results[0].provenance.revision == EMBEDDING_REVISION
    assert results[0].provenance.dimension == EMBEDDING_DIMENSION
    assert results[0].provenance.prefix == EMBEDDING_PREFIX
    assert results[0].provenance.token_count > 0
    expected_hash = hashlib.sha256(model.calls[0][0][0].encode()).hexdigest()
    assert results[0].provenance.input_hash == expected_hash


def test_model_failure_is_sanitized() -> None:
    service = EmbeddingService(runtime(FailingModel()))

    with pytest.raises(EmbeddingGenerationError, match="generation failed"):
        service.embed([ChunkEmbeddingInput(content="content", title="title")])


def test_wrong_dimension_is_rejected() -> None:
    service = EmbeddingService(runtime(FakeModel(dimension=EMBEDDING_DIMENSION - 1)))

    with pytest.raises(EmbeddingDimensionError, match="dimension must be 384"):
        service.embed([ChunkEmbeddingInput(content="content", title="title")])


def test_input_token_limit_is_enforced_before_model_call() -> None:
    model = FakeModel()
    service = EmbeddingService(runtime(model), max_tokens=3)

    with pytest.raises(EmbeddingResourceLimitError):
        service.embed(
            [ChunkEmbeddingInput(content="one two three four", title="title")]
        )
    assert model.calls == []


def test_runtime_loader_constructs_model_once() -> None:
    models: list[FakeModel] = []

    def factory(**_: object) -> FakeModel:
        model = FakeModel()
        models.append(model)
        return model

    loader = EmbeddingRuntimeLoader(Settings(), factory)

    assert loader.load() is loader.load()
    assert len(models) == 1


def test_custom_fastembed_registration_preserves_approved_profile(monkeypatch) -> None:
    registration: dict[str, object] = {}
    monkeypatch.setattr(ml_models, "_custom_embedding_registered", False)
    monkeypatch.setattr(ml_models.TextEmbedding, "list_supported_models", lambda: [])
    monkeypatch.setattr(
        ml_models.TextEmbedding,
        "add_custom_model",
        lambda **kwargs: registration.update(kwargs),
    )

    ml_models._register_custom_embedding_model()

    assert registration["model"] == EMBEDDING_MODEL
    assert registration["dim"] == EMBEDDING_DIMENSION
    assert registration["model_file"] == "onnx/model.onnx"
    assert registration["normalization"] is True


def test_runtime_rejects_unapproved_profile() -> None:
    profile = EmbeddingProfile(
        model="unapproved-model",
        revision=EMBEDDING_REVISION,
        dimension=EMBEDDING_DIMENSION,
        prefix=EMBEDDING_PREFIX,
    )

    with pytest.raises(EmbeddingRuntimeError):
        profile.validate()


def test_runtime_rejects_model_without_pinned_revision() -> None:
    class UnpinnedModel(FakeModel):
        def __init__(self) -> None:
            super().__init__()
            self.revision = None

    with pytest.raises(EmbeddingRuntimeError, match="revision"):
        EmbeddingRuntime.load(model_factory=lambda **_: UnpinnedModel())


def test_pinned_artifact_manifest_verifies_model_and_file_hash(tmp_path) -> None:
    artifact_path = tmp_path / "model"
    artifact_path.mkdir()
    model_file = artifact_path / "onnx" / "model.onnx"
    model_file.parent.mkdir()
    model_file.write_bytes(b"pinned model artifact")
    model_hash = hashlib.sha256(model_file.read_bytes()).hexdigest()
    manifest_path = artifact_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "model": EMBEDDING_MODEL,
                "revision": EMBEDDING_REVISION,
                "dimension": EMBEDDING_DIMENSION,
                "files": {"onnx/model.onnx": model_hash},
            }
        )
    )
    settings = Settings(
        embedding_model_path=str(artifact_path),
        embedding_manifest_path=str(manifest_path),
    )

    assert (
        _verify_pinned_artifact(settings, runtime().profile) == artifact_path.resolve()
    )


def test_pinned_artifact_manifest_rejects_path_traversal(tmp_path) -> None:
    artifact_path = tmp_path / "model"
    artifact_path.mkdir()
    manifest_path = artifact_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "model": EMBEDDING_MODEL,
                "revision": EMBEDDING_REVISION,
                "dimension": EMBEDDING_DIMENSION,
                "files": {"../outside.onnx": "0" * 64},
            }
        )
    )
    settings = Settings(
        embedding_model_path=str(artifact_path),
        embedding_manifest_path=str(manifest_path),
    )

    with pytest.raises(EmbeddingRuntimeError, match="unsafe path"):
        _verify_pinned_artifact(settings, runtime().profile)


def test_pinned_artifact_manifest_rejects_profile_mismatch(tmp_path) -> None:
    artifact_path = tmp_path / "model"
    artifact_path.mkdir()
    manifest_path = artifact_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "model": "other/model",
                "revision": EMBEDDING_REVISION,
                "dimension": EMBEDDING_DIMENSION,
                "files": {"model.onnx": "0" * 64},
            }
        )
    )
    settings = Settings(
        embedding_model_path=str(artifact_path),
        embedding_manifest_path=str(manifest_path),
    )

    with pytest.raises(EmbeddingRuntimeError, match="does not match"):
        _verify_pinned_artifact(settings, runtime().profile)


def test_pinned_artifact_manifest_rejects_checksum_mismatch(tmp_path) -> None:
    artifact_path = tmp_path / "model"
    artifact_path.mkdir()
    model_file = artifact_path / "model.onnx"
    model_file.write_bytes(b"actual")
    manifest_path = artifact_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "model": EMBEDDING_MODEL,
                "revision": EMBEDDING_REVISION,
                "dimension": EMBEDDING_DIMENSION,
                "files": {"model.onnx": "0" * 64},
            }
        )
    )
    settings = Settings(
        embedding_model_path=str(artifact_path),
        embedding_manifest_path=str(manifest_path),
    )

    with pytest.raises(EmbeddingRuntimeError, match="checksum"):
        _verify_pinned_artifact(settings, runtime().profile)
