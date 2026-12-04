"""Regression tests for knowledge document parsing and chunking (Markdown, ODT, PDF)."""

import io

import pymupdf
import pytest
from odf.opendocument import OpenDocumentText
from odf.style import Style
from odf.table import Table, TableCell, TableColumn, TableRow
from odf.text import H, List, ListItem, Note, NoteBody, NoteCitation, P

from app.services.knowledge.chunker import ChunkingOptions, chunk_blocks
from app.services.knowledge.markdown_parser import parse_markdown
from app.services.knowledge.odt_converter import odt_to_markdown
from app.services.knowledge.pdf_extractor import extract_pdf

OPTIONS = ChunkingOptions(chunk_tokens=800, overlap_tokens=100, min_section_tokens=50)


def _chunks(markdown: str, options: ChunkingOptions = OPTIONS) -> list[str]:
    """Parses and chunks Markdown, returning chunk texts.

    Args:
        markdown (str): Markdown source.
        options (ChunkingOptions): Chunking options.

    Returns:
        list[str]: Chunk texts.
    """
    blocks, _ = parse_markdown(markdown)
    return [chunk.text for chunk in chunk_blocks(blocks, "guide.md", options)]


def test_markdown_chunks_start_with_heading_path() -> None:
    """Each Markdown chunk starts with the file name and the full heading breadcrumb."""
    markdown = (
        "# Installation guide\n\n"
        + ("Intro paragraph with enough words to stand alone as its own section. " * 8)
        + "\n\n## Prerequisites\n\n### Linux\n\n"
        + ("Install the system packages before running the installer. " * 8)
    )
    chunks = _chunks(markdown)
    assert chunks[0].startswith("File: guide.md\nSection: Installation guide\n")
    assert chunks[-1].startswith(
        "File: guide.md\nSection: Installation guide > Prerequisites > Linux\n"
    )


def test_markdown_hash_in_code_block_is_not_a_heading_and_code_is_never_cut() -> None:
    """A ``#`` comment inside fenced code is not a heading, and the fence stays whole."""
    code_lines = "\n".join(f"# step {i}\necho running step {i}" for i in range(40))
    markdown = f"# Deploy\n\nRun the script below.\n\n```bash\n{code_lines}\n```\n"
    small = ChunkingOptions(chunk_tokens=300, overlap_tokens=20, min_section_tokens=10)
    chunks = _chunks(markdown, small)
    assert all("Section: Deploy" in chunk for chunk in chunks)
    assert not any("step 3" in chunk.split("\n")[1] for chunk in chunks)
    code_chunks = [chunk for chunk in chunks if "```bash" in chunk]
    assert len(code_chunks) == 1
    assert code_chunks[0].rstrip().endswith("```")
    assert "# step 39" in code_chunks[0]


def test_markdown_long_table_repeats_header_in_each_chunk() -> None:
    """A table too long for one chunk is split by rows, each part keeping the header."""
    rows = "\n".join(f"| client {i} | {i * 100} | region {i % 4} |" for i in range(200))
    markdown = f"# Sales\n\n| Client | Amount | Region |\n| --- | --- | --- |\n{rows}\n"
    chunks = _chunks(markdown, ChunkingOptions(chunk_tokens=400, overlap_tokens=0))
    table_chunks = [chunk for chunk in chunks if "| client" in chunk]
    assert len(table_chunks) > 1
    for chunk in table_chunks:
        assert "| Client | Amount | Region |" in chunk


def test_markdown_tiny_sibling_sections_are_merged_keeping_both_titles() -> None:
    """A heading followed by one line is merged with its next sibling."""
    markdown = "# Guide\n\n## Linux\n\nUse apt.\n\n## Windows\n\nUse the installer.\n"
    chunks = _chunks(markdown)
    assert len(chunks) == 1
    assert "Section: Guide > Linux" in chunks[0]
    assert "## Windows" in chunks[0]


def test_markdown_front_matter_and_image_alt_text() -> None:
    """Front matter is read as metadata and images keep only their alternative text."""
    blocks, metadata = parse_markdown(
        "---\ntitle: Handbook\ntags: [hr]\n---\n# Leave\n\n![Approval flow](flow.png)\n"
    )
    assert metadata == {"title": "Handbook", "tags": ["hr"]}
    assert any(block.text == "Image: Approval flow" for block in blocks)


def _odt_bytes() -> bytes:
    """Builds an ODT document with headings, a paragraph, a list, a table and a footnote.

    Returns:
        bytes: ODT file content.
    """
    document = OpenDocumentText()
    document.automaticstyles.addElement(Style(name="T", family="table"))
    document.text.addElement(H(outlinelevel=1, text="Leave policy"))
    paragraph = P(text="Employees accrue leave every month.")
    note = Note(noteclass="footnote", id="n1")
    note.addElement(NoteCitation(text="1"))
    body = NoteBody()
    body.addElement(P(text="Part-time staff accrue pro rata."))
    note.addElement(body)
    paragraph.addElement(note)
    document.text.addElement(paragraph)
    document.text.addElement(H(outlinelevel=2, text="Requests"))
    items = List()
    for label in ("Ask your manager", "Record it in the HR tool"):
        item = ListItem()
        item.addElement(P(text=label))
        items.addElement(item)
    document.text.addElement(items)
    table = Table(name="Quota", stylename="T")
    table.addElement(TableColumn(numbercolumnsrepeated=2))
    for row_values in (("Seniority", "Days"), ("0-5 years", "25"), ("5+ years", "28")):
        row = TableRow()
        for value in row_values:
            cell = TableCell()
            cell.addElement(P(text=value))
            row.addElement(cell)
        table.addElement(row)
    document.text.addElement(table)
    buffer = io.BytesIO()
    document.write(buffer)
    return buffer.getvalue()


def test_odt_produces_the_same_chunks_as_its_markdown_equivalent() -> None:
    """An ODT and its Markdown equivalent yield identical chunks."""
    markdown = (
        "# Leave policy\n\nEmployees accrue leave every month.\n\n"
        "Note: Part-time staff accrue pro rata.\n\n## Requests\n\n"
        "- Ask your manager\n- Record it in the HR tool\n\n"
        "| Seniority | Days |\n| --- | --- |\n| 0-5 years | 25 |\n| 5+ years | 28 |\n"
    )
    assert _chunks(odt_to_markdown(_odt_bytes())) == _chunks(markdown)


def _pdf_with_structure() -> bytes:
    """Builds a three-page PDF with titles, running header/footer and a ruled table.

    Returns:
        bytes: PDF file content.
    """
    document = pymupdf.open()
    for page_index in range(3):
        page = document.new_page()
        page.insert_text((72, 40), "ACME Corp - Annual report", fontsize=9)
        page.insert_text((72, 810), f"Page {page_index + 1}", fontsize=9)
        page.insert_text((72, 110), f"Chapter {page_index + 1}: Sales", fontsize=20)
        y = 150
        for line in range(5):
            page.insert_text(
                (72, y), f"Quarter {line} sales grew steadily in the region.", fontsize=11
            )
            y += 15
        if page_index == 1:
            x0, y0, width, height = 72, y + 20, 120, 20
            values = [["Region", "Q1", "Q2"], ["North", "120", "140"], ["South", "90", "110"]]
            for r in range(4):
                page.draw_line((x0, y0 + r * height), (x0 + 3 * width, y0 + r * height))
            for c in range(4):
                page.draw_line((x0 + c * width, y0), (x0 + c * width, y0 + 3 * height))
            for r, row in enumerate(values):
                for c, value in enumerate(row):
                    page.insert_text((x0 + c * width + 5, y0 + r * height + 14), value, fontsize=10)
    return bytes(document.tobytes())


def test_pdf_rebuilds_headings_drops_running_headers_and_keeps_tables() -> None:
    """Large lines become headings, repeated margins vanish, tables stay whole in Markdown."""
    blocks, pages = extract_pdf(_pdf_with_structure())
    assert len(pages) == 3
    headings = [block.text for block in blocks if block.kind == "heading"]
    assert headings == ["Chapter 1: Sales", "Chapter 2: Sales", "Chapter 3: Sales"]
    all_text = " ".join(block.text for block in blocks)
    assert "ACME Corp" not in all_text
    tables = [block for block in blocks if block.kind == "table"]
    assert len(tables) == 1 and tables[0].page == 2
    assert "North" in tables[0].text and "| ---" in tables[0].text.replace("|---", "| ---")
    chunks = chunk_blocks(blocks, "report.pdf", OPTIONS)
    assert chunks[1].text.startswith("File: report.pdf\nSection: Chapter 2: Sales\nPage: 2")


def test_pdf_rejects_non_pdf_bytes() -> None:
    """Invalid bytes raise a readable error."""
    with pytest.raises(ValueError, match="not a readable PDF"):
        extract_pdf(b"not a pdf")


def test_short_preamble_before_first_heading_does_not_become_a_lone_chunk() -> None:
    """A short line before the first heading joins the first section instead of standing alone."""
    chunks = _chunks("ACME internal handbook\n\n# Refunds\n\n" + "Refunds take 14 days. " * 10)
    assert len(chunks) == 1
    assert chunks[0].startswith("File: guide.md\nSection: Refunds\n")
    assert "ACME internal handbook" in chunks[0]
