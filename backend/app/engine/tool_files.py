"""File access and parsing shared by the builtin file tools.

Tools never read the server's filesystem: they read files the user uploaded as attachments,
and only those of the workspace (and user) the current agent runs for. Parsing is done with
the standard library so the tools keep working without optional dependencies.
"""

import csv
import io
import posixpath
import re
import zipfile
from typing import Any
from xml.etree import ElementTree as ET

from app.core.database import SessionLocal
from app.models.entities import ChatAttachment
from app.services.observability import get_telemetry_context
from app.services.storage_service import get_storage_backend

MAX_TABLE_ROWS = 1000
_CSV_DELIMITERS = ",;\t|"
_CELL_REF = re.compile(r"([A-Z]+)")


def load_attachment(attachment_id: str) -> tuple[ChatAttachment, bytes]:
    """Loads an uploaded attachment the current agent is allowed to read.

    Args:
        attachment_id (str): UUID of the `ChatAttachment` record.

    Returns:
        tuple[ChatAttachment, bytes]: The detached record and the file's bytes.

    Raises:
        ValueError: If no workspace is active, the attachment is not visible to it, or its
            content is missing from storage.
    """
    context = get_telemetry_context()
    if context is None:
        # [Tenant Isolation] Without a workspace there is no way to tell whose file this is
        raise ValueError("Attachments can only be read by an agent running in a workspace.")

    db = SessionLocal()
    try:
        query = db.query(ChatAttachment).filter(
            ChatAttachment.id == attachment_id.strip(),
            ChatAttachment.workspace_id == context.workspace_id,
        )
        if context.user_id:
            # [Privacy] Same rule as the chat: a user's attachments stay theirs
            query = query.filter(ChatAttachment.user_id == context.user_id)
        record = query.first()
        if record is not None:
            db.expunge(record)
    finally:
        db.close()

    if record is None:
        raise ValueError(f"Attachment '{attachment_id}' not found.")
    raw: bytes | None = None
    if record.storage_path:
        raw = get_storage_backend().get_bytes(record.storage_path)
    elif record.extracted_text:
        raw = record.extracted_text.encode("utf-8")
    if raw is None:
        raise ValueError(f"The content of '{record.filename}' is missing from storage.")
    return record, raw


def decode_text(raw: bytes) -> str:
    """Decodes a text file, accepting UTF-8 (with or without BOM) and Windows-1252 exports.

    Args:
        raw (bytes): File bytes.

    Returns:
        str: Decoded text.
    """
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # [Excel Exports] European Excel saves CSV as Windows-1252, not UTF-8
        return raw.decode("cp1252", errors="replace")


def read_csv_table(text: str, max_rows: int) -> dict[str, Any]:
    """Parses CSV text into headers and rows, detecting the delimiter.

    Args:
        text (str): CSV content.
        max_rows (int): Maximum data rows returned.

    Returns:
        dict[str, Any]: Format, delimiter, headers, rows, row count and truncation flag.
    """
    sample = text[:8192]
    try:
        # [Locale] French and German Excel exports use ';' because ',' is the decimal mark
        delimiter = csv.Sniffer().sniff(sample, delimiters=_CSV_DELIMITERS).delimiter
    except csv.Error:
        delimiter = ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [row for _, row in zip(range(max_rows + 2), reader, strict=False)]
    headers, data = (rows[0], rows[1:]) if rows else ([], [])
    return {
        "format": "csv",
        "delimiter": delimiter,
        "headers": headers,
        "rows": data[:max_rows],
        "row_count": min(len(data), max_rows),
        "truncated": len(data) > max_rows,
    }


def _local(tag: str) -> str:
    """Returns an XML tag without its namespace."""
    return tag.rsplit("}", 1)[-1]


def _column_index(ref: str) -> int | None:
    """Turns a cell reference such as 'C5' into a 0-based column index."""
    match = _CELL_REF.match(ref)
    if not match:
        return None
    index = 0
    for letter in match.group(1):
        index = index * 26 + (ord(letter) - 64)
    return index - 1


def _sheet_paths(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    """Lists the workbook's sheets as (name, path) pairs, in workbook order."""
    names = set(zf.namelist())
    if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
        targets = {
            rel.attrib.get("Id"): rel.attrib.get("Target", "")
            for rel in ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        }
        sheets: list[tuple[str, str]] = []
        for el in ET.fromstring(zf.read("xl/workbook.xml")).iter():
            if _local(el.tag) != "sheet":
                continue
            rel_id = next((v for k, v in el.attrib.items() if _local(k) == "id"), None)
            target = targets.get(rel_id, "")
            path = (
                target.lstrip("/") if target.startswith("/") else posixpath.normpath(f"xl/{target}")
            )
            if path in names:
                sheets.append((el.attrib.get("name", path), path))
        if sheets:
            return sheets
    # [Fallback] Minimal files without a workbook index: order sheet1, sheet2, … numerically
    files = [n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)]
    files.sort(key=lambda n: int(re.sub(r"\D", "", n)))
    return [(posixpath.basename(n)[:-4], n) for n in files]


def _shared_strings(zf: zipfile.ZipFile) -> list[str]:
    """Reads the workbook's shared string table."""
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    return [
        "".join(t.text or "" for t in si.iter() if _local(t.tag) == "t")
        for si in ET.fromstring(zf.read("xl/sharedStrings.xml"))
        if _local(si.tag) == "si"
    ]


def _cell_value(cell: ET.Element, shared: list[str]) -> str:
    """Returns the displayed text of a cell (raw numbers, resolved strings and booleans)."""
    kind = cell.attrib.get("t", "")
    value = ""
    for child in cell:
        if _local(child.tag) == "v":
            value = child.text or ""
        elif _local(child.tag) == "is":
            value = "".join(t.text or "" for t in child.iter() if _local(t.tag) == "t")
    if kind == "s" and value.isdigit():
        index = int(value)
        return shared[index] if index < len(shared) else value
    if kind == "b":
        return "TRUE" if value == "1" else "FALSE"
    return value


def read_xlsx_table(raw: bytes, sheet_name: str | None, max_rows: int) -> dict[str, Any]:
    """Parses one sheet of an XLSX workbook into headers and rows.

    Args:
        raw (bytes): XLSX file bytes.
        sheet_name (str | None): Sheet to read, by its name in Excel; the first sheet when None.
        max_rows (int): Maximum data rows returned.

    Returns:
        dict[str, Any]: Format, sheet, all sheet names, headers, rows, row count and
            truncation flag.

    Raises:
        ValueError: If the file has no sheet or the requested sheet does not exist.
    """
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        sheets = _sheet_paths(zf)
        if not sheets:
            raise ValueError("No worksheet found in the XLSX file.")
        if sheet_name:
            wanted = sheet_name.strip().lower()
            matches = [s for s in sheets if s[0].lower() == wanted]
            if not matches:
                raise ValueError(
                    f"Sheet '{sheet_name}' not found. Sheets: {', '.join(s[0] for s in sheets)}."
                )
            name, path = matches[0]
        else:
            name, path = sheets[0]
        shared = _shared_strings(zf)
        rows: list[list[str]] = []
        for row_el in ET.fromstring(zf.read(path)).iter():
            if _local(row_el.tag) != "row":
                continue
            values: list[str] = []
            for cell in row_el:
                if _local(cell.tag) != "c":
                    continue
                column = _column_index(cell.attrib.get("r", ""))
                # [Sparse Rows] Excel omits empty cells; pad so values stay under their header
                if column is not None and column > len(values):
                    values.extend([""] * (column - len(values)))
                values.append(_cell_value(cell, shared))
            rows.append(values)
            if len(rows) > max_rows + 1:
                break

    headers, data = (rows[0], rows[1:]) if rows else ([], [])
    return {
        "format": "xlsx",
        "sheet": name,
        "sheets": [s[0] for s in sheets],
        "headers": headers,
        "rows": data[:max_rows],
        "row_count": min(len(data), max_rows),
        "truncated": len(data) > max_rows,
    }
