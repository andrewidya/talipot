"""Deterministic, provenance-preserving document chunking."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

TokenCounter = Callable[[str], int]

_TOKEN_PATTERN = re.compile(r"\w+|[^\w\s]", re.UNICODE)
_PARAGRAPH_BOUNDARY = re.compile(r"\n[ \t]*\n+")
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?\u3002\uff01\uff1f])[ \t]+")
_LINE_BOUNDARY = re.compile(r"\n+")
_WHITESPACE_BOUNDARY = re.compile(r"\s+")


def approximate_token_count(text: str) -> int:
    """Count stable, tokenizer-free tokens for chunk sizing and provenance."""

    return sum(1 for _ in _TOKEN_PATTERN.finditer(text))


@dataclass(frozen=True, slots=True)
class Block:
    """A normalized parser output unit consumed by the chunker."""

    kind: str
    text: str
    page_start: int | None = None
    page_end: int | None = None
    heading_path: tuple[str, ...] = ()
    source_start: int | None = None
    source_end: int | None = None
    source_order: int = 0
    parser_version: str = "parser-v1"

    def __post_init__(self) -> None:
        if not self.kind:
            raise ValueError("block kind must not be empty")
        if not isinstance(self.text, str):
            raise TypeError("block text must be a string")
        if (self.page_start is None) != (self.page_end is None):
            raise ValueError("page_start and page_end must be provided together")
        if self.page_start is not None and self.page_start > self.page_end:
            raise ValueError("page_start must not exceed page_end")
        if self.source_start is not None and self.source_start < 0:
            raise ValueError("source_start must not be negative")
        if self.source_end is not None and self.source_end < 0:
            raise ValueError("source_end must not be negative")
        if (
            self.source_start is not None
            and self.source_end is not None
            and self.source_start > self.source_end
        ):
            raise ValueError("source_start must not exceed source_end")
        object.__setattr__(self, "heading_path", tuple(self.heading_path))

    @property
    def block_type(self) -> str:
        """Alias used by callers that name the parser kind ``block_type``."""

        return self.kind


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    """Bounded settings for one deterministic chunking pass."""

    chunk_size: int = 512
    chunk_overlap: int = 64
    max_chunks: int = 10_000
    chunker_version: str = "chunker-v1"

    def __post_init__(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be between zero and chunk_size - 1")
        if self.max_chunks <= 0:
            raise ValueError("max_chunks must be positive")
        if not self.chunker_version:
            raise ValueError("chunker_version must not be empty")


@dataclass(frozen=True, slots=True)
class Chunk:
    """Chunk content and provenance ready for embedding and persistence."""

    chunk_index: int
    content: str
    page_start: int | None = None
    page_end: int | None = None
    heading_path: tuple[str, ...] = ()
    source_start: int | None = None
    source_end: int | None = None
    block_types: tuple[str, ...] = ()
    content_token_count: int = 0
    embedding_token_count: int = 0
    parser_version: str = ""
    chunker_version: str = ""
    content_hash: str = ""

    def __post_init__(self) -> None:
        if self.chunk_index < 0:
            raise ValueError("chunk_index must not be negative")
        if not self.content:
            raise ValueError("chunk content must not be empty")
        object.__setattr__(self, "heading_path", tuple(self.heading_path))
        object.__setattr__(self, "block_types", tuple(self.block_types))
        if not self.content_hash:
            object.__setattr__(self, "content_hash", content_hash(self.content))

    @property
    def index(self) -> int:
        """Short alias for integrations that use ``index`` for ordering."""

        return self.chunk_index


class ChunkingLimitError(ValueError):
    """Raised when the configured maximum chunk count would be exceeded."""


@dataclass(frozen=True, slots=True)
class _Segment:
    block: Block
    text: str
    local_start: int
    local_end: int

    @property
    def token_count(self) -> int:
        return approximate_token_count(self.text)


def content_hash(content: str) -> str:
    """Return the canonical SHA-256 identity of normalized chunk content."""

    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _trimmed_bounds(text: str, start: int, end: int) -> tuple[int, int]:
    segment = text[start:end]
    leading = len(segment) - len(segment.lstrip())
    trailing = len(segment.rstrip())
    return start + leading, start + trailing


def _make_segment(block: Block, local_start: int, local_end: int) -> _Segment:
    start, end = _trimmed_bounds(block.text, local_start, local_end)
    return _Segment(block, block.text[start:end], start, end)


def _safe_split_position(text: str, max_tokens: int) -> int:
    token_spans = list(_TOKEN_PATTERN.finditer(text))
    if len(token_spans) <= max_tokens:
        return len(text)
    token_end = token_spans[max_tokens - 1].end()
    for boundary_pattern in (
        _PARAGRAPH_BOUNDARY,
        _SENTENCE_BOUNDARY,
        _LINE_BOUNDARY,
        _WHITESPACE_BOUNDARY,
    ):
        positions = [
            match.start()
            for match in boundary_pattern.finditer(text)
            if 0 < match.start() <= token_end
        ]
        if positions:
            return max(positions)
    return token_end


def _split_block(block: Block, chunk_size: int) -> list[_Segment]:
    text = block.text
    if not text.strip():
        return []

    segments: list[_Segment] = []
    next_start = 0
    while next_start < len(text):
        next_start += len(text[next_start:]) - len(text[next_start:].lstrip())
        if next_start >= len(text):
            break
        remaining = text[next_start:]
        if approximate_token_count(remaining) <= chunk_size:
            segment = _make_segment(block, next_start, len(text))
            if segment.text:
                segments.append(segment)
            break

        split_position = _safe_split_position(remaining, chunk_size)
        split_end = next_start + split_position
        split_end = len(text[:split_end].rstrip())
        if split_end <= next_start:
            split_end = next_start + split_position
        segment = _make_segment(block, next_start, split_end)
        if not segment.text:
            raise ValueError("unable to split non-empty block at a token boundary")
        segments.append(segment)
        next_start = next_start + split_position
    return segments


def _segment_source_start(segment: _Segment) -> int | None:
    if segment.block.source_start is None:
        return None
    return segment.block.source_start + segment.local_start


def _segment_source_end(segment: _Segment) -> int | None:
    if segment.block.source_start is None:
        return None
    if (
        segment.local_end == len(segment.block.text)
        and segment.block.source_end is not None
    ):
        return segment.block.source_end
    return segment.block.source_start + segment.local_end


def _take_segment_tail(segment: _Segment, token_limit: int) -> _Segment | None:
    if token_limit <= 0:
        return None
    token_spans = list(_TOKEN_PATTERN.finditer(segment.text))
    if not token_spans:
        return None
    start_token = max(0, len(token_spans) - token_limit)
    local_start = segment.local_start + token_spans[start_token].start()
    return _Segment(
        segment.block,
        segment.text[token_spans[start_token].start() :],
        local_start,
        segment.local_end,
    )


def _overlap_segments(segments: Sequence[_Segment], token_limit: int) -> list[_Segment]:
    remaining = token_limit
    overlap: list[_Segment] = []
    for segment in reversed(segments):
        if remaining <= 0:
            break
        if segment.block.kind in {"heading", "table"}:
            continue
        if segment.token_count <= remaining:
            overlap.append(segment)
            remaining -= segment.token_count
            continue
        tail = _take_segment_tail(segment, remaining)
        if tail is not None:
            overlap.append(tail)
        break
    overlap.reverse()
    return overlap


def _joined_token_count(
    segments: Sequence[_Segment], token_counter: TokenCounter
) -> int:
    return token_counter("\n\n".join(segment.text for segment in segments))


def _build_chunk(
    chunk_index: int,
    segments: Sequence[_Segment],
    chunker_version: str,
    token_counter: TokenCounter,
) -> Chunk:
    content = "\n\n".join(segment.text for segment in segments)
    page_starts = [segment.block.page_start for segment in segments]
    page_ends = [segment.block.page_end for segment in segments]
    source_starts = [
        source_start
        for segment in segments
        if (source_start := _segment_source_start(segment)) is not None
    ]
    source_ends = [
        source_end
        for segment in segments
        if (source_end := _segment_source_end(segment)) is not None
    ]
    heading_path = next(
        (
            segment.block.heading_path
            for segment in segments
            if segment.block.heading_path
        ),
        (),
    )
    block_types = tuple(dict.fromkeys(segment.block.kind for segment in segments))
    parser_version = next(
        (
            segment.block.parser_version
            for segment in segments
            if segment.block.parser_version
        ),
        "parser-v1",
    )
    return Chunk(
        chunk_index=chunk_index,
        content=content,
        page_start=min(page for page in page_starts if page is not None)
        if any(page is not None for page in page_starts)
        else None,
        page_end=max(page for page in page_ends if page is not None)
        if any(page is not None for page in page_ends)
        else None,
        heading_path=heading_path,
        source_start=min(source_starts) if source_starts else None,
        source_end=max(source_ends) if source_ends else None,
        block_types=block_types,
        content_token_count=token_counter(content),
        parser_version=parser_version,
        chunker_version=chunker_version,
        content_hash=content_hash(content),
    )


def chunk_blocks(
    blocks: Sequence[Block],
    *,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
    max_chunks: int = 10_000,
    chunker_version: str = "chunker-v1",
    token_counter: TokenCounter = approximate_token_count,
) -> list[Chunk]:
    """Pack parser blocks into bounded, deterministic chunks."""

    config = ChunkingConfig(chunk_size, chunk_overlap, max_chunks, chunker_version)
    expanded = [
        segment
        for block in blocks
        for segment in _split_block(block, config.chunk_size)
    ]
    chunks: list[Chunk] = []
    current: list[_Segment] = []
    for segment in expanded:
        if not current:
            current.append(segment)
            continue
        if _joined_token_count((*current, segment), token_counter) <= config.chunk_size:
            current.append(segment)
            continue

        chunks.append(
            _build_chunk(len(chunks), current, config.chunker_version, token_counter)
        )
        if len(chunks) >= config.max_chunks and segment is not expanded[-1]:
            raise ChunkingLimitError("maximum chunk count exceeded")
        overlap_budget = min(
            config.chunk_overlap,
            config.chunk_size - token_counter(segment.text),
        )
        current = _overlap_segments(current, max(0, overlap_budget))
        current.append(segment)

    if current:
        chunks.append(
            _build_chunk(len(chunks), current, config.chunker_version, token_counter)
        )
    if len(chunks) > config.max_chunks:
        raise ChunkingLimitError("maximum chunk count exceeded")
    return chunks


class HybridChunker:
    """Reusable chunker facade for ingestion orchestration."""

    def __init__(
        self,
        config: ChunkingConfig | None = None,
        *,
        token_counter: TokenCounter = approximate_token_count,
    ) -> None:
        self.config = config or ChunkingConfig()
        self.token_counter = token_counter

    def chunk(self, blocks: Sequence[Block]) -> list[Chunk]:
        return chunk_blocks(
            blocks,
            chunk_size=self.config.chunk_size,
            chunk_overlap=self.config.chunk_overlap,
            max_chunks=self.config.max_chunks,
            chunker_version=self.config.chunker_version,
            token_counter=self.token_counter,
        )


chunk_document = chunk_blocks
