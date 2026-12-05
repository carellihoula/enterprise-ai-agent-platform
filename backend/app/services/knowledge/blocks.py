"""Format-independent structural blocks produced by the document parsers.

Parsers for PDF, Markdown and ODT all emit ``Block`` objects. Keeping one intermediate
representation means the chunking rules (sections, atomic tables and code, heading context)
are implemented once and behave identically for every format.
"""

import math
from dataclasses import dataclass, field
from typing import Literal

BlockKind = Literal["heading", "text", "code", "list", "table", "quote"]

# [Atomic Blocks] These kinds must never be cut in the middle when chunking
ATOMIC_KINDS: frozenset[str] = frozenset({"code", "list", "table", "quote"})


@dataclass
class Block:
    """One structural element of a document.

    Attributes:
        kind (BlockKind): Structural type of the block.
        text (str): Markdown source of the block (heading text without ``#`` for headings).
        level (int): Heading level from 1 to 6; 0 for non-heading blocks.
        page (int | None): 1-based page number for paginated formats, else None.
        table_header (list[str]): Markdown header and separator lines for table blocks.
        table_rows (list[str]): Markdown body rows for table blocks.
    """

    kind: BlockKind
    text: str
    level: int = 0
    page: int | None = None
    table_header: list[str] = field(default_factory=list)
    table_rows: list[str] = field(default_factory=list)


def estimate_tokens(text: str) -> int:
    """Estimates the token count of a text without a tokenizer download.

    A fixed ratio of four characters per token is close enough for chunk sizing with
    multilingual embedding models, and avoids fetching tokenizer files at runtime, which would
    break offline and self-hosted installations.

    Args:
        text (str): Text to measure.

    Returns:
        int: Estimated number of tokens (0 for empty text).
    """
    return math.ceil(len(text) / 4) if text else 0


def table_block_from_markdown_lines(lines: list[str], page: int | None = None) -> Block:
    """Builds a table block from Markdown pipe-table lines.

    Args:
        lines (list[str]): Table lines; the first two are the header and the separator.
        page (int | None): Page on which the table appears, if known.

    Returns:
        Block: Table block with its header and rows split for row-wise chunking.
    """
    clean = [line.rstrip() for line in lines if line.strip()]
    header = clean[:2]
    rows = clean[2:]
    return Block(
        kind="table",
        text="\n".join(clean),
        page=page,
        table_header=header,
        table_rows=rows,
    )
