"""Chunks for spreadsheet tables: row groups that repeat the headers, plus a schema chunk.

A row such as ``Dupont, 12 500, 2026-03-15`` means nothing alone, so every row is written as
``Header: value`` pairs and every chunk starts with the file, sheet, row range and column list.
Very wide rows are split across chunks, each part repeating the column that identifies the row.
Each table also gets a schema chunk describing its SQL table, so a search can reveal that a
relevant table exists and the agent can write a correct query.
"""

import logging
from dataclasses import dataclass

from app.services.knowledge.blocks import estimate_tokens
from app.services.knowledge.chunker import ChunkDraft
from app.services.knowledge.table_extractor import ExtractedTable

logger = logging.getLogger(__name__)

_HEADER_RESERVE_TOKENS = 80
_DISTINCT_VALUES_LIMIT = 12
_SAMPLE_ROWS = 3
_IDENTIFIER_HINTS = ("id", "code", "ref", "reference", "numero", "number", "nom", "name", "client")


@dataclass(frozen=True)
class TableChunkOptions:
    """Sizing of spreadsheet chunks.

    Attributes:
        chunk_tokens (int): Target chunk size in tokens.
        rows_per_chunk (int): Maximum rows per chunk.
        max_embedded_rows (int): Above this row count only the schema chunk is embedded.
    """

    chunk_tokens: int = 800
    rows_per_chunk: int = 20
    max_embedded_rows: int = 5000


def _identifier_column(table: ExtractedTable) -> int:
    """Picks the column that identifies a row (an id, a name, else the first column).

    Args:
        table (ExtractedTable): Table to inspect.

    Returns:
        int: Column index.
    """
    for index, label in enumerate(table.columns):
        lowered = label.lower()
        if any(
            hint == lowered or lowered.startswith(f"{hint} ") or lowered.endswith(f" {hint}")
            for hint in _IDENTIFIER_HINTS
        ):
            return index
    for index, kind in enumerate(table.types):
        values = [row[index] for row in table.rows if row[index] is not None]
        if kind == "text" and values and len(set(values)) == len(values):
            return index
    return 0


def _row_pairs(table: ExtractedTable, row: list[str | None]) -> list[str]:
    """Renders the non-empty cells of a row as ``Header: value`` pairs.

    Args:
        table (ExtractedTable): Table the row belongs to.
        row (list[str | None]): Display values.

    Returns:
        list[str]: Pairs in column order.
    """
    return [
        f"{label}: {value}"
        for label, value in zip(table.columns, row, strict=True)
        if value is not None
    ]


def _location(filename: str, table: ExtractedTable) -> list[str]:
    """Returns the context lines that locate a table.

    Args:
        filename (str): Source file name.
        table (ExtractedTable): Table.

    Returns:
        list[str]: File, sheet and title lines.
    """
    lines = [f"File: {filename}", f"Sheet: {table.sheet}"]
    if table.title:
        lines.append(f"Table: {table.title}")
    return lines


def schema_chunk(
    filename: str, table: ExtractedTable, sql_table: str, sql_columns: list[str]
) -> ChunkDraft:
    """Builds the chunk describing a table and its SQL counterpart.

    Args:
        filename (str): Source file name.
        table (ExtractedTable): Table.
        sql_table (str): SQL table name.
        sql_columns (list[str]): SQL column names.

    Returns:
        ChunkDraft: ``table_schema`` chunk.
    """
    lines = _location(filename, table)
    lines += [
        f"SQL table: {sql_table} (query it with the query_tables tool)",
        f"Rows: {len(table.rows)}",
        "Columns:",
    ]
    for index, (label, name, kind) in enumerate(
        zip(table.columns, sql_columns, table.types, strict=True)
    ):
        values = sorted({str(row[index]) for row in table.rows if row[index] is not None})
        line = f"- {label} (SQL column {name}, {kind})"
        if kind == "text" and 0 < len(values) <= _DISTINCT_VALUES_LIMIT:
            line += f"; values: {', '.join(values)}"
        lines.append(line)
    if table.rows:
        lines.append("Sample rows:")
        for row in table.rows[:_SAMPLE_ROWS]:
            lines.append("- " + ", ".join(_row_pairs(table, row)))
    return ChunkDraft(
        text="\n".join(lines),
        heading_path=[table.sheet],
        chunk_type="table_schema",
        extra={"sheet": table.sheet, "sql_table": sql_table},
    )


def row_chunks(
    filename: str, table: ExtractedTable, options: TableChunkOptions
) -> list[ChunkDraft]:
    """Builds row-group chunks that repeat the column headers.

    Args:
        filename (str): Source file name.
        table (ExtractedTable): Table.
        options (TableChunkOptions): Chunk sizing.

    Returns:
        list[ChunkDraft]: ``table_rows`` chunks (none when the table is too large to embed).
    """
    if len(table.rows) > options.max_embedded_rows:
        logger.info(
            "[Knowledge] %s / %s has %s rows (> %s): rows are not embedded, only the schema "
            "chunk and the SQL table are used",
            filename,
            table.sheet,
            len(table.rows),
            options.max_embedded_rows,
        )
        return []
    budget = max(options.chunk_tokens - _HEADER_RESERVE_TOKENS, 80)
    id_column = _identifier_column(table)
    columns_line = "Columns: " + ", ".join(table.columns)
    drafts: list[ChunkDraft] = []

    def emit(lines: list[str], first: int, last: int) -> None:
        """Writes one chunk covering original rows ``first`` to ``last``.

        Args:
            lines (list[str]): Rendered rows.
            first (int): First original row number.
            last (int): Last original row number.
        """
        header = [*_location(filename, table), f"Rows: {first}-{last}", columns_line]
        drafts.append(
            ChunkDraft(
                text="\n".join(header) + "\n\n" + "\n".join(lines),
                heading_path=[table.sheet],
                chunk_type="table_rows",
                extra={"sheet": table.sheet, "row_start": first, "row_end": last},
            )
        )

    lines: list[str] = []
    size = 0
    first_row = last_row = 0
    for row, number in zip(table.rows, table.row_numbers, strict=True):
        pairs = _row_pairs(table, row)
        line = f"Row {number}: " + ", ".join(pairs)
        line_tokens = estimate_tokens(line) + 1
        if line_tokens > budget:
            # [Wide Rows] Split the row, repeating its identifier so each part stays attributable
            if lines:
                emit(lines, first_row, last_row)
                lines, size = [], 0
            identifier = f"{table.columns[id_column]}: {row[id_column]}"
            part: list[str] = []
            for pair in pairs:
                if part and estimate_tokens(", ".join([identifier, *part, pair])) > budget:
                    emit([f"Row {number} ({identifier}): " + ", ".join(part)], number, number)
                    part = []
                if pair != identifier:
                    part.append(pair)
            if part:
                emit([f"Row {number} ({identifier}): " + ", ".join(part)], number, number)
            continue
        if lines and (len(lines) >= options.rows_per_chunk or size + line_tokens > budget):
            emit(lines, first_row, last_row)
            lines, size = [], 0
        if not lines:
            first_row = number
        lines.append(line)
        size += line_tokens
        last_row = number
    if lines:
        emit(lines, first_row, last_row)
    return drafts
