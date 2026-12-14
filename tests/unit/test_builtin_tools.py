"""Unit tests for native built-in tools engine and FastAPI endpoints."""

from __future__ import annotations

import base64
import io
import zipfile
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.engine.builtin_tool_docs import BUILTIN_TOOL_DOCS
from app.engine.builtin_tools import (
    BUILTIN_TOOLS_REGISTRY,
    execute_builtin_tool,
    list_builtin_tools,
)


def _build_minimal_xlsx_b64() -> str:
    """Builds a minimal valid XLSX workbook in memory and returns it as base64.

    Returns:
        str: Base64-encoded XLSX archive containing one sheet with two rows.
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
            "</Types>",
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
        )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheets><sheet name="Users" sheetId="1" r:id="rId1" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"/></sheets>'
            "</workbook>",
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
            "</Relationships>",
        )
        zf.writestr(
            "xl/sharedStrings.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="4" uniqueCount="4">'
            "<si><t>name</t></si><si><t>role</t></si>"
            "<si><t>Alice</t></si><si><t>Admin</t></si>"
            "</sst>",
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<sheetData>"
            '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
            '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2" t="s"><v>3</v></c></row>'
            "</sheetData>"
            "</worksheet>",
        )
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _build_minimal_pdf_b64(text: str) -> str:
    """Builds a minimal uncompressed PDF document containing a single text stream.

    Args:
        text (str): ASCII text to embed inside the PDF content stream.

    Returns:
        str: Base64-encoded PDF bytes.
    """
    stream_body = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    pdf_bytes = (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /Contents 4 0 R >>\nendobj\n"
        b"4 0 obj\n<< /Length "
        + str(len(stream_body)).encode("ascii")
        + b" >>\nstream\n"
        + stream_body
        + b"\nendstream\nendobj\n%%EOF\n"
    )
    return base64.b64encode(pdf_bytes).decode("ascii")


@pytest.mark.asyncio
async def test_get_current_datetime_returns_timezone_info() -> None:
    """Verifies get_current_datetime returns ISO timestamp and timezone metadata."""
    env = await execute_builtin_tool("get_current_datetime", {"timezone_name": "Europe/Paris"})
    assert env["ok"] is True
    res = env["result"]
    assert res is not None
    assert res["timezone"] == "Europe/Paris"
    assert "iso" in res
    assert "date" in res
    assert "time" in res


@pytest.mark.asyncio
async def test_calculator_evaluates_math_and_blocks_unsafe_ast() -> None:
    """Verifies calculator evaluates valid math and rejects unsafe expressions."""
    env = await execute_builtin_tool("calculator", {"expression": "(1250 * 1.2) + sqrt(144)"})
    assert env["ok"] is True
    assert env["result"] is not None
    assert env["result"]["result"] == 1512

    # [Math Notation] `^` is a power, as models write it, not a bitwise XOR
    power = await execute_builtin_tool("calculator", {"expression": "(1.5 / 1.2)^(1/3) - 1"})
    assert power["ok"] is True
    assert round(power["result"]["result"], 4) == 0.0772

    bad_env = await execute_builtin_tool(
        "calculator", {"expression": "__import__('os').system('ls')"}
    )
    assert bad_env["ok"] is False
    assert bad_env["error"] is not None


@pytest.mark.asyncio
async def test_json_query_extracts_nested_values() -> None:
    """Verifies json_query extracts nested object and array fields."""
    payload = {"users": [{"name": "Alice", "role": "Admin"}, {"name": "Bob", "role": "User"}]}
    env = await execute_builtin_tool("json_query", {"data": payload, "path": "users[1].name"})
    assert env["ok"] is True
    assert env["result"] is not None
    assert env["result"]["result"] == "Bob"


@pytest.mark.asyncio
async def test_parse_csv_excel_handles_csv_and_xlsx() -> None:
    """Verifies parse_csv_excel parses both raw CSV text and base64 XLSX workbooks."""
    csv_env = await execute_builtin_tool(
        "parse_csv_excel",
        {"csv_text": "name,role\nAlice,Admin\nBob,Viewer"},
    )
    assert csv_env["ok"] is True
    csv_res = csv_env["result"]
    assert csv_res is not None
    assert csv_res["headers"] == ["name", "role"]
    assert csv_res["row_count"] == 2
    assert csv_res["rows"][0] == ["Alice", "Admin"]

    xlsx_env = await execute_builtin_tool(
        "parse_csv_excel",
        {"content_base64": _build_minimal_xlsx_b64()},
    )
    assert xlsx_env["ok"] is True
    xlsx_res = xlsx_env["result"]
    assert xlsx_res is not None
    assert xlsx_res["headers"] == ["name", "role"]
    assert xlsx_res["rows"][0] == ["Alice", "Admin"]


@pytest.mark.asyncio
async def test_extract_pdf_text_reads_base64_pdf() -> None:
    """Verifies extract_pdf_text extracts text from a base64-encoded PDF."""
    pdf_b64 = _build_minimal_pdf_b64("Hello Enterprise AI")
    env = await execute_builtin_tool("extract_pdf_text", {"content_base64": pdf_b64})
    assert env["ok"] is True
    assert env["result"] is not None
    assert "Hello Enterprise AI" in env["result"]["text"]


@pytest.mark.asyncio
async def test_fetch_webpage_blocks_private_ssrf_targets() -> None:
    """Verifies fetch_webpage rejects loopback/private URLs via SSRF protection."""
    env = await execute_builtin_tool("fetch_webpage", {"url": "http://127.0.0.1:8000/health"})
    assert env["ok"] is False
    assert env["error"] is not None


def _tavily_settings(api_key: str | None) -> MagicMock:
    """Builds settings exposing only the Tavily key used by web_search.

    Args:
        api_key (str | None): Tavily key, or None when it is not configured.

    Returns:
        MagicMock: Settings stand-in.
    """
    settings = MagicMock()
    settings.tavily_api_key = SecretStr(api_key) if api_key else None
    return settings


@pytest.mark.asyncio
async def test_web_search_returns_structured_results() -> None:
    """Verifies web_search sends the query to Tavily and parses its JSON payload, offline."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {
        "answer": "FastAPI is a modern Python web framework.",
        "results": [
            {
                "title": "FastAPI",
                "url": "https://fastapi.tiangolo.com/",
                "content": "FastAPI framework, high performance, easy to learn.",
                "score": 0.98,
            }
        ],
    }

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None
    mock_client.post.return_value = mock_response

    with (
        patch("app.engine.builtin_tools.get_settings", return_value=_tavily_settings("tvly-test")),
        patch("app.engine.builtin_tools.httpx.AsyncClient", return_value=mock_client),
    ):
        env = await execute_builtin_tool("web_search", {"query": "FastAPI", "max_results": 3})

    assert env["ok"] is True
    res = env["result"]
    assert res is not None
    assert res["provider"] == "tavily" and res["query"] == "FastAPI"
    assert res["results_count"] == 1
    assert res["results"][0]["url"] == "https://fastapi.tiangolo.com/"
    sent = mock_client.post.call_args.kwargs["json"]
    assert (
        sent["query"] == "FastAPI" and sent["max_results"] == 3 and sent["api_key"] == "tvly-test"
    )


@pytest.mark.asyncio
async def test_web_search_without_api_key_returns_an_error() -> None:
    """Verifies web_search reports a missing Tavily key instead of calling the network."""
    with (
        patch("app.engine.builtin_tools.get_settings", return_value=_tavily_settings(None)),
        patch("app.engine.builtin_tools.httpx.AsyncClient") as client_cls,
    ):
        env = await execute_builtin_tool("web_search", {"query": "FastAPI"})

    assert env["ok"] is False
    assert "TAVILY_API_KEY" in str(env["error"])
    client_cls.assert_not_called()


def test_builtin_tools_api_endpoints(api_client: TestClient) -> None:
    """Verifies GET /api/v1/tools/builtin and POST /api/v1/tools/builtin/test endpoints."""
    client = api_client

    list_resp = client.get("/api/v1/tools/builtin")
    assert list_resp.status_code == 200
    items: list[dict[str, Any]] = list_resp.json()
    names = {item["name"] for item in items}
    assert len(list_builtin_tools()) == 8
    assert names == {
        "get_current_datetime",
        "calculator",
        "fetch_webpage",
        "parse_csv_excel",
        "analyze_spreadsheet",
        "extract_pdf_text",
        "json_query",
        "web_search",
    }

    test_resp = client.post(
        "/api/v1/tools/builtin/test",
        json={"name": "calculator", "arguments": {"expression": "2 + 3 * 4"}},
    )
    assert test_resp.status_code == 200
    body = test_resp.json()
    assert body["ok"] is True
    assert body["result"]["result"] == 14
    assert isinstance(body["latency_ms"], (int, float))


def test_every_builtin_tool_is_documented() -> None:
    """Every registered tool ships a summary and an overview for its catalog card and detail page.

    A tool added to the registry without docs would show an empty card, so this guards the pair.
    """
    assert set(BUILTIN_TOOL_DOCS) == set(BUILTIN_TOOLS_REGISTRY)
    for item in list_builtin_tools():
        assert item["doc"]["summary"] and item["doc"]["overview"], item["name"]


@pytest.mark.asyncio
async def test_file_tools_never_read_server_paths() -> None:
    """File tools must not open server files: `file_path` was an arbitrary file read.

    An agent steered by a prompt injection could otherwise read the backend's `.env` secrets.
    """
    for tool in ("parse_csv_excel", "extract_pdf_text"):
        env = await execute_builtin_tool(tool, {"file_path": "/etc/hostname"})
        assert env["ok"] is False, tool
        assert "file_path" not in BUILTIN_TOOLS_REGISTRY[tool].parameters_schema["properties"]


@pytest.mark.asyncio
async def test_attachments_need_a_workspace_context() -> None:
    """Without an active workspace, an attachment cannot be attributed, so it is refused."""
    env = await execute_builtin_tool("parse_csv_excel", {"attachment_id": "any-id"})
    assert env["ok"] is False
    assert "workspace" in env["error"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("18.5% * 2340000", 432900),
        ("2340000 * 18.5 %", 432900),
        ("10 % 3", 1),
        ("round(3.14159, 2)", 3.14),
        ("2^10", 1024),
    ],
)
async def test_calculator_reads_common_notations(expression: str, expected: float) -> None:
    """Percentages, modulo, round() digits and ^ powers give the mathematically right result."""
    env = await execute_builtin_tool("calculator", {"expression": expression})
    assert env["ok"] is True, env["error"]
    assert env["result"]["result"] == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("expression", ["1e308 * 10", "1 / 0", "2,340,000 * 0.185"])
async def test_calculator_rejects_unrepresentable_results(expression: str) -> None:
    """Infinity, division by zero and thousands separators fail with a readable error."""
    env = await execute_builtin_tool("calculator", {"expression": expression})
    assert env["ok"] is False
    assert env["error"]


@pytest.mark.asyncio
async def test_parse_csv_detects_semicolon_exports() -> None:
    """French Excel exports separate columns with ';' and must not collapse into one column."""
    env = await execute_builtin_tool(
        "parse_csv_excel", {"csv_text": "name;amount\nAlice;12,5\nBob;3,0"}
    )
    assert env["ok"] is True
    assert env["result"]["headers"] == ["name", "amount"]
    assert env["result"]["rows"][0] == ["Alice", "12,5"]


def _build_two_sheet_xlsx_b64() -> str:
    """Builds a workbook whose second sheet, 'Sales', has a sparse row (B2 left empty).

    Returns:
        str: Base64-encoded XLSX archive.
    """
    buf = io.BytesIO()
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
            '<sheet name="Notes" sheetId="1" r:id="rId1"/>'
            '<sheet name="Sales" sheetId="2" r:id="rId2"/></sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>',
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            f'<worksheet xmlns="{main}"><sheetData><row r="1">'
            '<c r="A1" t="inlineStr"><is><t>memo</t></is></c></row></sheetData></worksheet>',
        )
        zf.writestr(
            "xl/worksheets/sheet2.xml",
            f'<worksheet xmlns="{main}"><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>region</t></is></c>'
            '<c r="B1" t="inlineStr"><is><t>q1</t></is></c>'
            '<c r="C1" t="inlineStr"><is><t>q2</t></is></c></row>'
            '<row r="2"><c r="A2" t="inlineStr"><is><t>EU</t></is></c>'
            '<c r="C2"><v>42</v></c></row></sheetData></worksheet>',
        )
    return base64.b64encode(buf.getvalue()).decode()


@pytest.mark.asyncio
async def test_xlsx_sheet_names_and_sparse_cells() -> None:
    """Sheets are picked by their Excel name, and empty cells keep values under their header."""
    env = await execute_builtin_tool(
        "parse_csv_excel", {"content_base64": _build_two_sheet_xlsx_b64(), "sheet_name": "Sales"}
    )
    assert env["ok"] is True, env["error"]
    result = env["result"]
    assert result["sheet"] == "Sales"
    assert result["sheets"] == ["Notes", "Sales"]
    assert result["rows"][0] == ["EU", "", "42"]

    missing = await execute_builtin_tool(
        "parse_csv_excel", {"content_base64": _build_two_sheet_xlsx_b64(), "sheet_name": "Nope"}
    )
    assert missing["ok"] is False
    assert "Sales" in missing["error"]


@pytest.mark.asyncio
async def test_fetch_webpage_follows_redirects_but_checks_every_hop() -> None:
    """Redirects are followed, yet a redirect toward an internal address is still blocked."""
    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/new"})
        if request.url.path == "/evil":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})
        return httpx.Response(
            200, headers={"content-type": "text/html"}, html="<title>T</title><p>Moved here</p>"
        )

    def fake_guard(url: str) -> None:
        if "169.254" in url:
            raise ValueError("blocked internal address")

    real_client = httpx.AsyncClient

    def client_factory(**kwargs: Any) -> httpx.AsyncClient:
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    with (
        patch("app.engine.builtin_tools._validate_remote_url_ssrf", side_effect=fake_guard),
        patch("app.engine.builtin_tools.httpx.AsyncClient", side_effect=client_factory),
    ):
        moved = await execute_builtin_tool("fetch_webpage", {"url": "https://site.test/old"})
        blocked = await execute_builtin_tool("fetch_webpage", {"url": "https://site.test/evil"})

    assert moved["ok"] is True, moved["error"]
    assert moved["result"]["url"] == "https://site.test/new"
    assert "Moved here" in moved["result"]["content"]
    assert blocked["ok"] is False
    assert "blocked" in blocked["error"]
