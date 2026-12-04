"""PDF text extraction with heading reconstruction and table preservation (PyMuPDF).

PDF has no notion of headings or paragraphs, only positioned glyphs. This module rebuilds the
structure the chunker needs:

* text is read page by page with font size and weight;
* the dominant font size is taken as body text; noticeably larger lines, or short bold lines
  standing alone, become headings whose level follows their size;
* lines repeated at the top or bottom of more than half of the pages (running headers,
  footers, page numbers) are dropped;
* detected tables become Markdown table blocks, and their cell text is removed from the body
  so it is not indexed twice.

LangChain's ``PyMuPDFLoader`` only returns plain page text, which loses font sizes and table
geometry, so PyMuPDF is used directly and pages are exposed as LangChain documents later on.
"""

import logging
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

import pymupdf

from app.services.knowledge.blocks import Block, table_block_from_markdown_lines
from app.services.knowledge.visual_detection import DetectionOptions, PageVisualReport, detect_page

logger = logging.getLogger(__name__)

_BOLD_FLAG = 1 << 4
# [Running Headers] Share of the page height scanned for repeated headers and footers
_MARGIN_RATIO = 0.1
_HEADING_SIZE_RATIO = 1.15
_MAX_HEADING_CHARS = 150
_MAX_BOLD_HEADING_CHARS = 80
_MAX_HEADING_LEVELS = 6
# [Chart Grids] Below this share of filled cells a detected "table" is a chart or layout grid
_MIN_TABLE_FILL_RATIO = 0.5
_DIGITS_RE = re.compile(r"\d+")
_LETTER_RE = re.compile(r"[^\W\d_]", re.UNICODE)


@dataclass
class _Line:
    """A visual text line with the typography needed to spot headings."""

    text: str
    size: float
    bold: bool
    bbox: tuple[float, float, float, float]
    page: int
    block_index: int
    alone_in_block: bool


@dataclass
class PdfPageText:
    """Plain text statistics of one page, reused by visual-page detection.

    Attributes:
        page (int): 1-based page number.
        char_count (int): Number of extractable non-space characters.
        text (str): Extracted page text.
        visual (PageVisualReport): Visual-page signals measured on this page.
    """

    page: int
    char_count: int
    text: str
    visual: PageVisualReport


def _normalize_for_repetition(text: str) -> str:
    """Normalizes a line so the same header with different page numbers compares equal.

    Args:
        text (str): Raw line text.

    Returns:
        str: Lower-cased text with digit runs replaced by ``#``.
    """
    return _DIGITS_RE.sub("#", " ".join(text.lower().split()))


def _read_lines(page: pymupdf.Page, page_number: int) -> list[_Line]:
    """Reads the text lines of a page with their dominant font size and weight.

    Args:
        page (pymupdf.Page): PyMuPDF page.
        page_number (int): 1-based page number.

    Returns:
        list[_Line]: Lines in reading order.
    """
    lines: list[_Line] = []
    content = page.get_text("dict", sort=True)
    for block_index, block in enumerate(content.get("blocks", [])):
        if block.get("type") != 0:
            continue
        block_lines = block.get("lines", [])
        for line in block_lines:
            spans = [span for span in line.get("spans", []) if span.get("text", "").strip()]
            if not spans:
                continue
            text = " ".join("".join(span["text"] for span in spans).split())
            size = max(float(span.get("size", 0.0)) for span in spans)
            bold = all(
                (int(span.get("flags", 0)) & _BOLD_FLAG)
                or "bold" in str(span.get("font", "")).lower()
                for span in spans
            )
            lines.append(
                _Line(
                    text=text,
                    size=round(size, 1),
                    bold=bool(bold),
                    bbox=tuple(line.get("bbox", (0, 0, 0, 0))),
                    page=page_number,
                    block_index=block_index,
                    alone_in_block=len(block_lines) == 1,
                )
            )
    return lines


def _find_repeated_margin_lines(
    pages_lines: list[list[_Line]], page_heights: list[float], body_size: float
) -> set[str]:
    """Finds header/footer lines repeated on more than half of the pages.

    Args:
        pages_lines (list[list[_Line]]): Lines of every page.
        page_heights (list[float]): Height of every page, aligned with ``pages_lines``.
        body_size (float): Body text font size.

    Returns:
        set[str]: Normalized texts to drop.
    """
    page_count = len(pages_lines)
    # [Single Page] Repetition is meaningless on one page; from two pages on, a small line in
    # the margin of more than half of the pages is a running header or footer
    if page_count < 2:
        return set()
    counter: Counter[str] = Counter()
    for lines, height in zip(pages_lines, page_heights, strict=True):
        seen: set[str] = set()
        for line in lines:
            # [Titles Are Content] Running headers are small; a large line near the top is a title
            if line.size > body_size:
                continue
            top, bottom = line.bbox[1], line.bbox[3]
            if top <= height * _MARGIN_RATIO or bottom >= height * (1 - _MARGIN_RATIO):
                seen.add(_normalize_for_repetition(line.text))
        counter.update(seen)
    return {text for text, count in counter.items() if count > page_count / 2}


def _body_font_size(pages_lines: list[list[_Line]]) -> float:
    """Returns the font size carrying the most characters, taken as body text.

    Args:
        pages_lines (list[list[_Line]]): Lines of every page.

    Returns:
        float: Body font size, or 0.0 when the document has no text.
    """
    weights: Counter[float] = Counter()
    for lines in pages_lines:
        for line in lines:
            weights[line.size] += len(line.text)
    return weights.most_common(1)[0][0] if weights else 0.0


def _heading_levels(pages_lines: list[list[_Line]], body_size: float) -> dict[float, int]:
    """Maps heading font sizes to heading levels, largest first.

    Args:
        pages_lines (list[list[_Line]]): Lines of every page.
        body_size (float): Body text font size.

    Returns:
        dict[float, int]: Font size to heading level (1 = top level).
    """
    sizes = sorted(
        {
            line.size
            for lines in pages_lines
            for line in lines
            if line.size >= body_size * _HEADING_SIZE_RATIO
            and len(line.text) <= _MAX_HEADING_CHARS
            and _LETTER_RE.search(line.text)
        },
        reverse=True,
    )
    return {size: min(index + 1, _MAX_HEADING_LEVELS - 1) for index, size in enumerate(sizes)}


def _heading_level(line: _Line, body_size: float, levels: dict[float, int]) -> int:
    """Decides whether a line is a heading and returns its level.

    Args:
        line (_Line): Candidate line.
        body_size (float): Body text font size.
        levels (dict[float, int]): Heading levels by font size.

    Returns:
        int: Heading level, or 0 for body text.
    """
    if not _LETTER_RE.search(line.text):
        return 0
    if line.size in levels:
        return levels[line.size]
    # [Bold Headings] Short bold lines standing alone are headings at the body font size
    if (
        line.bold
        and line.alone_in_block
        and len(line.text) <= _MAX_BOLD_HEADING_CHARS
        and not line.text.endswith((".", ",", ";"))
    ):
        return min(len(levels) + 1, _MAX_HEADING_LEVELS)
    return 0


def _inside(bbox: tuple[float, float, float, float], area: tuple[float, ...]) -> bool:
    """Checks whether the centre of a line falls inside a rectangle.

    Args:
        bbox (tuple[float, float, float, float]): Line bounding box.
        area (tuple[float, ...]): Rectangle ``(x0, y0, x1, y1)``.

    Returns:
        bool: True when the line centre is inside the rectangle.
    """
    cx = (bbox[0] + bbox[2]) / 2
    cy = (bbox[1] + bbox[3]) / 2
    return area[0] <= cx <= area[2] and area[1] <= cy <= area[3]


def _cell_fill_ratio(table: Any) -> float:
    """Returns the share of non-empty cells of a detected table.

    Args:
        table (Any): PyMuPDF table.

    Returns:
        float: Ratio in ``[0, 1]``; 0.0 when the table has no cells.
    """
    cells = [cell for row in table.extract() for cell in row]
    if not cells:
        return 0.0
    return sum(1 for cell in cells if cell and str(cell).strip()) / len(cells)


def _find_tables(
    page: pymupdf.Page, page_number: int
) -> tuple[list[tuple[tuple[float, ...], Block]], int]:
    """Detects tables of at least two rows and two columns and converts dense ones to Markdown.

    Chart grids are often detected as tables whose cells are mostly empty. Such grids still
    count as a visual signal, but they are not added to the text as a Markdown table, which
    would only be noise.

    Args:
        page (pymupdf.Page): PyMuPDF page.
        page_number (int): 1-based page number.

    Returns:
        tuple[list[tuple[tuple[float, ...], Block]], int]: Dense table rectangles with their
        blocks, and the number of 2x2-or-larger grids found (dense or not).
    """
    try:
        finder = page.find_tables()
    except Exception as exc:
        # [Resilience] Table detection is best effort; the text is still indexed as paragraphs
        logger.warning("[Knowledge] Table detection failed on page %s: %s", page_number, exc)
        return [], 0
    found: list[tuple[tuple[float, ...], Block]] = []
    grids = 0
    for table in finder.tables:
        if table.row_count < 2 or table.col_count < 2:
            continue
        grids += 1
        if _cell_fill_ratio(table) < _MIN_TABLE_FILL_RATIO:
            continue
        markdown = table.to_markdown(clean=False).strip()
        lines = [line for line in markdown.splitlines() if line.strip().startswith("|")]
        if len(lines) < 3:
            continue
        found.append((tuple(table.bbox), table_block_from_markdown_lines(lines, page=page_number)))
    return found, grids


def _join_paragraph(lines: list[str]) -> str:
    """Joins wrapped lines into one paragraph, repairing hyphenated line breaks.

    Args:
        lines (list[str]): Consecutive body lines of one text block.

    Returns:
        str: Paragraph text.
    """
    text = ""
    for line in lines:
        if text.endswith("-") and line[:1].islower():
            text = text[:-1] + line
        else:
            text = f"{text} {line}" if text else line
    return text


class _PageAssembler:
    """Groups the lines of one page into heading, paragraph and table blocks."""

    def __init__(self, body_size: float, levels: dict[float, int]) -> None:
        """Initializes an empty page.

        Args:
            body_size (float): Body text font size.
            levels (dict[float, int]): Heading levels by font size.
        """
        self._body_size = body_size
        self._levels = levels
        # [Reading Order] Items are (top y, order, block) so tables can be slotted by position
        self._items: list[tuple[float, int, Block]] = []
        self._paragraph: list[_Line] = []
        self._heading: list[_Line] = []

    def _emit(self, top: float, block: Block) -> None:
        """Appends a block in reading order.

        Args:
            top (float): Top coordinate of the block.
            block (Block): Block to append.
        """
        self._items.append((top, len(self._items), block))

    def _close_paragraph(self) -> None:
        """Emits the paragraph being accumulated, if any."""
        if self._paragraph:
            first = self._paragraph[0]
            text = _join_paragraph([line.text for line in self._paragraph])
            self._emit(first.bbox[1], Block(kind="text", text=text, page=first.page))
        self._paragraph = []

    def _close_heading(self) -> None:
        """Emits the heading being accumulated, joining multi-line titles."""
        if self._heading:
            first = self._heading[0]
            level = _heading_level(first, self._body_size, self._levels)
            text = " ".join(part.text for part in self._heading)
            self._emit(
                first.bbox[1], Block(kind="heading", text=text, level=level, page=first.page)
            )
        self._heading = []

    def add_line(self, line: _Line) -> None:
        """Adds one kept line, starting a new block when its kind or source block changes.

        Args:
            line (_Line): Line in reading order.
        """
        level = _heading_level(line, self._body_size, self._levels)
        if level:
            self._close_paragraph()
            previous = self._heading[-1] if self._heading else None
            if previous and (
                previous.block_index != line.block_index
                or _heading_level(previous, self._body_size, self._levels) != level
            ):
                self._close_heading()
            self._heading.append(line)
            return
        self._close_heading()
        if self._paragraph and self._paragraph[-1].block_index != line.block_index:
            self._close_paragraph()
        self._paragraph.append(line)

    def finish(self, tables: list[tuple[tuple[float, ...], Block]]) -> list[Block]:
        """Closes pending blocks and slots the page tables at their position.

        Args:
            tables (list[tuple[tuple[float, ...], Block]]): Table rectangles with blocks.

        Returns:
            list[Block]: Page blocks in reading order.
        """
        self._close_heading()
        self._close_paragraph()
        items = list(self._items)
        for area, table_block in sorted(tables, key=lambda entry: entry[0][1]):
            # [Multi-Column Safety] Keep PyMuPDF's reading order for text and slot each table
            # before the first item that starts below it, instead of re-sorting everything by y
            top = float(area[1])
            position = next((i for i, item in enumerate(items) if item[0] >= top), len(items))
            items.insert(position, (top, -1, table_block))
        return [block for _, _, block in items]


def extract_pdf(
    raw_bytes: bytes, detection: DetectionOptions | None = None
) -> tuple[list[Block], list[PdfPageText]]:
    """Extracts structural blocks, per-page text and visual-page signals from a PDF.

    Args:
        raw_bytes (bytes): Raw PDF file content.
        detection (DetectionOptions | None): Visual-page thresholds; defaults when None.

    Returns:
        tuple[list[Block], list[PdfPageText]]: Ordered blocks and per-page text statistics.

    Raises:
        ValueError: If the PDF cannot be opened or is encrypted.
    """
    try:
        document = pymupdf.open(stream=raw_bytes, filetype="pdf")
    except Exception as exc:
        raise ValueError("The file is not a readable PDF.") from exc
    if document.needs_pass:
        raise ValueError("The PDF is password-protected and cannot be indexed.")

    pages_lines: list[list[_Line]] = []
    page_heights: list[float] = []
    page_tables: list[list[tuple[tuple[float, ...], Block]]] = []
    page_texts: list[PdfPageText] = []
    with document:
        for index in range(document.page_count):
            page = document[index]
            page_number = index + 1
            pages_lines.append(_read_lines(page, page_number))
            page_heights.append(float(page.rect.height))
            tables, grid_count = _find_tables(page, page_number)
            page_tables.append(tables)
            raw_text = page.get_text("text")
            char_count = len("".join(raw_text.split()))
            page_texts.append(
                PdfPageText(
                    page=page_number,
                    char_count=char_count,
                    text=raw_text.strip(),
                    visual=detect_page(
                        page, page_number, char_count, grid_count, detection or DetectionOptions()
                    ),
                )
            )

    body_size = _body_font_size(pages_lines)
    noise = _find_repeated_margin_lines(pages_lines, page_heights, body_size)
    levels = _heading_levels(pages_lines, body_size)

    blocks: list[Block] = []
    for lines, tables in zip(pages_lines, page_tables, strict=True):
        assembler = _PageAssembler(body_size, levels)
        for line in lines:
            if line.size <= body_size and _normalize_for_repetition(line.text) in noise:
                continue
            if any(_inside(line.bbox, area) for area, _ in tables):
                continue
            assembler.add_line(line)
        blocks.extend(assembler.finish(tables))

    return blocks, page_texts
