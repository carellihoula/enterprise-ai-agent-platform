"""OpenDocument Text (ODT) to Markdown conversion.

An ODT file is a ZIP archive whose ``content.xml`` holds the document tree. Converting it to
Markdown and reusing the Markdown parser keeps a single chunker: an ODT and its Markdown
equivalent produce the same chunks.
"""

import io
from typing import Any

from odf import teletype
from odf.element import Element
from odf.namespaces import TABLENS, TEXTNS
from odf.opendocument import load

_HEADING = (TEXTNS, "h")
_PARAGRAPH = (TEXTNS, "p")
_LIST = (TEXTNS, "list")
_LIST_ITEM = (TEXTNS, "list-item")
_LIST_HEADER = (TEXTNS, "list-header")
_NOTE = (TEXTNS, "note")
_NOTE_BODY = (TEXTNS, "note-body")
_SPACE = (TEXTNS, "s")
_TAB = (TEXTNS, "tab")
_LINE_BREAK = (TEXTNS, "line-break")
_SECTION = (TEXTNS, "section")
_TABLE = (TABLENS, "table")
_TABLE_ROW = (TABLENS, "table-row")
_TABLE_CELL = (TABLENS, "table-cell")
_TABLE_HEADER_ROWS = (TABLENS, "table-header-rows")
_TABLE_ROWS = (TABLENS, "table-rows")


class _ConversionState:
    """Mutable state shared while walking the document tree.

    Attributes:
        lines (list[str]): Markdown blocks emitted so far.
        pending_notes (list[str]): Footnotes waiting for the end of the current section.
    """

    def __init__(self) -> None:
        """Initializes an empty conversion state."""
        self.lines: list[str] = []
        self.pending_notes: list[str] = []

    def flush_notes(self) -> None:
        """Writes collected footnotes at the end of the section that referenced them."""
        for note in self.pending_notes:
            self.lines.append(f"Note: {note}")
        self.pending_notes.clear()


def _qname(node: Any) -> tuple[str, str] | None:
    """Returns the namespaced tag of an ODF node.

    Args:
        node (Any): ODF element or text node.

    Returns:
        tuple[str, str] | None: ``(namespace, local_name)`` for elements, None for text nodes.
    """
    return getattr(node, "qname", None)


def _inline_text(node: Element, state: _ConversionState) -> str:
    """Extracts the visible text of a paragraph-like node, collecting its footnotes.

    Args:
        node (Element): Paragraph, heading or span element.
        state (_ConversionState): Conversion state receiving footnotes.

    Returns:
        str: Visible text with ODF spacing elements expanded.
    """
    parts: list[str] = []
    for child in node.childNodes:
        qname = _qname(child)
        if qname is None:
            parts.append(str(child))
        elif qname == _NOTE:
            body = next((c for c in child.childNodes if _qname(c) == _NOTE_BODY), None)
            if body is not None:
                note = " ".join(teletype.extractText(body).split())
                if note:
                    state.pending_notes.append(note)
        elif qname == _SPACE:
            count = child.getAttribute("c")
            parts.append(" " * (int(count) if count else 1))
        elif qname == _TAB:
            parts.append(" ")
        elif qname == _LINE_BREAK:
            parts.append(" ")
        else:
            parts.append(_inline_text(child, state))
    return "".join(parts)


def _escape_cell(text: str) -> str:
    """Makes cell text safe for a single Markdown table cell.

    Args:
        text (str): Raw cell text.

    Returns:
        str: Cell text with pipes escaped and whitespace collapsed.
    """
    return " ".join(text.replace("|", "\\|").split())


def _table_rows(table: Element) -> list[Element]:
    """Lists table rows, including rows nested in header or row groups.

    Args:
        table (Element): ``table:table`` element.

    Returns:
        list[Element]: Row elements in order.
    """
    rows: list[Element] = []
    for child in table.childNodes:
        qname = _qname(child)
        if qname == _TABLE_ROW:
            rows.append(child)
        elif qname in {_TABLE_HEADER_ROWS, _TABLE_ROWS}:
            rows.extend(c for c in child.childNodes if _qname(c) == _TABLE_ROW)
    return rows


def _convert_table(table: Element, state: _ConversionState) -> str:
    """Converts an ODF table into a Markdown pipe table, first row as header.

    Args:
        table (Element): ``table:table`` element.
        state (_ConversionState): Conversion state receiving footnotes.

    Returns:
        str: Markdown table, or an empty string for an empty table.
    """
    matrix: list[list[str]] = []
    for row in _table_rows(table):
        cells: list[str] = []
        for cell in row.childNodes:
            if _qname(cell) != _TABLE_CELL:
                continue
            paragraphs = [
                _inline_text(p, state)
                for p in cell.childNodes
                if _qname(p) in {_PARAGRAPH, _HEADING}
            ]
            text = _escape_cell(" ".join(paragraphs))
            repeat = cell.getAttribute("numbercolumnsrepeated")
            # [Repeated Cells] ODF compresses identical trailing cells; expand small repeats only
            count = int(repeat) if repeat and int(repeat) < 50 else 1
            cells.extend([text] * count)
        if any(cells):
            matrix.append(cells)
    if not matrix:
        return ""
    width = max(len(row) for row in matrix)
    while width > 0 and all(len(row) < width or not row[width - 1] for row in matrix):
        width -= 1
    if width == 0:
        return ""
    normalized = [row[:width] + [""] * (width - len(row[:width])) for row in matrix]
    lines = ["| " + " | ".join(normalized[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in normalized[1:])
    return "\n".join(lines)


def _convert_list(node: Element, state: _ConversionState, depth: int) -> list[str]:
    """Converts a (possibly nested) ODF list into Markdown bullet lines.

    Args:
        node (Element): ``text:list`` element.
        state (_ConversionState): Conversion state receiving footnotes.
        depth (int): Nesting depth, used for indentation.

    Returns:
        list[str]: Markdown list lines.
    """
    lines: list[str] = []
    indent = "  " * depth
    for item in node.childNodes:
        if _qname(item) not in {_LIST_ITEM, _LIST_HEADER}:
            continue
        first = True
        for child in item.childNodes:
            qname = _qname(child)
            if qname in {_PARAGRAPH, _HEADING}:
                text = " ".join(_inline_text(child, state).split())
                if not text:
                    continue
                prefix = f"{indent}- " if first else f"{indent}  "
                lines.append(prefix + text)
                first = False
            elif qname == _LIST:
                lines.extend(_convert_list(child, state, depth + 1))
    return lines


def _walk(container: Element, state: _ConversionState) -> None:
    """Converts body-level elements into Markdown blocks.

    Args:
        container (Element): Office text body or a section element.
        state (_ConversionState): Conversion state accumulating Markdown.
    """
    for node in container.childNodes:
        qname = _qname(node)
        if qname == _HEADING:
            # [Footnotes] Notes belong at the end of the section that cited them
            state.flush_notes()
            level_attr = node.getAttribute("outlinelevel")
            level = min(max(int(level_attr), 1), 6) if level_attr else 1
            title = " ".join(_inline_text(node, state).split())
            if title:
                state.lines.append(f"{'#' * level} {title}")
        elif qname == _PARAGRAPH:
            text = " ".join(_inline_text(node, state).split())
            if text:
                state.lines.append(text)
        elif qname == _LIST:
            list_lines = _convert_list(node, state, 0)
            if list_lines:
                state.lines.append("\n".join(list_lines))
        elif qname == _TABLE:
            table = _convert_table(node, state)
            if table:
                state.lines.append(table)
        elif qname == _SECTION:
            _walk(node, state)


def odt_to_markdown(raw_bytes: bytes) -> str:
    """Converts an ODT document into Markdown.

    Args:
        raw_bytes (bytes): Raw ``.odt`` file content.

    Returns:
        str: Markdown with headings, paragraphs, lists, tables and footnotes.

    Raises:
        ValueError: If the file is not a readable OpenDocument text.
    """
    try:
        document = load(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise ValueError("The file is not a valid OpenDocument text (.odt).") from exc
    state = _ConversionState()
    _walk(document.text, state)
    state.flush_notes()
    return "\n\n".join(state.lines) + "\n"
