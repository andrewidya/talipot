from io import BytesIO

import pytest
from docx import Document as DocxDocument

from talipot.core.errors import AppError
from talipot.services.parsers import (
    Block,
    ParserLimits,
    parse_document,
    parse_document_bounded,
    parse_docx,
    parse_html,
    parse_markdown,
    parse_pdf,
    parse_plain_text,
)


def test_plain_text_is_normalized_into_ordered_sentence_blocks() -> None:
    blocks = parse_plain_text("First  sentence.\nSecond sentence.\n\nThird.")

    assert [block.text for block in blocks] == [
        "First sentence.",
        "Second sentence.",
        "Third.",
    ]
    assert all(block.kind == "text" for block in blocks)
    assert blocks[0].source_start == 0
    assert blocks[0].source_end > blocks[0].source_start
    assert blocks[1].source_start > blocks[0].source_start


def test_plain_text_offsets_reference_original_source_ranges() -> None:
    source = "First  sentence.\nSecond sentence."

    blocks = parse_plain_text(source)

    assert source[blocks[0].source_start : blocks[0].source_end] == "First  sentence."
    assert source[blocks[1].source_start : blocks[1].source_end] == "Second sentence."


def test_bounded_parser_returns_sanitized_timeout() -> None:
    with pytest.raises(AppError) as raised:
        parse_document_bounded(
            "content",
            media_type="text/markdown",
            timeout_seconds=0.001,
        )

    assert raised.value.code == "parser_timeout"
    assert raised.value.message == "The document parser exceeded its time limit."


def test_markdown_preserves_structure_and_heading_paths() -> None:
    source = (
        "# Guide\n\nIntro.\n\n- One\n- Two\n\n```py\nprint('x')\n```\n\n"
        "| A | B |\n| --- | --- |\n| 1 | 2 |"
    )

    blocks = parse_markdown(source)

    assert [block.kind for block in blocks] == [
        "heading",
        "paragraph",
        "list",
        "code",
        "table",
    ]
    assert blocks[1].heading_path == ("Guide",)
    assert blocks[2].text == "- One\n- Two"
    assert blocks[3].text == "print('x')"
    assert all(block.parser_version == "markdown-v1" for block in blocks)
    _assert_provenance(blocks)


def test_html_preserves_headings_lists_tables_and_code() -> None:
    source = (
        "<h1>Guide</h1><p>Hello &amp; world.</p><ul><li>One</li><li>Two</li></ul>"
        "<pre>x\ny</pre><table><tr><th>A</th><th>B</th></tr></table>"
    )

    blocks = parse_html(source)

    assert [block.kind for block in blocks] == [
        "heading",
        "paragraph",
        "list",
        "list",
        "code",
        "table",
    ]
    assert blocks[1].text == "Hello & world."
    assert blocks[2].heading_path == ("Guide",)
    assert blocks[4].text == "x\ny"
    assert blocks[5].text == "A | B"
    _assert_provenance(blocks)


def test_docx_preserves_heading_list_and_table_order() -> None:
    document = DocxDocument()
    document.add_heading("Title", level=1)
    document.add_paragraph("Body")
    document.add_paragraph("Item", style="List Bullet")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "A"
    table.cell(0, 1).text = "B"
    source = BytesIO()
    document.save(source)

    blocks = parse_docx(source.getvalue())

    assert [block.kind for block in blocks] == ["heading", "paragraph", "list", "table"]
    assert blocks[1].heading_path == ("Title",)
    assert blocks[3].text == "A | B"
    assert blocks[3].source_start >= blocks[2].source_end
    _assert_provenance(blocks)


def test_pdf_preserves_page_ranges() -> None:
    blocks = parse_pdf(_pdf_fixture(["First page", "Second page"]))

    assert [block.text for block in blocks] == ["First page Second page"]
    assert [(block.page_start, block.page_end) for block in blocks] == [(1, 2)]
    _assert_provenance(blocks)


def test_dispatch_uses_filename_and_is_deterministic() -> None:
    source = "# Title\n\nText"

    first = parse_document(source, filename="guide.md")
    second = parse_document(source, filename="guide.md")

    assert first == second
    assert all(isinstance(block, Block) for block in first)


@pytest.mark.parametrize(
    "parser, content",
    [
        (parse_pdf, b"not a pdf"),
        (parse_docx, b"not a docx"),
        (parse_html, b"\xff"),
        (parse_plain_text, b"\xff"),
    ],
)
def test_malformed_input_has_stable_sanitized_error(parser, content) -> None:
    with pytest.raises(AppError) as raised:
        parser(content)

    assert raised.value.code == "parser_malformed"
    assert raised.value.message == "The document could not be parsed safely."
    assert "pdf" not in raised.value.message.lower()


def test_parser_limits_bound_input_and_blocks() -> None:
    with pytest.raises(AppError, match="input limit") as input_error:
        parse_plain_text(b"12345", limits=ParserLimits(max_bytes=4))
    assert input_error.value.code == "parser_limit_exceeded"

    with pytest.raises(AppError, match="too many blocks") as block_error:
        parse_plain_text("One.\n\nTwo.", limits=ParserLimits(max_blocks=1))
    assert block_error.value.code == "parser_limit_exceeded"


def _pdf_fixture(pages: list[str]) -> bytes:
    page_references = " ".join(f"{3 + index * 2} 0 R" for index in range(len(pages)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{page_references}] /Count {len(pages)} >>".encode(),
    ]
    for index, text in enumerate(pages):
        page_number = 3 + index * 2
        content_number = page_number + 1
        stream = f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET".encode()
        font_reference = 2 + len(pages) * 2
        page = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_reference} 0 R >> >> "
            f"/Contents {content_number} 0 R >>"
        ).encode()
        objects.extend(
            [
                page,
                b"<< /Length "
                + str(len(stream)).encode()
                + b" >>\nstream\n"
                + stream
                + b"\nendstream",
            ]
        )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    output.extend(
        "".join(f"{offset:010d} 00000 n \n" for offset in offsets[1:]).encode()
    )
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF"
        ).encode()
    )
    return bytes(output)


def _assert_provenance(blocks: list[Block]) -> None:
    assert all(block.source_start >= 0 for block in blocks)
    assert all(block.source_end >= block.source_start for block in blocks)
    assert all(block.block_types for block in blocks)
    assert all(block.parser_version for block in blocks)
