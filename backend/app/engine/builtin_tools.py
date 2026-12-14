"""Native builtin tools registry and execution engine for Enterprise AI Agents.

This module implements deterministic, zero-hallucination builtin tools (datetime,
safe math evaluation, SSRF-protected web fetching/search, CSV/XLSX parsing, PDF text
extraction, and JSON querying) callable by agents and testable via the Tools API.
"""

import ast
import asyncio
import base64
import binascii
import io
import json
import math
import operator
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from html.parser import HTMLParser
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.core.config import get_settings
from app.engine.builtin_tool_docs import BUILTIN_TOOL_DOCS
from app.engine.mcp_client import _validate_remote_url_ssrf
from app.engine.tool_files import (
    MAX_TABLE_ROWS,
    decode_text,
    load_attachment,
    read_csv_table,
    read_xlsx_table,
)

ToolHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]

_BINARY_OPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_MATH_FUNCS: dict[str, Callable[..., float]] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "pow": pow,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "ceil": math.ceil,
    "floor": math.floor,
}

# [Percent vs Modulo] `18.5%` is a percentage only when no operand follows (`10 % 3` is modulo)
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%(?!\s*[\d.(a-zA-Z])")

_SAFE_MATH_CONSTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}


@dataclass(frozen=True)
class BuiltinToolDefinition:
    """Metadata and execution handler for a native builtin tool.

    Attributes:
        name (str): Unique tool identifier.
        description (str): Semantic description presented to LLMs and users.
        category (str): Functional category label.
        parameters_schema (dict[str, Any]): JSON Schema describing input arguments.
        sample_args (dict[str, Any]): Example arguments for interactive testing.
        handler (ToolHandler): Async execution function accepting an arguments dict.
    """

    name: str
    description: str
    category: str
    parameters_schema: dict[str, Any]
    sample_args: dict[str, Any]
    handler: ToolHandler


class _TextExtractorHTMLParser(HTMLParser):
    """Minimal HTML-to-text parser ignoring script, style, and noscript blocks."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title = ""
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in ("script", "style", "noscript", "svg"):
            self._skip_depth += 1
        elif lower == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in ("script", "style", "noscript", "svg") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif lower == "title":
            self._in_title = False
        elif lower in ("p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr"):
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title += data
        text = data.strip()
        if text:
            self._chunks.append(text + " ")

    def get_text(self) -> str:
        """Returns normalized whitespace-collapsed extracted text."""
        raw = "".join(self._chunks)
        lines = [line.strip() for line in raw.splitlines() if line.strip()]
        return "\n".join(lines)


def _eval_math_node(node: ast.AST) -> float:
    """Safely evaluates an AST arithmetic node without calling Python eval().

    Args:
        node (ast.AST): Parsed Python AST expression node.

    Returns:
        float: Evaluated numeric result.

    Raises:
        ValueError: If an unsupported syntax node, function, or large exponent is encountered.
    """
    if isinstance(node, ast.Expression):
        return _eval_math_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id in _SAFE_MATH_CONSTS:
            return _SAFE_MATH_CONSTS[node.id]
        raise ValueError(f"Unknown identifier '{node.id}'.")
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_math_node(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
        left = _eval_math_node(node.left)
        right = _eval_math_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent too large.")
        return _BINARY_OPS[type(node.op)](left, right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        func_name = node.func.id
        if func_name not in _SAFE_MATH_FUNCS:
            raise ValueError(f"Function '{func_name}' is not allowed.")
        if node.keywords:
            raise ValueError(f"Pass the arguments of '{func_name}' by position, without names.")
        args: list[float | int] = [_eval_math_node(arg) for arg in node.args]
        if func_name == "round" and len(args) == 2:
            # [Type Safety] Literals are evaluated as floats, but round() needs an int digit count
            args[1] = int(args[1])
        return float(_SAFE_MATH_FUNCS[func_name](*args))
    if isinstance(node, ast.Tuple):
        raise ValueError(
            "Write numbers without thousands separators and use '.' for decimals "
            "(2340000 * 0.185, not 2,340,000 * 0,185)."
        )
    raise ValueError("Unsupported mathematical expression.")


async def _tool_get_current_datetime(args: dict[str, Any]) -> dict[str, Any]:
    """Returns the current date, time, weekday, and ISO timestamp for a given IANA timezone."""
    tz_name = str(args.get("timezone_name") or "UTC").strip()
    try:
        tz = ZoneInfo(tz_name)
    except Exception as exc:
        raise ValueError(f"Invalid IANA timezone '{tz_name}'.") from exc

    now = datetime.now(tz)
    return {
        "timezone": tz_name,
        "iso": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "weekday": now.strftime("%A"),
        "unix_timestamp": int(now.timestamp()),
    }


async def _tool_calculator(args: dict[str, Any]) -> dict[str, Any]:
    """Safely evaluates a mathematical expression using an AST whitelist."""
    expr = str(args.get("expression") or "").strip()
    if not expr:
        raise ValueError("Parameter 'expression' is required.")
    # [Math Notation] Models write powers as `^` (XOR in Python) and percentages as `18.5%`
    normalized = _PERCENT.sub(r"(\1/100)", expr.replace("^", "**"))
    try:
        parsed = ast.parse(normalized, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Invalid math syntax: {exc.msg}") from exc

    try:
        result = _eval_math_node(parsed)
    except ZeroDivisionError as exc:
        raise ValueError("Division by zero.") from exc
    except OverflowError as exc:
        raise ValueError("The result is too large to compute.") from exc
    if not math.isfinite(result):
        # [Serialization] JSON has no infinity or NaN, so such a result would break the response
        raise ValueError("The result is too large to compute.")
    formatted: int | float = int(result) if result.is_integer() else round(result, 10)
    return {"expression": expr, "result": formatted}


_FETCH_MAX_BYTES = 3 * 1024 * 1024
_FETCH_MAX_CHARS = 50_000
_FETCH_MAX_REDIRECTS = 5
_TEXT_CONTENT_TYPES = ("text/", "application/xhtml", "application/xml", "application/json")


async def _tool_fetch_webpage(args: dict[str, Any]) -> dict[str, Any]:
    """Fetches a public webpage with SSRF validation and extracts clean readable text.

    Redirects are followed by hand so that every hop is checked against SSRF, and the body is
    read in chunks up to a size cap so a huge file cannot exhaust memory.
    """
    url = str(args.get("url") or "").strip()
    max_chars = max(100, min(int(args.get("max_chars") or 8000), _FETCH_MAX_CHARS))

    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
        for _hop in range(_FETCH_MAX_REDIRECTS + 1):
            if not url.startswith(("http://", "https://")):
                raise ValueError("URL must start with http:// or https://.")
            # [SSRF Defense] Check every hop: a public page may redirect to an internal address
            await asyncio.to_thread(_validate_remote_url_ssrf, url)
            async with client.stream(
                "GET", url, headers={"User-Agent": "EnterpriseAIAgentPlatform/1.0"}
            ) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        raise ValueError("The page redirected without a target address.")
                    url = str(response.url.join(location))
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").lower()
                if content_type and not content_type.startswith(_TEXT_CONTENT_TYPES):
                    raise ValueError(
                        f"The address returns {content_type.split(';')[0]}, not a web page."
                    )
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) >= _FETCH_MAX_BYTES:
                        break
                status_code = response.status_code
                encoding = response.charset_encoding or "utf-8"
                break
        else:
            raise ValueError(f"Too many redirects (more than {_FETCH_MAX_REDIRECTS}).")

    try:
        html = bytes(body).decode(encoding, errors="replace")
    except LookupError:
        html = bytes(body).decode("utf-8", errors="replace")
    parser = _TextExtractorHTMLParser()
    parser.feed(html)
    extracted = parser.get_text()
    return {
        "url": url,
        "status_code": status_code,
        "title": parser.title.strip(),
        "content": extracted[:max_chars],
        "truncated": len(extracted) > max_chars,
    }


def _decode_base64(value: Any) -> bytes:
    """Decodes base64 file content, accepting a `data:...;base64,` prefix.

    Args:
        value (Any): Base64 string, optionally a data URI.

    Returns:
        bytes: Decoded bytes.

    Raises:
        ValueError: If the value is not valid base64.
    """
    text = str(value).strip()
    if text.startswith("data:") and "," in text:
        text = text.split(",", 1)[1]
    try:
        return base64.b64decode(text, validate=False)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("'content_base64' is not valid base64.") from exc


def _row_limit(value: Any) -> int:
    """Bounds the requested number of rows to [1, MAX_TABLE_ROWS], 100 by default."""
    return max(1, min(int(value or 100), MAX_TABLE_ROWS))


async def _tool_parse_csv_excel(args: dict[str, Any]) -> dict[str, Any]:
    """Parses CSV text, an uploaded CSV/XLSX attachment or base64 content into headers and rows."""
    max_rows = _row_limit(args.get("max_rows"))
    sheet_name = str(args.get("sheet_name") or "").strip() or None
    csv_text = args.get("csv_text")
    if csv_text is not None and str(csv_text).strip():
        return read_csv_table(str(csv_text), max_rows)

    attachment_id = str(args.get("attachment_id") or "").strip()
    filename = ""
    if attachment_id:
        record, raw = await asyncio.to_thread(load_attachment, attachment_id)
        filename = record.filename
    elif args.get("content_base64"):
        raw = _decode_base64(args["content_base64"])
    else:
        raise ValueError("Provide 'attachment_id', 'csv_text' or 'content_base64'.")

    lower = filename.lower()
    if raw[:2] == b"PK" or lower.endswith(".xlsx"):
        return read_xlsx_table(raw, sheet_name, max_rows)
    if lower.endswith(".xls"):
        raise ValueError("Old .xls files are not supported: save the file as .xlsx or .csv.")
    if lower and not lower.endswith((".csv", ".tsv", ".txt")):
        raise ValueError(f"'{filename}' is not a CSV or XLSX file.")
    return read_csv_table(decode_text(raw), max_rows)


async def _tool_analyze_spreadsheet(args: dict[str, Any]) -> dict[str, Any]:
    """Executes Pandas analysis code in an isolated subprocess on an uploaded CSV/XLSX attachment."""
    from app.services.spreadsheet_sandbox import execute_spreadsheet_analysis

    attachment_id = str(args.get("attachment_id", "")).strip()
    code = str(args.get("code", "")).strip()
    sheet_name = args.get("sheet_name")
    if not attachment_id:
        raise ValueError("Missing required 'attachment_id' parameter.")
    if not code:
        raise ValueError("Missing required 'code' parameter.")
    return await execute_spreadsheet_analysis(
        attachment_id=attachment_id,
        code=code,
        sheet_name=str(sheet_name).strip() if sheet_name else None,
    )


def _extract_pdf_bytes_pure_python(raw_bytes: bytes) -> str:
    """Extracts readable text operators from PDF content streams using stdlib zlib/regex."""
    import zlib

    text_chunks: list[str] = []
    # [Stream Parsing] Inspect compressed FlateDecode streams as well as uncompressed text objects
    stream_pattern = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)
    literal_pattern = re.compile(r"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*Tj")
    array_pattern = re.compile(r"\[(.*?)\]\s*TJ", re.DOTALL)

    candidates: list[bytes] = [raw_bytes]
    for match in stream_pattern.finditer(raw_bytes):
        stream_data = match.group(1)
        try:
            candidates.append(zlib.decompress(stream_data))
        except Exception:
            candidates.append(stream_data)

    for chunk in candidates:
        decoded = chunk.decode("latin-1", errors="ignore")
        for m in literal_pattern.finditer(decoded):
            text_chunks.append(m.group(1).replace("\\(", "(").replace("\\)", ")"))
        for arr in array_pattern.finditer(decoded):
            parts = re.findall(r"\(([^()\\]*(?:\\.[^()\\]*)*)\)", arr.group(1))
            if parts:
                text_chunks.append("".join(parts).replace("\\(", "(").replace("\\)", ")"))

    return "\n".join(part.strip() for part in text_chunks if part.strip())


_MAX_PDF_PAGES = 100


async def _tool_extract_pdf_text(args: dict[str, Any]) -> dict[str, Any]:
    """Extracts text from an uploaded PDF attachment or base64 PDF bytes."""
    max_pages = max(1, min(int(args.get("max_pages") or 20), _MAX_PDF_PAGES))
    attachment_id = str(args.get("attachment_id") or "").strip()
    if attachment_id:
        _record, raw_bytes = await asyncio.to_thread(load_attachment, attachment_id)
    elif args.get("content_base64"):
        raw_bytes = _decode_base64(args["content_base64"])
    else:
        raise ValueError("Provide 'attachment_id' or 'content_base64'.")
    if not raw_bytes.startswith(b"%PDF"):
        raise ValueError("This file is not a PDF.")

    try:
        import pypdf

        reader = pypdf.PdfReader(io.BytesIO(raw_bytes))
        pages = [page.extract_text() or "" for page in reader.pages[:max_pages]]
        result: dict[str, Any] = {
            "page_count": len(reader.pages),
            "extracted_pages": len(pages),
            "truncated": len(reader.pages) > max_pages,
            "text": "\n\n".join(pages).strip(),
        }
    except Exception:
        # [Fallback] Recover text from minimal/malformed PDFs without strict xref tables
        result = {
            "page_count": None,
            "extracted_pages": None,
            "truncated": False,
            "text": _extract_pdf_bytes_pure_python(raw_bytes),
        }
    if not result["text"]:
        result["note"] = (
            "No text layer found: the PDF is probably scanned, and this tool has no OCR."
        )
    return result


def _resolve_json_path(current: Any, tokens: list[str]) -> Any:
    """Recursively evaluates dot/bracket JSONPath tokens against a parsed JSON structure."""
    if not tokens:
        return current
    token = tokens[0]
    rest = tokens[1:]

    if token == "*":
        if isinstance(current, list):
            return [_resolve_json_path(item, rest) for item in current]
        if isinstance(current, dict):
            return [_resolve_json_path(val, rest) for val in current.values()]
        return None

    if token.lstrip("-").isdigit() and isinstance(current, list):
        idx = int(token)
        if -len(current) <= idx < len(current):
            return _resolve_json_path(current[idx], rest)
        return None

    if isinstance(current, dict) and token in current:
        return _resolve_json_path(current[token], rest)
    return None


async def _tool_json_query(args: dict[str, Any]) -> dict[str, Any]:
    """Queries a JSON object or array using dot/bracket path expressions (e.g. '$.items[*].name')."""
    raw_data = args.get("data")
    path = str(args.get("path") or "$").strip()
    if raw_data is None:
        raise ValueError("Parameter 'data' is required.")

    parsed = json.loads(raw_data) if isinstance(raw_data, str) else raw_data
    normalized = path.lstrip("$").lstrip(".")
    if not normalized:
        return {"path": path, "result": parsed}

    tokens = [t for t in re.split(r"\.|\[|\]", normalized) if t != ""]
    result = _resolve_json_path(parsed, tokens)
    return {"path": path, "result": result}


async def _tool_web_search(args: dict[str, Any]) -> dict[str, Any]:
    """Performs a live web search via the Tavily Search REST API."""
    query = str(args.get("query") or "").strip()
    if not query:
        raise ValueError("Parameter 'query' is required.")

    max_results = max(1, min(int(args.get("max_results") or 5), 10))
    search_depth = str(args.get("search_depth") or "basic").strip().lower()
    if search_depth not in ("basic", "advanced"):
        search_depth = "basic"
    topic = str(args.get("topic") or "general").strip().lower()
    if topic not in ("general", "news"):
        topic = "general"

    settings = get_settings()
    api_key = settings.tavily_api_key.get_secret_value().strip() if settings.tavily_api_key else ""
    if not api_key:
        raise ValueError("TAVILY_API_KEY is not configured in the backend environment.")

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            "https://api.tavily.com/search",
            json={
                "api_key": api_key,
                "query": query,
                "max_results": max_results,
                "search_depth": search_depth,
                "topic": topic,
                "include_answer": "advanced" if search_depth == "advanced" else "basic",
            },
        )
        response.raise_for_status()
        payload = response.json()

    results = [
        {
            "title": str(item.get("title") or ""),
            "url": str(item.get("url") or ""),
            "content": str(item.get("content") or ""),
            "score": item.get("score"),
        }
        for item in (payload.get("results") or [])[:max_results]
        if isinstance(item, dict)
    ]

    return {
        "provider": "tavily",
        "query": query,
        "answer": payload.get("answer"),
        "results_count": len(results),
        "results": results,
    }


BUILTIN_TOOLS_REGISTRY: dict[str, BuiltinToolDefinition] = {
    "get_current_datetime": BuiltinToolDefinition(
        name="get_current_datetime",
        description="Returns the exact current date, time, weekday, and ISO timestamp in a given IANA timezone.",
        category="Time & Calendar",
        parameters_schema={
            "type": "object",
            "properties": {
                "timezone_name": {
                    "type": "string",
                    "description": "IANA timezone name (e.g. 'UTC', 'Europe/Paris', 'America/New_York').",
                    "default": "UTC",
                }
            },
        },
        sample_args={"timezone_name": "Europe/Paris"},
        handler=_tool_get_current_datetime,
    ),
    "calculator": BuiltinToolDefinition(
        name="calculator",
        description="Safely evaluates mathematical expressions, percentages, and scientific functions without hallucination.",
        category="Math & Logic",
        parameters_schema={
            "type": "object",
            "required": ["expression"],
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Arithmetic expression (e.g. '(1250 * 1.2) + sqrt(144)').",
                }
            },
        },
        sample_args={"expression": "(1250 * 1.20) + sqrt(144)"},
        handler=_tool_calculator,
    ),
    "fetch_webpage": BuiltinToolDefinition(
        name="fetch_webpage",
        description="Fetches a public webpage (SSRF-protected) and extracts its clean readable text and title.",
        category="Web & Network",
        parameters_schema={
            "type": "object",
            "required": ["url"],
            "properties": {
                "url": {"type": "string", "description": "Public HTTP or HTTPS URL."},
                "max_chars": {
                    "type": "integer",
                    "default": 8000,
                    "description": f"Maximum characters of text returned (100-{_FETCH_MAX_CHARS}).",
                },
            },
        },
        sample_args={"url": "https://example.com", "max_chars": 2000},
        handler=_tool_fetch_webpage,
    ),
    "parse_csv_excel": BuiltinToolDefinition(
        name="parse_csv_excel",
        description=(
            "Parses CSV text or an uploaded CSV/XLSX attachment into headers and rows. Use it to "
            "read a table; for calculations over a whole file, use analyze_spreadsheet."
        ),
        category="Data & Files",
        parameters_schema={
            "type": "object",
            "properties": {
                "attachment_id": {
                    "type": "string",
                    "description": "ID of a CSV or XLSX file the user attached to the conversation.",
                },
                "csv_text": {"type": "string", "description": "Raw CSV text content."},
                "content_base64": {
                    "type": "string",
                    "description": "Base64-encoded CSV or XLSX file.",
                },
                "sheet_name": {
                    "type": "string",
                    "description": "XLSX only: name of the sheet to read. Defaults to the first sheet.",
                },
                "max_rows": {
                    "type": "integer",
                    "default": 100,
                    "description": f"Maximum data rows returned (1-{MAX_TABLE_ROWS}).",
                },
            },
        },
        sample_args={"csv_text": "name,role,status\nAlice,Admin,Active\nBob,Viewer,Pending"},
        handler=_tool_parse_csv_excel,
    ),
    "analyze_spreadsheet": BuiltinToolDefinition(
        name="analyze_spreadsheet",
        description=(
            "Executes Python/Pandas analysis code in an isolated sandbox against an uploaded "
            "XLSX or CSV attachment. Pre-loads `df` (DataFrame), `pd`, `np`, `sheet_names`, "
            "and `load_sheet(name)`. Assign `result = ...` or `print(...)` to return output."
        ),
        category="Data & Files",
        parameters_schema={
            "type": "object",
            "required": ["attachment_id", "code"],
            "properties": {
                "attachment_id": {
                    "type": "string",
                    "description": "UUID of the uploaded .xlsx or .csv ChatAttachment.",
                },
                "code": {
                    "type": "string",
                    "description": (
                        "Python/Pandas code operating on `df` (e.g. `result = df.describe()`)."
                    ),
                },
                "sheet_name": {
                    "type": "string",
                    "description": "Optional Excel sheet name to load into `df`.",
                },
            },
        },
        sample_args={
            "attachment_id": "00000000-0000-0000-0000-000000000000",
            "code": "result = df.head(5)",
        },
        handler=_tool_analyze_spreadsheet,
    ),
    "extract_pdf_text": BuiltinToolDefinition(
        name="extract_pdf_text",
        description="Extracts the text of a PDF the user attached to the conversation, or of base64 PDF bytes.",
        category="Data & Files",
        parameters_schema={
            "type": "object",
            "properties": {
                "attachment_id": {
                    "type": "string",
                    "description": "ID of a PDF file the user attached to the conversation.",
                },
                "content_base64": {"type": "string", "description": "Base64-encoded PDF bytes."},
                "max_pages": {
                    "type": "integer",
                    "default": 20,
                    "description": f"Maximum pages read (1-{_MAX_PDF_PAGES}).",
                },
            },
        },
        sample_args={"max_pages": 5},
        handler=_tool_extract_pdf_text,
    ),
    "json_query": BuiltinToolDefinition(
        name="json_query",
        description="Extracts nested values or arrays from JSON payloads using dot/bracket path expressions.",
        category="Data & Files",
        parameters_schema={
            "type": "object",
            "required": ["data", "path"],
            "properties": {
                "data": {"description": "JSON string, object, or array."},
                "path": {
                    "type": "string",
                    "description": "Path expression (e.g. '$.users[*].email').",
                },
            },
        },
        sample_args={
            "data": {
                "users": [{"name": "Alice", "role": "admin"}, {"name": "Bob", "role": "user"}]
            },
            "path": "$.users[*].name",
        },
        handler=_tool_json_query,
    ),
    "web_search": BuiltinToolDefinition(
        name="web_search",
        description=(
            "Searches the live web via Tavily for up-to-date answers, summaries, and source URLs. "
            "Choose search_depth='advanced' and max_results=8..10 when the user asks for an "
            "exhaustive, detailed, or multi-aspect answer; use 'basic' for quick factual lookups. "
            "For full article text, follow up with fetch_webpage on the best URLs."
        ),
        category="Web & Network",
        parameters_schema={
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {"type": "string", "description": "Search query keywords."},
                "max_results": {
                    "type": "integer",
                    "default": 5,
                    "description": "Number of results (1-10). Use 8-10 for exhaustive research, 3-5 for quick lookups.",
                },
                "search_depth": {
                    "type": "string",
                    "enum": ["basic", "advanced"],
                    "default": "basic",
                    "description": (
                        "Use 'basic' for simple/quick factual questions; use 'advanced' for "
                        "complex, technical, comparative, or exhaustive/detailed requests."
                    ),
                },
                "topic": {
                    "type": "string",
                    "enum": ["general", "news"],
                    "default": "general",
                    "description": "Search domain ('general' or 'news').",
                },
            },
        },
        sample_args={"query": "Model Context Protocol", "max_results": 3},
        handler=_tool_web_search,
    ),
}


def list_builtin_tools() -> list[dict[str, Any]]:
    """Returns metadata schemas for all registered native builtin tools.

    Returns:
        list[dict[str, Any]]: Serialized list of builtin tool descriptors, each with its
            human documentation under `doc` (None when a tool has none yet).
    """
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "category": tool.category,
            "parameters_schema": tool.parameters_schema,
            "sample_args": tool.sample_args,
            "doc": asdict(doc) if (doc := BUILTIN_TOOL_DOCS.get(tool.name)) else None,
        }
        for tool in BUILTIN_TOOLS_REGISTRY.values()
    ]


async def execute_builtin_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Executes a registered builtin tool by name with timing and error isolation.

    Args:
        name (str): Registered builtin tool identifier.
        arguments (dict[str, Any]): Input arguments dictionary matching parameters_schema.

    Returns:
        dict[str, Any]: Execution envelope containing `ok`, `result`, `error`, and `latency_ms`.
    """
    tool = BUILTIN_TOOLS_REGISTRY.get(name)
    if not tool:
        return {
            "ok": False,
            "result": None,
            "error": f"Unknown builtin tool '{name}'.",
            "latency_ms": 0,
        }

    start_time = time.perf_counter()
    try:
        output = await tool.handler(arguments)
        elapsed_ms = int((time.perf_counter() - start_time) * 1000)
        return {
            "ok": True,
            "result": output,
            "error": None,
            "latency_ms": elapsed_ms,
        }
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - start_time) * 1000)
        return {
            "ok": False,
            "result": None,
            "error": str(exc),
            "latency_ms": elapsed_ms,
        }
