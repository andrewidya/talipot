from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from operator import index
from typing import Any

from talipot.core.ml_models import EmbeddingProfile, EmbeddingRuntime

MAX_EMBEDDING_BATCH_SIZE = 128
MAX_EMBEDDING_TOKENS = 8192


class EmbeddingError(RuntimeError):
    """Base error for safe embedding failures."""


class EmbeddingGenerationError(EmbeddingError):
    """The model failed to generate a complete embedding batch."""


class EmbeddingDimensionError(EmbeddingError):
    """A model returned a vector with the wrong dimension."""


class EmbeddingResourceLimitError(EmbeddingError):
    """An embedding input exceeded a configured resource bound."""


@dataclass(frozen=True, slots=True)
class ChunkEmbeddingInput:
    """The only chunk fields permitted to influence embedding text."""

    content: str
    title: str
    heading_path: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class EmbeddingProvenance:
    model: str
    revision: str
    dimension: int
    prefix: str
    token_count: int
    input_hash: str


@dataclass(frozen=True, slots=True)
class EmbeddingResult:
    embedding: list[float]
    provenance: EmbeddingProvenance

    @property
    def vector(self) -> list[float]:
        return self.embedding

    @property
    def embedding_model(self) -> str:
        return self.provenance.model

    @property
    def embedding_revision(self) -> str:
        return self.provenance.revision

    @property
    def embedding_dimension(self) -> int:
        return self.provenance.dimension

    @property
    def embedding_prefix(self) -> str:
        return self.provenance.prefix

    @property
    def embedding_token_count(self) -> int:
        return self.provenance.token_count

    @property
    def embedding_input_hash(self) -> str:
        return self.provenance.input_hash


def build_embedding_input(chunk: ChunkEmbeddingInput, profile: EmbeddingProfile) -> str:
    profile.validate()
    heading = " > ".join(part.strip() for part in chunk.heading_path)
    return (
        f"{profile.prefix}Title: {chunk.title.strip()}\n"
        f"Section: {heading}\n\n{chunk.content}"
    )


class EmbeddingService:
    """Batch embedder that uses an injected, already-loaded model runtime."""

    def __init__(
        self,
        runtime: EmbeddingRuntime,
        batch_size: int = 32,
        max_tokens: int = MAX_EMBEDDING_TOKENS,
        token_counter: Callable[[str], int] | None = None,
    ) -> None:
        runtime.profile.validate()
        if not 1 <= batch_size <= MAX_EMBEDDING_BATCH_SIZE:
            raise ValueError("batch_size is outside the safe embedding bound.")
        if not 1 <= max_tokens <= MAX_EMBEDDING_TOKENS:
            raise ValueError("max_tokens is outside the safe embedding bound.")
        self._runtime = runtime
        self._batch_size = batch_size
        self._max_tokens = max_tokens
        self._token_counter = token_counter

    def embed(self, chunks: Iterable[ChunkEmbeddingInput]) -> list[EmbeddingResult]:
        prepared = [self._prepare_chunk(chunk) for chunk in chunks]
        results: list[EmbeddingResult] = []
        for start in range(0, len(prepared), self._batch_size):
            batch = prepared[start : start + self._batch_size]
            results.extend(self._embed_batch(batch))
        return results

    def embed_chunks(
        self, chunks: Iterable[ChunkEmbeddingInput]
    ) -> list[EmbeddingResult]:
        return self.embed(chunks)

    def _prepare_chunk(self, chunk: ChunkEmbeddingInput) -> tuple[str, int, str]:
        input_text = build_embedding_input(chunk, self._runtime.profile)
        token_count = self._count_tokens(input_text)
        if token_count > self._max_tokens:
            raise EmbeddingResourceLimitError(
                "Embedding input exceeds the token limit."
            )
        input_hash = hashlib.sha256(input_text.encode("utf-8")).hexdigest()
        return input_text, token_count, input_hash

    def _count_tokens(self, input_text: str) -> int:
        try:
            if self._token_counter is not None:
                raw_count = self._token_counter(input_text)
            else:
                model_counter = getattr(self._runtime.model, "token_count", None)
                raw_count = (
                    model_counter(input_text)
                    if callable(model_counter)
                    else len(input_text.split())
                )
            token_count = index(raw_count)
        except Exception as exc:
            raise EmbeddingGenerationError("Embedding tokenization failed.") from exc
        if token_count < 0:
            raise EmbeddingGenerationError("Embedding tokenization failed.")
        return token_count

    def _embed_batch(
        self, batch: Sequence[tuple[str, int, str]]
    ) -> list[EmbeddingResult]:
        input_texts = [item[0] for item in batch]
        try:
            vectors = list(
                self._runtime.model.embed(input_texts, batch_size=self._batch_size)
            )
        except Exception as exc:
            raise EmbeddingGenerationError("Embedding generation failed.") from exc
        if len(vectors) != len(batch):
            raise EmbeddingGenerationError(
                "Embedding model returned an incomplete batch."
            )

        return [
            self._build_result(vector, prepared)
            for vector, prepared in zip(vectors, batch, strict=True)
        ]

    def _build_result(
        self, vector: Any, prepared: tuple[str, int, str]
    ) -> EmbeddingResult:
        embedding = _as_float_vector(vector)
        expected_dimension = self._runtime.profile.dimension
        if len(embedding) != expected_dimension:
            raise EmbeddingDimensionError(
                f"Embedding dimension must be {expected_dimension}."
            )
        if not all(math.isfinite(component) for component in embedding):
            raise EmbeddingGenerationError("Embedding model returned invalid values.")
        _, token_count, input_hash = prepared
        profile = self._runtime.profile
        return EmbeddingResult(
            embedding=embedding,
            provenance=EmbeddingProvenance(
                model=profile.model,
                revision=profile.revision,
                dimension=profile.dimension,
                prefix=profile.prefix,
                token_count=token_count,
                input_hash=input_hash,
            ),
        )


def _as_float_vector(vector: Any) -> list[float]:
    values = vector.tolist() if hasattr(vector, "tolist") else vector
    try:
        return [float(component) for component in values]
    except (TypeError, ValueError) as exc:
        raise EmbeddingGenerationError(
            "Embedding model returned an invalid vector."
        ) from exc


BatchEmbedder = EmbeddingService
