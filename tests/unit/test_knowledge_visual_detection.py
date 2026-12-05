"""Regression tests for rule-based visual page detection on generated PDFs."""

import pymupdf
import pytest

from app.services.knowledge.pdf_extractor import extract_pdf
from app.services.knowledge.visual_detection import DetectionOptions

BODY = "Quarterly revenue grew steadily across every region thanks to new contracts. " * 3


def _pixmap(width: int, height: int) -> pymupdf.Pixmap:
    """Builds a solid grey RGB image.

    Args:
        width (int): Image width in pixels.
        height (int): Image height in pixels.

    Returns:
        pymupdf.Pixmap: Image ready to insert into a page.
    """
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), False)
    pixmap.clear_with(180)
    return pixmap


def _add_text(page: pymupdf.Page, lines: int = 12, top: float = 120) -> None:
    """Writes body paragraphs on a page.

    Args:
        page (pymupdf.Page): Target page.
        lines (int): Number of lines.
        top (float): Y position of the first line.
    """
    for index in range(lines):
        page.insert_text((72, top + index * 16), BODY[:90], fontsize=11)


def _visual_signals(document: pymupdf.Document) -> dict[int, list[str]]:
    """Runs extraction and returns the signals of every visual page.

    Args:
        document (pymupdf.Document): Generated document.

    Returns:
        dict[int, list[str]]: Signals by page number, visual pages only.
    """
    _, pages = extract_pdf(bytes(document.tobytes()), DetectionOptions())
    return {page.page: page.visual.signals for page in pages if page.visual.is_visual}


def test_text_only_pdf_has_no_visual_page() -> None:
    """Plain paragraphs never trigger the vision model."""
    document = pymupdf.open()
    for _ in range(3):
        _add_text(document.new_page())
    assert _visual_signals(document) == {}


def test_small_logo_in_header_is_ignored() -> None:
    """A letterhead logo on every page stays below the image area threshold."""
    document = pymupdf.open()
    logo = _pixmap(60, 60)
    for _ in range(3):
        page = document.new_page()
        page.insert_image(pymupdf.Rect(500, 20, 545, 65), pixmap=logo)
        _add_text(page)
    assert _visual_signals(document) == {}


def test_vector_chart_is_detected() -> None:
    """A bar chart drawn with vector paths fires the vector graphics signal."""
    document = pymupdf.open()
    page = document.new_page()
    _add_text(page, lines=4)
    origin_x, origin_y = 100, 600
    page.draw_line((origin_x, origin_y), (origin_x + 400, origin_y))
    page.draw_line((origin_x, origin_y), (origin_x, origin_y - 300))
    for tick in range(10):
        y = origin_y - (tick + 1) * 30
        page.draw_line((origin_x - 5, y), (origin_x + 400, y), color=(0.85, 0.85, 0.85))
    for bar in range(24):
        height = 40 + (bar * 37) % 240
        x = origin_x + 8 + bar * 16
        page.draw_rect(pymupdf.Rect(x, origin_y - height, x + 10, origin_y), fill=(0.2, 0.4, 0.8))
    signals = _visual_signals(document)
    assert 1 in signals
    assert "vector_graphics" in signals[1]


def test_ruled_table_is_detected() -> None:
    """A table of at least two rows and two columns fires the table signal."""
    document = pymupdf.open()
    page = document.new_page()
    _add_text(page, lines=3)
    x0, y0, width, height = 72, 260, 140, 22
    values = [["Region", "Q1", "Q2"], ["North", "120", "140"], ["South", "90", "110"]]
    for row in range(4):
        page.draw_line((x0, y0 + row * height), (x0 + 3 * width, y0 + row * height))
    for column in range(4):
        page.draw_line((x0 + column * width, y0), (x0 + column * width, y0 + 3 * height))
    for row, cells in enumerate(values):
        for column, value in enumerate(cells):
            page.insert_text((x0 + column * width + 5, y0 + row * height + 15), value, fontsize=10)
    signals = _visual_signals(document)
    assert signals.get(1) == ["table"]


def test_scanned_page_is_detected_but_blank_page_is_not() -> None:
    """A full-page image without text is scanned; an empty page is not visual."""
    document = pymupdf.open()
    scanned = document.new_page()
    scanned.insert_image(scanned.rect, pixmap=_pixmap(400, 560))
    document.new_page()
    signals = _visual_signals(document)
    assert set(signals) == {1}
    assert "scanned" in signals[1]
    assert "images" in signals[1]


@pytest.mark.parametrize("ratio, expected", [(0.5, False), (0.02, True)])
def test_image_threshold_is_configurable(ratio: float, expected: bool) -> None:
    """The image area threshold decides whether a medium image counts as visual.

    Args:
        ratio (float): Configured minimum image area ratio.
        expected (bool): Whether the page should be flagged.
    """
    document = pymupdf.open()
    page = document.new_page()
    _add_text(page)
    page.insert_image(pymupdf.Rect(72, 400, 272, 550), pixmap=_pixmap(200, 150))
    _, pages = extract_pdf(bytes(document.tobytes()), DetectionOptions(image_area_ratio=ratio))
    assert pages[0].visual.is_visual is expected
    assert pages[0].visual.metrics["largest_image_ratio"] > 0.05


def test_line_chart_drawn_only_with_lines_is_detected() -> None:
    """A line chart made of straight segments still covers a measurable area."""
    document = pymupdf.open()
    page = document.new_page()
    _add_text(page, lines=4)
    points = [(100 + step * 12, 600 - ((step * 53) % 250)) for step in range(34)]
    page.draw_line((100, 600), (520, 600))
    page.draw_line((100, 600), (100, 300))
    for start, end in zip(points, points[1:], strict=False):
        page.draw_line(start, end, color=(0.8, 0.1, 0.1))
    signals = _visual_signals(document)
    assert "vector_graphics" in signals.get(1, [])


def test_sparse_chart_grid_is_visual_but_not_indexed_as_a_table() -> None:
    """A chart grid detected as a mostly empty table flags the page, without a Markdown table."""
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 80), "Monthly sales", fontsize=18)
    origin_x, origin_y = 110, 560
    for value in range(0, 181, 20):
        y = origin_y - value * 2.2
        page.draw_line((origin_x - 4, y), (origin_x + 420, y), color=(0.88, 0.88, 0.88))
    for index, value in enumerate([80, 95, 110, 140, 125, 160]):
        x = origin_x + 20 + index * 66
        page.draw_rect(
            pymupdf.Rect(x, origin_y - value * 2.2, x + 40, origin_y), fill=(0.2, 0.4, 0.8)
        )
        page.insert_text((x + 10, origin_y - value * 2.2 - 4), str(value), fontsize=8)
    blocks, pages = extract_pdf(bytes(document.tobytes()), DetectionOptions())
    assert pages[0].visual.is_visual
    assert not any(block.kind == "table" for block in blocks)
