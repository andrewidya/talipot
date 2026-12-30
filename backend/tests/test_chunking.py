from talipot.services.chunking import (
    Block,
    ChunkingLimitError,
    approximate_token_count,
    chunk_blocks,
    content_hash,
)


def test_packs_structure_and_preserves_provenance() -> None:
    blocks = [
        Block(
            "heading",
            "Introduction",
            heading_path=("Introduction",),
            source_start=0,
            source_end=12,
            parser_version="markdown-v1",
        ),
        Block(
            "paragraph",
            "A short paragraph.",
            page_start=1,
            page_end=1,
            heading_path=("Introduction",),
            source_start=13,
            source_end=32,
            parser_version="markdown-v1",
        ),
        Block(
            "list",
            "- first\n- second",
            page_start=1,
            page_end=1,
            heading_path=("Introduction",),
            source_start=33,
            source_end=50,
            parser_version="markdown-v1",
        ),
    ]

    chunks = chunk_blocks(blocks, chunk_size=20, chunk_overlap=0)

    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.content == "Introduction\n\nA short paragraph.\n\n- first\n- second"
    assert chunk.page_start == 1
    assert chunk.page_end == 1
    assert chunk.heading_path == ("Introduction",)
    assert chunk.source_start == 0
    assert chunk.source_end == 50
    assert chunk.block_types == ("heading", "paragraph", "list")
    assert chunk.parser_version == "markdown-v1"
    assert chunk.content_hash == content_hash(chunk.content)


def test_tables_and_code_do_not_get_whole_block_overlap() -> None:
    blocks = [
        Block(
            "paragraph", "context words before the table", source_start=0, source_end=31
        ),
        Block("table", "row one\nrow two\nrow three", source_start=32, source_end=57),
        Block("code", "print('one')\nprint('two')", source_start=58, source_end=84),
    ]

    chunks = chunk_blocks(blocks, chunk_size=7, chunk_overlap=2)

    assert all(chunk.content_token_count <= 7 for chunk in chunks)
    assert any("row one" in chunk.content for chunk in chunks)
    assert all(chunk.content.count("row one") <= 1 for chunk in chunks)
    assert any("print('one')" in chunk.content for chunk in chunks)


def test_oversized_block_splits_at_token_safe_boundaries() -> None:
    block = Block(
        "paragraph",
        "One sentence has words. Another sentence has more words. Final words.",
        source_start=10,
        source_end=80,
    )

    chunks = chunk_blocks([block], chunk_size=5, chunk_overlap=0)

    assert len(chunks) > 1
    assert all(chunk.content_token_count <= 5 for chunk in chunks)
    assert "  " not in "".join(chunk.content for chunk in chunks)
    assert chunks[0].source_start == 10
    assert chunks[-1].source_end == 80


def test_unicode_hashes_and_repeated_runs_are_stable() -> None:
    blocks = [
        Block(
            "text",
            "Café 東京 שלום 👋 — deterministic text.",
            page_start=2,
            page_end=3,
            source_start=4,
            source_end=40,
            parser_version="plain-v1",
        )
    ]

    first = chunk_blocks(blocks, chunk_size=8, chunk_overlap=2)
    second = chunk_blocks(blocks, chunk_size=8, chunk_overlap=2)

    assert first == second
    assert first[0].content_token_count == approximate_token_count(first[0].content)
    assert all(len(chunk.content_hash) == 64 for chunk in first)


def test_empty_input_and_page_boundaries() -> None:
    assert chunk_blocks([]) == []
    chunks = chunk_blocks(
        [
            Block("paragraph", "page one", page_start=1, page_end=1),
            Block("paragraph", "page two", page_start=2, page_end=2),
        ],
        chunk_size=2,
        chunk_overlap=0,
    )

    assert [(chunk.page_start, chunk.page_end) for chunk in chunks] == [(1, 1), (2, 2)]


def test_max_chunks_is_enforced() -> None:
    blocks = [Block("paragraph", f"word {index}") for index in range(4)]

    try:
        chunk_blocks(blocks, chunk_size=1, chunk_overlap=0, max_chunks=2)
    except ChunkingLimitError as error:
        assert "maximum chunk count" in str(error)
    else:
        raise AssertionError("expected ChunkingLimitError")
