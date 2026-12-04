"""Rule-based detection of PDF pages that need a vision model (no AI involved).

A page is visual when at least one of four signals fires:

* ``images``: an embedded image covers a significant share of the page. Small images (logos,
  icons, bullets) are ignored, otherwise every page with a letterhead would trigger a call.
* ``vector_graphics``: many vector paths (lines, curves, rectangles) covering a significant
  area, which is how most charts and diagrams are drawn.
* ``table``: a detected table of at least two rows and two columns.
* ``scanned``: almost no extractable text although the page is not blank.

Every page records which signals fired and the measured values, so thresholds can be tuned on
real documents in dry-run mode before any vision call is paid for.
"""

from dataclasses import dataclass, field
from typing import Any

import pymupdf


@dataclass(frozen=True)
class DetectionOptions:
    """Thresholds of the visual-page signals.

    Attributes:
        image_area_ratio (float): Minimum share of the page one image must cover.
        min_vector_paths (int): Minimum number of vector paths for the chart signal.
        vector_area_ratio (float): Minimum share of the page covered by those paths.
        scanned_text_chars (int): Below this many characters a non-blank page counts as scanned.
    """

    image_area_ratio: float = 0.08
    min_vector_paths: int = 30
    vector_area_ratio: float = 0.08
    scanned_text_chars: int = 50


@dataclass
class PageVisualReport:
    """Detection result for one page.

    Attributes:
        page (int): 1-based page number.
        signals (list[str]): Signals that fired, empty for a text-only page.
        metrics (dict[str, Any]): Measured values behind the signals, for calibration.
    """

    page: int
    signals: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    @property
    def is_visual(self) -> bool:
        """Whether the page should be sent to a vision model.

        Returns:
            bool: True when at least one signal fired.
        """
        return bool(self.signals)

    def to_dict(self) -> dict[str, Any]:
        """Serializes the report for storage on the document row.

        Returns:
            dict[str, Any]: Page number, signals and metrics.
        """
        return {"page": self.page, "signals": list(self.signals), "metrics": dict(self.metrics)}


def _clipped_area(rect: pymupdf.Rect, page_rect: pymupdf.Rect) -> float:
    """Returns the area of a rectangle inside the visible page.

    Args:
        rect (pymupdf.Rect): Rectangle to measure.
        page_rect (pymupdf.Rect): Page bounds.

    Returns:
        float: Visible area in square points.
    """
    visible = pymupdf.Rect(rect) & page_rect
    return 0.0 if visible.is_empty else float(visible.get_area())


def detect_page(
    page: pymupdf.Page,
    page_number: int,
    char_count: int,
    table_count: int,
    options: DetectionOptions,
) -> PageVisualReport:
    """Evaluates the four visual signals of a page.

    Args:
        page (pymupdf.Page): PyMuPDF page.
        page_number (int): 1-based page number.
        char_count (int): Extractable non-space characters on the page.
        table_count (int): Tables of at least 2x2 detected on the page.
        options (DetectionOptions): Signal thresholds.

    Returns:
        PageVisualReport: Signals that fired and the measured values.
    """
    page_rect = page.rect
    page_area = float(page_rect.get_area()) or 1.0
    report = PageVisualReport(page=page_number)

    image_ratios = [
        _clipped_area(pymupdf.Rect(info["bbox"]), page_rect) / page_area
        for info in page.get_image_info()
    ]
    largest_image = max(image_ratios, default=0.0)
    report.metrics["largest_image_ratio"] = round(largest_image, 3)
    report.metrics["image_count"] = len(image_ratios)
    if largest_image >= options.image_area_ratio:
        report.signals.append("images")

    drawings = page.get_drawings()
    drawing_area = 0.0
    if drawings:
        # [Line Charts] Straight lines have zero-area rects that PyMuPDF drops from a union,
        # so the bounding box is computed from raw coordinates
        rects = [pymupdf.Rect(drawing["rect"]) for drawing in drawings]
        union = pymupdf.Rect(
            min(r.x0 for r in rects),
            min(r.y0 for r in rects),
            max(r.x1 for r in rects),
            max(r.y1 for r in rects),
        )
        drawing_area = _clipped_area(union, page_rect) / page_area
    report.metrics["vector_paths"] = len(drawings)
    report.metrics["vector_area_ratio"] = round(drawing_area, 3)
    if len(drawings) >= options.min_vector_paths and drawing_area >= options.vector_area_ratio:
        report.signals.append("vector_graphics")

    report.metrics["tables"] = table_count
    if table_count > 0:
        report.signals.append("table")

    report.metrics["text_chars"] = char_count
    # [Blank Pages] A page with nothing drawn on it is empty, not scanned
    has_marks = bool(image_ratios) or bool(drawings)
    if char_count < options.scanned_text_chars and has_marks:
        report.signals.append("scanned")

    return report
