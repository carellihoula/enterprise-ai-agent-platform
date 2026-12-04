"""Turns raw spreadsheet grids into clean tables with headers, typed columns and row numbers.

Real spreadsheets rarely start with their header on row 1: titles, logos and blank lines come
first, headers span two rows ("Sales" above "Q1"), and one sheet may hold several tables
separated by blank rows. This module finds each table, its real header row(s), drops empty rows
and columns, normalizes values (ISO dates, plain decimal numbers) and infers a type per column.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from app.services.knowledge.spreadsheet_reader import SheetGrid

ColumnType = Literal["number", "date", "boolean", "text"]

_HEADER_MIN_FILL = 0.5
_HEADER_MIN_TEXT = 0.6
_HEADER_SEARCH_ROWS = 10
_NUMBER_RE = re.compile(r"^[-+]?\d+(?:[.,]\d+)?$")
_CURRENCY_CHARS = "€$£%"
_DATE_PATTERNS = (
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$"), ("y", "m", "d")),
    (re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$"), ("d", "m", "y")),
    (re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2})$"), ("d", "m", "yy")),
)
_TRUE_WORDS = {"true", "yes", "oui", "vrai"}
_FALSE_WORDS = {"false", "no", "non", "faux"}


@dataclass
class ExtractedTable:
    """One clean table found in a sheet.

    Attributes:
        sheet (str): Sheet name.
        index (int): Position of the table in its sheet (0-based).
        title (str | None): Text found above the header (sheet title), if any.
        columns (list[str]): Header labels, unique and never empty.
        types (list[ColumnType]): Inferred type of each column.
        rows (list[list[str | None]]): Display values (ISO dates, plain numbers).
        typed_rows (list[list[Any]]): Values converted to the column types, for SQL.
        row_numbers (list[int]): Original 1-based row number of each data row.
    """

    sheet: str
    index: int
    title: str | None
    columns: list[str]
    types: list[ColumnType] = field(default_factory=list)
    rows: list[list[str | None]] = field(default_factory=list)
    typed_rows: list[list[Any]] = field(default_factory=list)
    row_numbers: list[int] = field(default_factory=list)


def _clean(value: Any) -> Any:
    """Normalizes empty strings to None and strips text.

    Args:
        value (Any): Raw cell value.

    Returns:
        Any: Cleaned value.
    """
    if isinstance(value, str):
        text = value.strip()
        return text or None
    return value


def _format_decimal(number: Decimal) -> str:
    """Formats a number without scientific notation or trailing zeros.

    Args:
        number (Decimal): Number to format.

    Returns:
        str: Plain decimal representation.
    """
    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _parse_number(text: str, decimal_comma: bool) -> Decimal | None:
    """Parses a number written as text (thousand separators, currency, decimal comma).

    Args:
        text (str): Cell text.
        decimal_comma (bool): Whether a comma is the decimal separator.

    Returns:
        Decimal | None: Parsed number, or None when the text is not a number.
    """
    compact = text.replace(" ", "").replace(" ", "").replace(" ", "")
    compact = compact.strip(_CURRENCY_CHARS).strip()
    if decimal_comma:
        compact = compact.replace(".", "").replace(",", ".")
    elif compact.count(",") and compact.count("."):
        compact = compact.replace(",", "")
    if not _NUMBER_RE.match(compact):
        return None
    try:
        return Decimal(compact.replace(",", "."))
    except InvalidOperation:
        return None


def _parse_date(text: str) -> date | None:
    """Parses common written dates (ISO, French day/month/year).

    Args:
        text (str): Cell text.

    Returns:
        date | None: Parsed date, or None.
    """
    for pattern, order in _DATE_PATTERNS:
        match = pattern.match(text)
        if not match:
            continue
        parts = dict(zip(order, (int(g) for g in match.groups()), strict=True))
        if "yy" in parts:
            # [Two-Digit Years] 00-69 are read as 2000-2069, 70-99 as the 1900s
            year = 2000 + parts["yy"] if parts["yy"] < 70 else 1900 + parts["yy"]
        else:
            year = parts["y"]
        try:
            return date(year, parts["m"], parts["d"])
        except ValueError:
            return None
    return None


def _interpret(value: Any, decimal_comma: bool) -> tuple[str | None, Any, ColumnType | None]:
    """Converts a cell into its display text, typed value and detected kind.

    Args:
        value (Any): Cleaned cell value.
        decimal_comma (bool): Whether text numbers use a decimal comma.

    Returns:
        tuple[str | None, Any, ColumnType | None]: Display text, typed value, kind (None if empty).
    """
    if value is None:
        return None, None, None
    if isinstance(value, bool):
        return ("true" if value else "false"), value, "boolean"
    if isinstance(value, datetime):
        if value.time() == time(0, 0):
            return value.date().isoformat(), value.date(), "date"
        return value.strftime("%Y-%m-%d %H:%M"), value, "date"
    if isinstance(value, date):
        return value.isoformat(), value, "date"
    if isinstance(value, time):
        return value.strftime("%H:%M:%S"), value.strftime("%H:%M:%S"), "text"
    if isinstance(value, (int, float, Decimal)):
        number = Decimal(str(value)) if isinstance(value, float) else Decimal(value)
        return _format_decimal(number), number, "number"
    text = str(value)
    parsed_date = _parse_date(text)
    if parsed_date is not None:
        return parsed_date.isoformat(), parsed_date, "date"
    parsed_number = _parse_number(text, decimal_comma)
    if parsed_number is not None:
        return _format_decimal(parsed_number), parsed_number, "number"
    lowered = text.lower()
    if lowered in _TRUE_WORDS or lowered in _FALSE_WORDS:
        return text, lowered in _TRUE_WORDS, "boolean"
    return text, text, "text"


def _is_texty(value: Any) -> bool:
    """Tells whether a cell holds a label (text that is not a number or a date).

    Args:
        value (Any): Cleaned cell value.

    Returns:
        bool: True for header-like text.
    """
    if not isinstance(value, str):
        return False
    return _parse_number(value, True) is None and _parse_date(value) is None


def _header_like(row: list[Any]) -> bool:
    """Tells whether a row looks like a header (mostly filled with labels).

    Args:
        row (list[Any]): Cleaned row values.

    Returns:
        bool: True when most cells are filled and most filled cells are labels.
    """
    filled = [cell for cell in row if cell is not None]
    if len(filled) < max(2, _HEADER_MIN_FILL * len(row)):
        return False
    return sum(1 for cell in filled if _is_texty(cell)) >= _HEADER_MIN_TEXT * len(filled)


def _second_header_row(top: list[Any], below: list[Any]) -> bool:
    """Tells whether ``below`` continues a two-row header started by ``top``.

    It does when it also looks like a header and ``top`` groups columns, i.e. a value repeated
    over neighbouring columns (merged cell) or a blank above a filled label.

    Args:
        top (list[Any]): First header row.
        below (list[Any]): Candidate second header row.

    Returns:
        bool: True for a two-row header.
    """
    if not _header_like(below):
        return False
    repeated = any(
        top[i] is not None and top[i] == top[i + 1] and below[i] != below[i + 1]
        for i in range(len(top) - 1)
    )
    gap = any(top[i] is None and below[i] is not None for i in range(len(top)))
    return repeated or gap


def _unique_labels(labels: list[str | None]) -> list[str]:
    """Fills missing labels and makes duplicates unique.

    Args:
        labels (list[str | None]): Raw header labels.

    Returns:
        list[str]: Non-empty, unique labels.
    """
    result: list[str] = []
    seen: dict[str, int] = {}
    for position, label in enumerate(labels, start=1):
        text = " ".join(str(label).split()) if label not in (None, "") else f"Column {position}"
        count = seen.get(text.lower(), 0) + 1
        seen[text.lower()] = count
        result.append(text if count == 1 else f"{text} ({count})")
    return result


def _split_blocks(rows: list[list[Any]]) -> list[list[tuple[int, list[Any]]]]:
    """Splits a grid into blocks of consecutive non-empty rows.

    Args:
        rows (list[list[Any]]): Cleaned grid.

    Returns:
        list[list[tuple[int, list[Any]]]]: Blocks of ``(row_number, values)``.
    """
    blocks: list[list[tuple[int, list[Any]]]] = []
    current: list[tuple[int, list[Any]]] = []
    for number, row in enumerate(rows, start=1):
        if any(cell is not None for cell in row):
            current.append((number, row))
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _build_table(
    sheet: str, index: int, block: list[tuple[int, list[Any]]], decimal_comma: bool
) -> ExtractedTable | None:
    """Builds a clean table from one block of rows.

    Args:
        sheet (str): Sheet name.
        index (int): Table position in the sheet.
        block (list[tuple[int, list[Any]]]): Consecutive non-empty rows.
        decimal_comma (bool): Whether text numbers use a decimal comma.

    Returns:
        ExtractedTable | None: The table, or None when the block holds no data row.
    """
    width = max(len(values) for _, values in block)
    padded = [(number, values + [None] * (width - len(values))) for number, values in block]
    keep = [col for col in range(width) if any(values[col] is not None for _, values in padded)]
    padded = [(number, [values[col] for col in keep]) for number, values in padded]

    header_at: int | None = None
    for position in range(min(_HEADER_SEARCH_ROWS, len(padded) - 1)):
        if _header_like(padded[position][1]):
            header_at = position
            break

    title_parts: list[str] = []
    if header_at is None:
        labels: list[str | None] = [None] * len(keep)
        data = padded
    else:
        for _, values in padded[:header_at]:
            title_parts.extend(str(cell) for cell in values if cell is not None)
        top = padded[header_at][1]
        data_start = header_at + 1
        if data_start < len(padded) - 1 and _second_header_row(top, padded[data_start][1]):
            below = padded[data_start][1]
            labels = []
            for upper, lower in zip(top, below, strict=True):
                parts = [str(part) for part in (upper, lower) if part is not None]
                # [Merged Labels] A label repeated on both rows (vertical merge) appears once
                labels.append(" - ".join(dict.fromkeys(parts)) or None)
            data_start += 1
        else:
            labels = [str(cell) if cell is not None else None for cell in top]
        data = padded[data_start:]
    if not data:
        return None

    columns = _unique_labels(labels)
    interpreted = [[_interpret(cell, decimal_comma) for cell in values] for _, values in data]
    types: list[ColumnType] = []
    for col in range(len(columns)):
        kinds = {cell[2] for row in interpreted for cell in [row[col]] if cell[2] is not None}
        types.append(kinds.pop() if len(kinds) == 1 else "text")

    typed_rows: list[list[Any]] = []
    for row in interpreted:
        typed: list[Any] = []
        for col, (display, value, _) in enumerate(row):
            # [Mixed Columns] A text column stores every value as its display text
            typed.append(display if types[col] == "text" else value)
        typed_rows.append(typed)

    return ExtractedTable(
        sheet=sheet,
        index=index,
        title=" ".join(title_parts) or None,
        columns=columns,
        types=types,
        rows=[[cell[0] for cell in row] for row in interpreted],
        typed_rows=typed_rows,
        row_numbers=[number for number, _ in data],
    )


def extract_tables(grid: SheetGrid) -> list[ExtractedTable]:
    """Finds the tables of a sheet.

    Args:
        grid (SheetGrid): Raw sheet cells.

    Returns:
        list[ExtractedTable]: Tables in reading order.
    """
    rows = [[_clean(cell) for cell in row] for row in grid.rows]
    tables: list[ExtractedTable] = []
    pending_title: list[str] = []
    for block in _split_blocks(rows):
        filled_columns = {
            col for _, values in block for col, cell in enumerate(values) if cell is not None
        }
        if len(filled_columns) == 1 and len(block) <= 3:
            # [Sheet Titles] A short single-column block above a table is its title, not data
            pending_title.extend(str(cell) for _, values in block for cell in values if cell)
            continue
        table = _build_table(grid.name, len(tables), block, grid.decimal_comma)
        if table is None:
            continue
        if pending_title:
            table.title = " ".join([*pending_title, *([table.title] if table.title else [])])
            pending_title = []
        tables.append(table)
    return tables
