from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any, Protocol

from fastembed import TextEmbedding
from fastembed.common.model_description import ModelSource, PoolingType
from fastembed.rerank.cross_encoder import TextCrossEncoder

from talipot.core.config import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EMBEDDING_PREFIX,
    EMBEDDING_REVISION,
    RERANKER_MODEL,
    RERANKER_REVISION,
    Settings,
    get_settings,
)


class EmbeddingModel(Protocol):
    def embed(self, documents: list[str], batch_size: int) -> Any: ...


class EmbeddingRuntimeError(RuntimeError):
    """Raised when the configured embedding runtime is not safe to use."""


class RerankerRuntimeError(RuntimeError):
    """Raised when the configured reranker runtime is not safe to use."""


@dataclass(frozen=True, slots=True)
class EmbeddingProfile:
    model: str
    revision: str
    dimension: int
    prefix: str

    @classmethod
    def from_settings(cls, settings: Settings) -> EmbeddingProfile:
        profile = cls(
            model=settings.embedding_model,
            revision=settings.embedding_revision,
            dimension=settings.embedding_dimension,
            prefix=settings.embedding_prefix,
        )
        profile.validate()
        return profile

    def validate(self) -> None:
        if self.model != EMBEDDING_MODEL:
            raise EmbeddingRuntimeError("Embedding model is not approved.")
        if self.revision != EMBEDDING_REVISION:
            raise EmbeddingRuntimeError("Embedding model revision is not approved.")
        if self.dimension != EMBEDDING_DIMENSION:
            raise EmbeddingRuntimeError("Embedding dimension is not approved.")
        if self.prefix != EMBEDDING_PREFIX:
            raise EmbeddingRuntimeError("Embedding prefix is not approved.")


@dataclass(frozen=True, slots=True)
class EmbeddingRuntime:
    model: EmbeddingModel
    profile: EmbeddingProfile

    @classmethod
    def load(
        cls,
        settings: Settings | None = None,
        model_factory: Any = TextEmbedding,
    ) -> EmbeddingRuntime:
        resolved_settings = settings or get_settings()
        profile = EmbeddingProfile.from_settings(resolved_settings)
        model_kwargs = {"model_name": profile.model, "revision": profile.revision}
        artifact_verified = False
        if model_factory is TextEmbedding:
            artifact_path = _verify_pinned_artifact(resolved_settings, profile)
            _register_custom_embedding_model()
            model_kwargs.update(
                specific_model_path=str(artifact_path),
                local_files_only=True,
            )
            artifact_verified = True
        model = model_factory(**model_kwargs)
        _validate_loaded_model(model, profile, artifact_verified=artifact_verified)
        return cls(model=model, profile=profile)


@dataclass(frozen=True, slots=True)
class RerankerProfile:
    model: str
    revision: str
    artifact_path: str
    manifest_path: str

    @classmethod
    def from_settings(cls, settings: Settings) -> RerankerProfile:
        profile = cls(
            model=settings.reranker_model,
            revision=settings.reranker_revision,
            artifact_path=settings.reranker_artifact_path,
            manifest_path=settings.reranker_manifest_path,
        )
        profile.validate()
        return profile

    def validate(self) -> None:
        if self.model != RERANKER_MODEL:
            raise RerankerRuntimeError("Reranker model is not approved.")
        if self.revision != RERANKER_REVISION:
            raise RerankerRuntimeError("Reranker revision is not approved.")


@dataclass(frozen=True, slots=True)
class RerankerRuntime:
    model: Any
    profile: RerankerProfile

    @classmethod
    def load(
        cls,
        settings: Settings | None = None,
        model_factory: Any = TextCrossEncoder,
    ) -> RerankerRuntime | None:
        resolved_settings = settings or get_settings()
        profile = RerankerProfile.from_settings(resolved_settings)
        artifact_path = Path(profile.artifact_path).expanduser().resolve()
        manifest_path = Path(profile.manifest_path).expanduser().resolve()
        if not artifact_path.exists() and not manifest_path.exists():
            return None
        if not artifact_path.is_dir() or not manifest_path.is_file():
            raise RerankerRuntimeError("Reranker artifact is incomplete.")
        files = _read_reranker_manifest(manifest_path, profile)
        _verify_reranker_files(artifact_path, files)
        try:
            model = model_factory(
                model_name=profile.model,
                cache_dir=str(artifact_path),
                specific_model_path=str(artifact_path),
                local_files_only=True,
            )
        except Exception as error:
            raise RerankerRuntimeError("Reranker model could not be loaded.") from error
        loaded_name = getattr(model, "model_name", None)
        if loaded_name is not None and loaded_name.lower() != profile.model.lower():
            raise RerankerRuntimeError("Loaded reranker does not match the profile.")
        return cls(model=model, profile=profile)


def _verify_pinned_artifact(settings: Settings, profile: EmbeddingProfile) -> Path:
    artifact_path = Path(settings.embedding_model_path).expanduser().resolve()
    manifest_path = Path(settings.embedding_manifest_path).expanduser().resolve()
    files = _read_pinned_manifest(manifest_path, profile)
    _verify_artifact_files(artifact_path, files)
    return artifact_path


def _read_pinned_manifest(
    manifest_path: Path, profile: EmbeddingProfile
) -> dict[str, str]:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise EmbeddingRuntimeError(
            "Pinned embedding model manifest is unavailable or invalid."
        ) from error
    if not isinstance(manifest, dict):
        raise EmbeddingRuntimeError("Pinned embedding model manifest is invalid.")
    if (
        manifest.get("model") != profile.model
        or manifest.get("revision") != profile.revision
        or manifest.get("dimension") != profile.dimension
    ):
        raise EmbeddingRuntimeError(
            "Pinned embedding model manifest does not match the profile."
        )
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        raise EmbeddingRuntimeError(
            "Pinned embedding model manifest has no file checksums."
        )
    if not all(
        isinstance(path, str) and isinstance(checksum, str) and len(checksum) == 64
        for path, checksum in files.items()
    ):
        raise EmbeddingRuntimeError(
            "Pinned embedding model manifest has invalid checksums."
        )
    return files


def _verify_artifact_files(artifact_path: Path, files: dict[str, str]) -> None:
    resolved_artifact_path = artifact_path.resolve()
    for relative_path, expected_hash in files.items():
        relative = Path(relative_path)
        if relative.is_absolute() or ".." in relative.parts:
            raise EmbeddingRuntimeError(
                "Pinned embedding manifest contains an unsafe path."
            )
        file_path = (resolved_artifact_path / relative).resolve()
        if resolved_artifact_path not in file_path.parents or not file_path.is_file():
            raise EmbeddingRuntimeError(
                "Pinned embedding model artifact is incomplete."
            )
        digest = hashlib.sha256()
        try:
            with file_path.open("rb") as model_file:
                for block in iter(lambda: model_file.read(1024 * 1024), b""):
                    digest.update(block)
        except OSError as error:
            raise EmbeddingRuntimeError(
                "Pinned embedding model artifact is unreadable."
            ) from error
        if digest.hexdigest() != expected_hash.lower():
            raise EmbeddingRuntimeError(
                "Pinned embedding model artifact checksum mismatch."
            )


def _validate_loaded_model(
    model: EmbeddingModel,
    profile: EmbeddingProfile,
    *,
    artifact_verified: bool,
) -> None:
    loaded_name = getattr(model, "model_name", None)
    if loaded_name is not None and loaded_name.lower() != profile.model.lower():
        raise EmbeddingRuntimeError(
            "Loaded embedding model does not match the profile."
        )

    loaded_revision = getattr(model, "revision", None) or getattr(
        model, "model_revision", None
    )
    if loaded_revision is not None and loaded_revision != profile.revision:
        raise EmbeddingRuntimeError(
            "Loaded embedding revision does not match the profile."
        )
    if loaded_revision is None and not artifact_verified:
        raise EmbeddingRuntimeError(
            "Loaded embedding model does not expose a verified revision."
        )


class EmbeddingRuntimeLoader:
    """Thread-safe, process-local loader for the worker's embedding model."""

    def __init__(
        self, settings: Settings | None = None, model_factory: Any = TextEmbedding
    ) -> None:
        self._settings = settings
        self._model_factory = model_factory
        self._runtime: EmbeddingRuntime | None = None
        self._lock = Lock()

    def load(self) -> EmbeddingRuntime:
        if self._runtime is not None:
            return self._runtime
        with self._lock:
            if self._runtime is None:
                self._runtime = EmbeddingRuntime.load(
                    self._settings, self._model_factory
                )
        return self._runtime


_embedding_runtime_loader = EmbeddingRuntimeLoader()


_custom_embedding_registration_lock = Lock()
_custom_embedding_registered = False


def _register_custom_embedding_model() -> None:
    global _custom_embedding_registered
    if _custom_embedding_registered:
        return
    with _custom_embedding_registration_lock:
        if _custom_embedding_registered:
            return
        supported_models = TextEmbedding.list_supported_models()
        if not any(
            model.get("model", "").lower() == EMBEDDING_MODEL.lower()
            for model in supported_models
        ):
            TextEmbedding.add_custom_model(
                model=EMBEDDING_MODEL,
                pooling=PoolingType.MEAN,
                normalization=True,
                sources=ModelSource(hf=EMBEDDING_MODEL),
                dim=EMBEDDING_DIMENSION,
                model_file="onnx/model.onnx",
            )
        _custom_embedding_registered = True


def load_embedding_runtime() -> EmbeddingRuntime:
    """Load the singleton runtime for startup/lifespan dependency injection."""

    return _embedding_runtime_loader.load()


class RerankerRuntimeLoader:
    """Thread-safe, process-local loader for the optional reranker model."""

    def __init__(
        self, settings: Settings | None = None, model_factory: Any = TextCrossEncoder
    ) -> None:
        self._settings = settings
        self._model_factory = model_factory
        self._runtime: RerankerRuntime | None = None
        self._loaded = False
        self._lock = Lock()

    def load(self) -> RerankerRuntime | None:
        if self._loaded:
            return self._runtime
        with self._lock:
            if not self._loaded:
                self._runtime = RerankerRuntime.load(
                    self._settings, self._model_factory
                )
                self._loaded = True
        return self._runtime


_reranker_runtime_loader = RerankerRuntimeLoader()


def load_reranker_runtime() -> RerankerRuntime | None:
    """Load the optional reranker once during application startup."""

    return _reranker_runtime_loader.load()


def _read_reranker_manifest(
    manifest_path: Path, profile: RerankerProfile
) -> dict[str, str]:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RerankerRuntimeError(
            "Reranker manifest is unavailable or invalid."
        ) from error
    if not isinstance(manifest, dict):
        raise RerankerRuntimeError("Reranker manifest is invalid.")
    if (
        manifest.get("model") != profile.model
        or manifest.get("revision") != profile.revision
    ):
        raise RerankerRuntimeError("Reranker manifest does not match the profile.")
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        raise RerankerRuntimeError("Reranker manifest has no file checksums.")
    if not all(
        isinstance(path, str) and isinstance(checksum, str) and len(checksum) == 64
        for path, checksum in files.items()
    ):
        raise RerankerRuntimeError("Reranker manifest has invalid checksums.")
    return files


def _verify_reranker_files(artifact_path: Path, files: dict[str, str]) -> None:
    for relative_path, expected_hash in files.items():
        file_path = (artifact_path / relative_path).resolve()
        if artifact_path not in file_path.parents or not file_path.is_file():
            raise RerankerRuntimeError("Reranker artifact is incomplete.")
        digest = hashlib.sha256()
        try:
            with file_path.open("rb") as model_file:
                for block in iter(lambda: model_file.read(1024 * 1024), b""):
                    digest.update(block)
        except OSError as error:
            raise RerankerRuntimeError("Reranker artifact is unreadable.") from error
        if digest.hexdigest() != expected_hash.lower():
            raise RerankerRuntimeError("Reranker artifact checksum mismatch.")
