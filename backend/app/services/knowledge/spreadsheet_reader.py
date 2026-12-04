"""Reads CSV and Excel files into raw cell grids, one per visible sheet.

CSV files from French tools are often Windows-1252 encoded, separated by semicolons and use a
decimal comma; all three are detected. Excel files are read with the values computed by the
spreadsheet application (never the formulas), merged cells are expanded to every cell they
cover so rows keep their category, and hidden or empty sheets are skipped. Both the current
format (.xlsx) and the legacy one (.xls) are supported.
"""

import csv
import io
import logging
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

from charset_normalizer import from_bytes

logger = logging.getLogger(__name__)

_CSV_DELIMITERS = ";,\t|"
_SNIFF_SAMPLE_CHARS = 20_000


@dataclass
class SheetGrid:
    """Raw cells of one sheet (or of a CSV file).

    Attributes:
        name (str): Sheet name (the file stem for CSV).
        rows (list[list[Any]]): Cell values by row; empty cells are None.
        decimal_comma (bool): Whether numbers in text cells use a comma as decimal separator.
    """

    name: str
    rows: list[list[Any]]
    decimal_comma: bool = False


def decode_csv_bytes(raw_bytes: bytes) -> str:
    """Decodes CSV bytes, detecting the encoding.

    UTF-8 (with or without BOM) is tried first because it is strict; otherwise the encoding is
    detected, falling back to Windows-1252, the usual encoding of French spreadsheets.

    Args:
        raw_bytes (bytes): Raw file content.

    Returns:
        str: Decoded text.
    """
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    best = from_bytes(raw_bytes[:200_000]).best()
    encoding = best.encoding if best is not None else "cp1252"
    # [French Default] Latin-1 and Windows-1252 differ on € and œ; cp1252 is the safer reading
    if encoding in {"latin_1", "iso8859_1", "iso-8859-1"}:
        encoding = "cp1252"
    try:
        return raw_bytes.decode(encoding)
    except (LookupError, UnicodeDecodeError):
        return raw_bytes.decode("cp1252", errors="replace")


def _detect_delimiter(sample: str) -> str:
    """Detects the field separator of a CSV sample.

    Args:
        sample (str): Beginning of the decoded file.

    Returns:
        str: The separator; ``;`` when nothing conclusive is found.
    """
    try:
        return csv.Sniffer().sniff(sample, delimiters=_CSV_DELIMITERS).delimiter
    except csv.Error:
        lines = [line for line in sample.splitlines()[:20] if line.strip()]
        counts = {d: sum(line.count(d) for line in lines) for d in _CSV_DELIMITERS}
        best = max(counts, key=lambda d: counts[d])
        return best if counts[best] else ";"


def _uses_decimal_comma(rows: list[list[Any]], delimiter: str) -> bool:
    """Detects whether numeric cells use a comma as decimal separator.

    Args:
        rows (list[list[Any]]): Parsed CSV rows.
        delimiter (str): Field separator (a comma separator excludes the decimal comma).

    Returns:
        bool: True when values like ``12,5`` outnumber values like ``12.5``.
    """
    if delimiter == ",":
        return False
    comma = dot = 0
    for row in rows[:500]:
        for cell in row:
            text = str(cell).strip().replace(" ", "").replace(" ", "")
            digits = text.lstrip("-+").replace("€", "").replace("%", "")
            if "," in digits and digits.replace(",", "").replace(".", "").isdigit():
                comma += 1
            elif "." in digits and digits.replace(".", "").isdigit():
                dot += 1
    return comma > dot


def read_csv(raw_bytes: bytes, name: str) -> list[SheetGrid]:
    """Reads a CSV file into a single grid.

    Args:
        raw_bytes (bytes): Raw file content.
        name (str): Name used as the sheet name.

    Returns:
        list[SheetGrid]: One grid, or none for an empty file.
    """
    text = decode_csv_bytes(raw_bytes)
    delimiter = _detect_delimiter(text[:_SNIFF_SAMPLE_CHARS])
    rows: list[list[Any]] = [
        [cell if cell.strip() else None for cell in row]
        for row in csv.reader(io.StringIO(text), delimiter=delimiter)
    ]
    if not any(any(cell is not None for cell in row) for row in rows):
        return []
    return [SheetGrid(name=name, rows=rows, decimal_comma=_uses_decimal_comma(rows, delimiter))]


def _read_xlsx(raw_bytes: bytes) -> list[SheetGrid]:
    """Reads visible sheets of an .xlsx workbook with computed formula values.

    Args:
        raw_bytes (bytes): Raw workbook content.

    Returns:
        list[SheetGrid]: Non-empty visible sheets.
    """
    from openpyxl import load_workbook

    # [Computed Values] data_only returns the value last computed by the spreadsheet app
    workbook = load_workbook(io.BytesIO(raw_bytes), data_only=True, read_only=False)
    formulas = load_workbook(io.BytesIO(raw_bytes), data_only=False, read_only=False)
    grids: list[SheetGrid] = []
    for sheet in workbook.worksheets:
        if sheet.sheet_state != "visible":
            continue
        values: list[list[Any]] = [list(row) for row in sheet.iter_rows(values_only=True)]
        for merged in sheet.merged_cells.ranges:
            top_left = values[merged.min_row - 1][merged.min_col - 1]
            for row in range(merged.min_row - 1, merged.max_row):
                for col in range(merged.min_col - 1, merged.max_col):
                    values[row][col] = top_left
        missing = sum(
            1
            for row in formulas[sheet.title].iter_rows()
            for cell in row
            if cell.data_type == "f" and values[cell.row - 1][cell.column - 1] is None
        )
        if missing:
            logger.warning(
                "[Knowledge] Sheet %s has %s formulas without a saved value; open and save the "
                "file in a spreadsheet application to compute them",
                sheet.title,
                missing,
            )
        grids.append(SheetGrid(name=sheet.title, rows=values))
    return grids


def _read_xls(raw_bytes: bytes) -> list[SheetGrid]:
    """Reads visible sheets of a legacy .xls workbook.

    Args:
        raw_bytes (bytes): Raw workbook content.

    Returns:
        list[SheetGrid]: Non-empty visible sheets.
    """
    import xlrd

    book = xlrd.open_workbook(file_contents=raw_bytes, formatting_info=True)
    grids: list[SheetGrid] = []
    for sheet in book.sheets():
        if sheet.visibility != 0:
            continue
        values: list[list[Any]] = []
        for row_index in range(sheet.nrows):
            row: list[Any] = []
            for col_index in range(sheet.ncols):
                cell = sheet.cell(row_index, col_index)
                if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    row.append(None)
                elif cell.ctype == xlrd.XL_CELL_DATE:
                    row.append(xlrd.xldate.xldate_as_datetime(cell.value, book.datemode))
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    row.append(bool(cell.value))
                elif cell.ctype == xlrd.XL_CELL_ERROR:
                    row.append(None)
                else:
                    row.append(cell.value)
            values.append(row)
        for row_lo, row_hi, col_lo, col_hi in sheet.merged_cells:
            top_left = values[row_lo][col_lo]
            for row_index in range(row_lo, row_hi):
                for col_index in range(col_lo, col_hi):
                    values[row_index][col_index] = top_left
        grids.append(SheetGrid(name=sheet.name, rows=values))
    return grids


def read_excel(raw_bytes: bytes, extension: str) -> list[SheetGrid]:
    """Reads an Excel workbook (.xlsx or .xls).

    Args:
        raw_bytes (bytes): Raw workbook content.
        extension (str): ``xlsx`` or ``xls``.

    Returns:
        list[SheetGrid]: Visible sheets that contain at least one value.

    Raises:
        ValueError: If the workbook cannot be read.
    """
    try:
        grids = _read_xls(raw_bytes) if extension == "xls" else _read_xlsx(raw_bytes)
    except Exception as exc:
        raise ValueError(f"The file is not a readable Excel workbook ({exc}).") from exc
    return [
        grid
        for grid in grids
        if any(any(cell not in (None, "") for cell in row) for row in grid.rows)
    ]


def is_temporal(value: Any) -> bool:
    """Tells whether a cell value is a date, a datetime or a time.

    Args:
        value (Any): Cell value.

    Returns:
        bool: True for date and time values.
    """
    return isinstance(value, (date, datetime, time))
