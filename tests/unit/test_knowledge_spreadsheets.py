"""Regression tests for CSV and Excel reading, table extraction and table chunks."""

import io
import re
import zipfile

from openpyxl import Workbook

from app.services.knowledge.spreadsheet_reader import read_csv, read_excel
from app.services.knowledge.table_chunks import TableChunkOptions, row_chunks, schema_chunk
from app.services.knowledge.table_extractor import extract_tables
from app.services.knowledge.table_store import sql_column_names, to_identifier


def _with_cached_formula_values(xlsx: bytes, cached: dict[str, str]) -> bytes:
    """Adds the computed values a spreadsheet application would save next to formulas.

    openpyxl writes formulas without results; Excel and LibreOffice store both. This rewrites
    the first sheet so each formula cell also carries its computed value.

    Args:
        xlsx (bytes): Workbook written by openpyxl.
        cached (dict[str, str]): Computed value by cell reference.

    Returns:
        bytes: Workbook with cached formula values.
    """
    source = zipfile.ZipFile(io.BytesIO(xlsx))
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                xml = data.decode()
                for ref, value in cached.items():
                    xml = re.sub(
                        rf'(<c r="{ref}"[^>]*>)(<f>[^<]*</f>)(<v\s*/>|<v></v>)?',
                        rf"\1\2<v>{value}</v>",
                        xml,
                    )
                data = xml.encode()
            target.writestr(item, data)
    return output.getvalue()


def _sales_workbook() -> bytes:
    """Builds a workbook with a title, merged two-row headers, formulas and two sheets.

    Returns:
        bytes: ``.xlsx`` content with cached formula values.
    """
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Sales"
    sheet["A1"] = "Sales report 2026"
    sheet.append([])
    sheet.append(["Region", "Sales", None, "Total"])
    sheet.append([None, "Q1", "Q2", None])
    sheet.merge_cells("B3:C3")
    sheet.merge_cells("A3:A4")
    sheet.merge_cells("D3:D4")
    sheet.append(["North", 120, 140, "=B5+C5"])
    sheet.append(["South", 90, 110, "=B6+C6"])
    stock = workbook.create_sheet("Stock")
    stock.append(["Product", "Units"])
    stock.append(["Atlas", 12])
    hidden = workbook.create_sheet("Internal")
    hidden.sheet_state = "hidden"
    hidden["A1"] = "secret"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return _with_cached_formula_values(buffer.getvalue(), {"D5": "260", "D6": "200"})


def test_excel_titles_merged_two_row_headers_formulas_and_sheets() -> None:
    """Headers are combined, formulas read as values, hidden sheets skipped, rows chunked."""
    grids = read_excel(_sales_workbook(), "xlsx")
    assert [grid.name for grid in grids] == ["Sales", "Stock"]
    sales = extract_tables(grids[0])[0]
    assert sales.title == "Sales report 2026"
    assert sales.columns == ["Region", "Sales - Q1", "Sales - Q2", "Total"]
    assert sales.types == ["text", "number", "number", "number"]
    assert sales.rows == [["North", "120", "140", "260"], ["South", "90", "110", "200"]]
    assert sales.row_numbers == [5, 6]

    chunks = row_chunks("sales.xlsx", sales, TableChunkOptions(rows_per_chunk=1))
    assert len(chunks) == 2
    for chunk in chunks:
        assert "Columns: Region, Sales - Q1, Sales - Q2, Total" in chunk.text
        assert chunk.text.startswith("File: sales.xlsx\nSheet: Sales\nTable: Sales report 2026")
    assert "Row 5: Region: North, Sales - Q1: 120, Sales - Q2: 140, Total: 260" in chunks[0].text
    assert chunks[0].extra == {"sheet": "Sales", "row_start": 5, "row_end": 5}


def test_csv_windows_1252_semicolon_and_decimal_comma() -> None:
    """A French CSV export is decoded and its numbers and dates are recognised."""
    content = (
        "Client;Montant;Date;Région\n"
        "Dupont;12 500,50 €;15/03/2026;Île-de-France\n"
        "Lefèvre;1 200,00 €;01/04/2026;Bretagne\n"
    ).encode("cp1252")
    table = extract_tables(read_csv(content, "factures")[0])[0]
    assert table.columns == ["Client", "Montant", "Date", "Région"]
    assert table.types == ["text", "number", "date", "text"]
    assert table.rows[0] == ["Dupont", "12500.5", "2026-03-15", "Île-de-France"]
    assert table.rows[1][0] == "Lefèvre"


def test_blank_rows_separate_tables_and_empty_columns_are_dropped() -> None:
    """Two tables in one sheet are kept apart; an empty column disappears."""
    content = b"Product,,Stock\nAtlas,,12\nBoreal,,3\n\nWarehouse,,City\nW1,,Lyon\n"
    tables = extract_tables(read_csv(content, "inventory")[0])
    assert [table.columns for table in tables] == [["Product", "Stock"], ["Warehouse", "City"]]


def test_schema_chunk_lists_columns_types_values_and_samples() -> None:
    """The schema chunk names the SQL table and lists few-valued columns."""
    content = b"Region,Status,Amount\nNorth,open,10\nSouth,closed,20\nNorth,open,5\n"
    table = extract_tables(read_csv(content, "orders")[0])[0]
    chunk = schema_chunk("orders.csv", table, "orders_t1_abc", sql_column_names(table.columns))
    assert "SQL table: orders_t1_abc" in chunk.text
    assert "- Region (SQL column region, text); values: North, South" in chunk.text
    assert "- Amount (SQL column amount, number)" in chunk.text
    assert chunk.chunk_type == "table_schema"


def test_wide_row_is_split_and_repeats_its_identifier() -> None:
    """A row longer than a chunk is split, each part keeping the identifying column."""
    headers = ["Client"] + [f"Field {i}" for i in range(60)]
    values = ["Dupont"] + [f"value number {i} with some words" for i in range(60)]
    content = (",".join(headers) + "\n" + ",".join(values) + "\n").encode()
    table = extract_tables(read_csv(content, "wide")[0])[0]
    chunks = row_chunks("wide.csv", table, TableChunkOptions(chunk_tokens=300))
    assert len(chunks) > 1
    assert all("(Client: Dupont)" in chunk.text for chunk in chunks)


def test_large_tables_are_not_embedded_row_by_row() -> None:
    """Above the row limit only the schema chunk and SQL table are used."""
    rows = "\n".join(f"item {i},{i}" for i in range(30))
    table = extract_tables(read_csv(f"Item,Qty\n{rows}\n".encode(), "big")[0])[0]
    assert row_chunks("big.csv", table, TableChunkOptions(max_embedded_rows=10)) == []


def test_malicious_header_becomes_a_safe_identifier() -> None:
    """Header text can never inject SQL through a column name."""
    names = sql_column_names(['"; DROP TABLE users; --', "Montant (€)", "Montant (€)", "2026"])
    assert names == ["drop_table_users", "montant", "montant_2", "c_2026"]
    assert to_identifier("", "column_1") == "column_1"
