from __future__ import annotations

import io
import multiprocessing
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import PurePath

from talipot.core.errors import AppError
from talipot.services.normalization import normalize_heading_path, normalize_text

PARSER_VERSIONS = {
    "pdf": "pdf-v1",
    "docx": "docx-v1",
    "markdown": "markdown-v1",
    "html": "html-v1",
    "text": "text-v1",
}


class ParserError(AppError):
    """Sanitized, stable failure raised at the parser boundary."""


@dataclass(frozen=True, slots=True)
class ParserLimits:
    max_bytes: int = 25 * 1024 * 1024
    max_blocks: int = 10_000
    max_text_chars: int = 8_000_000
    max_pages: int = 10_000

    def __post_init__(self) -> None:
        if any(
            limit <= 0
            for limit in (self.max_bytes, self.max_blocks, self.max_text_chars)
        ):
            raise ValueError("Parser limits must be positive")
        if self.max_pages <= 0:
            raise ValueError("Parser page limit must be positive")


@dataclass(frozen=True, slots=True)
class Block:
    kind: str
    text: str
    page_start: int | None
    page_end: int | None
    heading_path: tuple[str, ...]
    source_start: int
    source_end: int
    parser_version: str
    block_types: tuple[str, ...]


def parse_document(
    content: bytes | bytearray | memoryview | str,
    *,
    media_type: str | None = None,
    filename: str | None = None,
    limits: ParserLimits | None = None,
) -> list[Block]:
    parser_limits = limits or ParserLimits()
    raw = _coerce_bytes(content, parser_limits)
    document_format = _detect_format(media_type, filename)
    if document_format is None:
        raise _parser_error(
            "unsupported_format", "The document format is not supported."
        )
    if document_format in {"markdown", "html", "text"}:
        try:
            decoded = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            raise _parser_error(
                "parser_malformed", "The document could not be parsed safely."
            ) from error
        if document_format == "text":
            return _plain_text_blocks(decoded, parser_limits)
    return _parse_with_docling(
        raw,
        document_format=document_format,
        filename=filename,
        limits=parser_limits,
    )


def parse_pdf(
    content: bytes | bytearray | memoryview,
    *,
    limits: ParserLimits | None = None,
) -> list[Block]:
    return parse_document(content, media_type="application/pdf", limits=limits)


def parse_docx(
    content: bytes | bytearray | memoryview,
    *,
    limits: ParserLimits | None = None,
) -> list[Block]:
    return parse_document(
        content,
        media_type=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        limits=limits,
    )


def parse_markdown(
    content: bytes | bytearray | memoryview | str,
    *,
    limits: ParserLimits | None = None,
) -> list[Block]:
    return parse_document(content, media_type="text/markdown", limits=limits)


def parse_html(
    content: bytes | bytearray | memoryview | str,
    *,
    limits: ParserLimits | None = None,
) -> list[Block]:
    return parse_document(content, media_type="text/html", limits=limits)


def parse_plain_text(
    content: bytes | bytearray | memoryview | str,
    *,
    limits: ParserLimits | None = None,
) -> list[Block]:
    parser_limits = limits or ParserLimits()
    raw = _coerce_bytes(content, parser_limits)
    try:
        source = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise _parser_error(
            "parser_malformed", "The document could not be parsed safely."
        ) from error
    return _plain_text_blocks(source, parser_limits)


def parse_document_bounded(
    content: bytes | bytearray | memoryview | str,
    *,
    media_type: str | None = None,
    filename: str | None = None,
    limits: ParserLimits | None = None,
    timeout_seconds: float = 120,
) -> list[Block]:
    """Run the parser in a killable child process with a hard time limit."""
    if timeout_seconds <= 0:
        raise ValueError("Parser timeout must be positive")
    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(
        target=_bounded_parser_process,
        args=(child, content, media_type, filename, limits),
        daemon=True,
    )
    process.start()
    child.close()
    try:
        if not parent.poll(timeout_seconds):
            process.terminate()
            process.join()
            raise _parser_error(
                "parser_timeout", "The document parser exceeded its time limit."
            )
        try:
            status, payload = parent.recv()
        except (EOFError, OSError) as error:
            raise _parser_error(
                "parser_malformed", "The document could not be parsed safely."
            ) from error
        process.join()
    finally:
        parent.close()
        if process.is_alive():
            process.terminate()
            process.join()

    if status == "ok":
        return payload
    raise _parser_error(payload[0], payload[1])


def _bounded_parser_process(
    connection,
    content: bytes | bytearray | memoryview | str,
    media_type: str | None,
    filename: str | None,
    limits: ParserLimits | None,
) -> None:
    try:
        connection.send(
            (
                "ok",
                parse_document(
                    content,
                    media_type=media_type,
                    filename=filename,
                    limits=limits,
                ),
            )
        )
    except ParserError as error:
        connection.send(("error", (error.code, error.message)))
    except Exception:
        connection.send(
            (
                "error",
                ("parser_malformed", "The document could not be parsed safely."),
            )
        )
    finally:
        connection.close()


def _plain_text_blocks(source: str, limits: ParserLimits) -> list[Block]:
    blocks: list[Block] = []
    for paragraph in re.finditer(r"\S.*?(?=\n\s*\n|$)", source, re.DOTALL):
        sentence_ranges = list(
            re.finditer(
                r"[^.!?\u3002\uFF01\uFF1F]+[.!?\u3002\uFF01\uFF1F]?(?=\s+|$)",
                paragraph.group(),
            )
        )
        ranges = sentence_ranges or [(0, len(paragraph.group()), paragraph.group())]
        for sentence in ranges:
            if isinstance(sentence, tuple):
                sentence_start, sentence_end, sentence_text = sentence
            else:
                sentence_start, sentence_end, sentence_text = (
                    sentence.start(),
                    sentence.end(),
                    sentence.group(),
                )
            normalized = normalize_text(sentence_text)
            if not normalized:
                continue
            leading = len(sentence_text) - len(sentence_text.lstrip())
            trailing = len(sentence_text) - len(sentence_text.rstrip())
            source_start = paragraph.start() + sentence_start + leading
            source_end = paragraph.start() + sentence_end - trailing
            blocks.append(
                Block(
                    kind="text",
                    text=normalized,
                    page_start=None,
                    page_end=None,
                    heading_path=(),
                    source_start=source_start,
                    source_end=source_end,
                    parser_version=PARSER_VERSIONS["text"],
                    block_types=("text",),
                )
            )
    return _finish(blocks, limits)


def _parse_with_docling(
    raw: bytes,
    *,
    document_format: str,
    filename: str | None,
    limits: ParserLimits,
) -> list[Block]:
    from docling_core.types.io import DocumentStream

    parser_version = PARSER_VERSIONS[document_format]
    suffix = {"markdown": ".md", "text": ".txt"}.get(
        document_format, f".{document_format}"
    )
    source_name = filename or f"document{suffix}"
    result = None
    try:
        result = _converter().convert(
            DocumentStream(name=source_name, stream=io.BytesIO(raw)),
            raises_on_error=True,
            max_num_pages=limits.max_pages,
            max_file_size=limits.max_bytes,
            max_zip_expanded_size=limits.max_text_chars,
        )
        blocks = _blocks_from_docling(result.document, parser_version)
        if document_format == "text":
            blocks = _split_plain_text_blocks(blocks)
        elif document_format == "markdown":
            blocks = _merge_list_blocks(blocks)
        return _finish(blocks, limits)
    except AppError:
        raise
    except Exception as error:
        raise _parser_error(
            "parser_malformed", "The document could not be parsed safely."
        ) from error
    finally:
        if result is not None and getattr(result, "input", None) is not None:
            result.input.release()


@lru_cache(maxsize=1)
def _converter():
    from docling.datamodel.base_models import InputFormat
    from docling.document_converter import DocumentConverter

    return DocumentConverter(
        allowed_formats=[
            InputFormat.PDF,
            InputFormat.DOCX,
            InputFormat.MD,
            InputFormat.HTML,
        ],
        show_progress=False,
    )


def _blocks_from_docling(document, parser_version: str) -> list[Block]:
    from docling_core.types.doc import DocItemLabel

    blocks: list[Block] = []
    headings: list[str] = []
    # Binary formats do not expose stable raw character positions; use the
    # normalized extracted character stream as their canonical source space.
    source_cursor = 0
    ignored_labels = {
        DocItemLabel.PAGE_HEADER,
        DocItemLabel.PAGE_FOOTER,
        DocItemLabel.PICTURE,
    }
    for item, _level in document.iterate_items():
        label = item.label
        if label in ignored_labels:
            continue
        text = _item_text(item, document, label)
        normalized = normalize_text(text, preserve_newlines=label == DocItemLabel.CODE)
        if not normalized:
            continue

        kind, heading_level = _kind_and_heading_level(label, item)
        if parser_version == PARSER_VERSIONS["text"] and kind == "paragraph":
            kind = "text"
        if heading_level is not None:
            headings = [*headings[: heading_level - 1], normalized]
            item_heading_path = tuple(headings)
        else:
            item_heading_path = normalize_heading_path(headings)
        page_start, page_end = _page_range(item)
        source_start = source_cursor
        source_end = source_start + len(normalized)
        blocks.append(
            Block(
                kind=kind,
                text=normalized,
                page_start=page_start,
                page_end=page_end,
                heading_path=item_heading_path,
                source_start=source_start,
                source_end=source_end,
                parser_version=parser_version,
                block_types=(kind,),
            )
        )
        source_cursor = source_end + 1
    return blocks


def _split_plain_text_blocks(blocks: list[Block]) -> list[Block]:
    split_blocks: list[Block] = []
    for block in blocks:
        ranges = list(
            re.finditer(
                r"[^.!?\u3002\uFF01\uFF1F]+[.!?\u3002\uFF01\uFF1F]?(?=\s+|$)",
                block.text,
            )
        )
        if not ranges:
            split_blocks.append(block)
            continue
        for match in ranges:
            text = normalize_text(match.group())
            if not text:
                continue
            start = block.source_start + match.start()
            split_blocks.append(
                Block(
                    kind=block.kind,
                    text=text,
                    page_start=block.page_start,
                    page_end=block.page_end,
                    heading_path=block.heading_path,
                    source_start=start,
                    source_end=start + len(text),
                    parser_version=block.parser_version,
                    block_types=block.block_types,
                )
            )
    return split_blocks


def _merge_list_blocks(blocks: list[Block]) -> list[Block]:
    merged: list[Block] = []
    for block in blocks:
        if merged and block.kind == "list" and merged[-1].kind == "list":
            previous = merged[-1]
            merged[-1] = Block(
                kind="list",
                text=f"{previous.text}\n- {block.text}",
                page_start=previous.page_start,
                page_end=block.page_end,
                heading_path=previous.heading_path,
                source_start=previous.source_start,
                source_end=block.source_end,
                parser_version=previous.parser_version,
                block_types=("list",),
            )
            continue
        if block.kind == "list":
            block = Block(
                kind="list",
                text=f"- {block.text}",
                page_start=block.page_start,
                page_end=block.page_end,
                heading_path=block.heading_path,
                source_start=block.source_start,
                source_end=block.source_end,
                parser_version=block.parser_version,
                block_types=block.block_types,
            )
        merged.append(block)
    return merged


def _item_text(item, document, label) -> str:
    from docling_core.types.doc import DocItemLabel

    if label == DocItemLabel.TABLE:
        return _canonical_table_text(item.export_to_markdown(document))
    return str(getattr(item, "text", ""))


def _kind_and_heading_level(label, item) -> tuple[str, int | None]:
    from docling_core.types.doc import DocItemLabel

    if label == DocItemLabel.TITLE:
        return "heading", 1
    if label == DocItemLabel.SECTION_HEADER:
        return "heading", max(1, int(getattr(item, "level", 1)))
    if label == DocItemLabel.TABLE:
        return "table", None
    if label == DocItemLabel.LIST_ITEM:
        return "list", None
    if label == DocItemLabel.CODE:
        return "code", None
    return "paragraph", None


def _page_range(item) -> tuple[int | None, int | None]:
    pages = [provenance.page_no for provenance in getattr(item, "prov", [])]
    return (min(pages), max(pages)) if pages else (None, None)


def _canonical_table_text(text: str) -> str:
    rows = []
    for line in text.splitlines():
        stripped = line.strip().strip("|").strip()
        if not stripped or set(stripped.replace("|", "").replace(":", "")) <= {"-"}:
            continue
        rows.append(" | ".join(cell.strip() for cell in stripped.split("|")))
    return "\n".join(rows)


def _coerce_bytes(
    content: bytes | bytearray | memoryview | str, limits: ParserLimits
) -> bytes:
    try:
        raw = content.encode("utf-8") if isinstance(content, str) else bytes(content)
    except (TypeError, ValueError, UnicodeError) as error:
        raise _parser_error(
            "parser_malformed", "The document could not be parsed safely."
        ) from error
    if len(raw) > limits.max_bytes:
        raise _parser_error(
            "parser_limit_exceeded", "The document exceeds the parser input limit."
        )
    return raw


def _detect_format(media_type: str | None, filename: str | None) -> str | None:
    media = (media_type or "").split(";", 1)[0].strip().lower()
    media_formats = {
        "application/pdf": "pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (
            "docx"
        ),
        "text/markdown": "markdown",
        "text/html": "html",
        "text/plain": "text",
    }
    if media in media_formats:
        return media_formats[media]
    return {
        ".pdf": "pdf",
        ".docx": "docx",
        ".md": "markdown",
        ".markdown": "markdown",
        ".html": "html",
        ".htm": "html",
        ".txt": "text",
    }.get(PurePath(filename or "").suffix.lower())


def _parser_error(code: str, message: str) -> ParserError:
    return ParserError(code, message, 422)


def _finish(blocks: list[Block], limits: ParserLimits) -> list[Block]:
    if len(blocks) > limits.max_blocks:
        raise _parser_error(
            "parser_limit_exceeded", "The document contains too many blocks."
        )
    if sum(len(block.text) for block in blocks) > limits.max_text_chars:
        raise _parser_error(
            "parser_limit_exceeded", "The document exceeds the parser text limit."
        )
    return blocks
