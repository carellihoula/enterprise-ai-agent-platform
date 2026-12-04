"""Markdown to structural blocks, using a real CommonMark parser.

A regex on ``#`` would mistake comments inside code blocks for headings; ``markdown-it-py``
gives top-level block tokens with their source line ranges, so headings, fenced code, lists
and tables are recognised exactly as a Markdown renderer would.
"""

import re
from typing import Any

import yaml
from markdown_it import MarkdownIt
from markdown_it.token import Token

from app.services.knowledge.blocks import Block, BlockKind, table_block_from_markdown_lines

_FRONT_MATTER_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|\Z)", re.S)
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)|!\[([^\]]*)\]\[[^\]]*\]")

_BLOCK_KIND_BY_TOKEN: dict[str, BlockKind] = {
    "paragraph_open": "text",
    "bullet_list_open": "list",
    "ordered_list_open": "list",
    "blockquote_open": "quote",
    "table_open": "table",
    "fence": "code",
    "code_block": "code",
    "html_block": "text",
}


def split_front_matter(markdown: str) -> tuple[dict[str, Any], str]:
    """Separates a leading YAML front-matter block from the Markdown body.

    Args:
        markdown (str): Raw Markdown document.

    Returns:
        tuple[dict[str, Any], str]: Parsed metadata (empty when absent or invalid) and body.
    """
    match = _FRONT_MATTER_RE.match(markdown)
    if not match:
        return {}, markdown
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        # [Resilience] A malformed front matter is kept as normal text rather than failing ingestion
        return {}, markdown
    if not isinstance(data, dict):
        return {}, markdown
    return {str(key): value for key, value in data.items()}, markdown[match.end() :]


def _replace_images(text: str) -> str:
    """Keeps only the alternative text of images, since remote images are not fetched.

    Args:
        text (str): Markdown fragment.

    Returns:
        str: Fragment with images replaced by ``Image: <alt>``.
    """

    def _alt(match: re.Match[str]) -> str:
        alt = (match.group(1) or match.group(2) or "").strip()
        return f"Image: {alt}" if alt else ""

    return _IMAGE_RE.sub(_alt, text)


def _inline_plain_text(token: Token) -> str:
    """Flattens an inline token into plain text for heading titles.

    Args:
        token (Token): Inline token following a heading opener.

    Returns:
        str: Heading text without Markdown emphasis or link syntax.
    """
    if not token.children:
        return token.content.strip()
    parts = [
        child.content
        for child in token.children
        if child.type in {"text", "code_inline", "softbreak", "hardbreak"}
    ]
    return " ".join("".join(parts).split())


def parse_markdown(markdown: str) -> tuple[list[Block], dict[str, Any]]:
    """Parses a Markdown document into ordered blocks.

    Args:
        markdown (str): Raw Markdown text.

    Returns:
        tuple[list[Block], dict[str, Any]]: Document blocks and front-matter metadata.
    """
    metadata, body = split_front_matter(markdown.replace("\r\n", "\n"))
    lines = body.split("\n")
    tokens = MarkdownIt("commonmark").enable("table").parse(body)
    blocks: list[Block] = []

    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        # [Top Level Only] Nested tokens belong to the list, quote or table that contains them
        if token.level != 0 or token.map is None:
            continue
        start, end = token.map
        if token.type == "heading_open":
            inline = tokens[index] if index < len(tokens) else None
            title = _inline_plain_text(inline) if inline is not None else ""
            if title:
                blocks.append(Block(kind="heading", text=title, level=int(token.tag[1])))
            continue
        kind = _BLOCK_KIND_BY_TOKEN.get(token.type)
        if kind is None:
            continue
        source = "\n".join(lines[start:end]).strip("\n")
        if not source.strip():
            continue
        if kind == "table":
            blocks.append(table_block_from_markdown_lines(_replace_images(source).split("\n")))
        elif kind == "code":
            blocks.append(Block(kind="code", text=source))
        else:
            text = _replace_images(source).strip()
            if text:
                blocks.append(Block(kind=kind, text=text))
    return blocks, metadata
