"""Section-aware chunker shared by every document format.

Rules implemented here:

* A section runs from a heading to the next heading; its heading path is the breadcrumb of
  all enclosing headings.
* A tiny section is merged into the following section with the same parent, keeping both
  headings.
* A long section is packed into chunks at block boundaries. Code, lists and quotes are never
  cut; tables are split by rows with their header repeated; long prose is split at paragraph,
  then sentence boundaries with LangChain's recursive splitter.
* Every chunk starts with its context (file, section path, page range) because it is embedded
  and later read in isolation.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.services.knowledge.blocks import Block, estimate_tokens

# [Header Budget] Tokens reserved for the context header written at the top of every chunk
_HEADER_RESERVE_TOKENS = 60
# [Oversized Atomic Blocks] A code block or list larger than this many chunk budgets is split by
# lines anyway, because embedding APIs reject or silently truncate very long inputs
_ATOMIC_HARD_LIMIT_FACTOR = 3
_SENTENCE_END_RE = re.compile(r"(?<=[.!?…])\s+")


@dataclass
class ChunkingOptions:
    """Tunable chunk sizes.

    Attributes:
        chunk_tokens (int): Target maximum chunk size in tokens.
        overlap_tokens (int): Overlap carried between consecutive chunks of continuous text.
        min_section_tokens (int): Sections smaller than this merge with their next sibling.
    """

    chunk_tokens: int = 800
    overlap_tokens: int = 100
    min_section_tokens: int = 50


@dataclass
class ChunkDraft:
    """A chunk ready to be embedded.

    Attributes:
        text (str): Full chunk text, context header included.
        heading_path (list[str]): Breadcrumb of enclosing headings.
        page_start (int | None): First page covered, for paginated formats.
        page_end (int | None): Last page covered, for paginated formats.
        chunk_type (str): Chunk category stored with the vector.
        extra (dict[str, Any]): Additional metadata (sheet name, row range, ...).
    """

    text: str
    heading_path: list[str]
    page_start: int | None = None
    page_end: int | None = None
    chunk_type: str = "text"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class _Section:
    """Blocks between two headings, with the breadcrumb that locates them."""

    path: list[str]
    blocks: list[Block]


@dataclass
class _Unit:
    """Smallest packable piece of a section after oversized blocks are split."""

    text: str
    page: int | None
    kind: str
    source_id: int


def build_context_header(
    filename: str,
    heading_path: list[str],
    page_start: int | None = None,
    page_end: int | None = None,
    document_title: str | None = None,
) -> str:
    """Builds the context lines placed at the top of every chunk.

    Args:
        filename (str): Source file name.
        heading_path (list[str]): Breadcrumb of enclosing headings.
        page_start (int | None): First page covered by the chunk.
        page_end (int | None): Last page covered by the chunk.
        document_title (str | None): Title declared in the document metadata, if any.

    Returns:
        str: Context header lines joined with newlines.
    """
    lines = [f"File: {filename}"]
    if document_title:
        lines.append(f"Document title: {document_title}")
    if heading_path:
        lines.append(f"Section: {' > '.join(heading_path)}")
    if page_start is not None:
        if page_end is not None and page_end != page_start:
            lines.append(f"Pages: {page_start}-{page_end}")
        else:
            lines.append(f"Page: {page_start}")
    return "\n".join(lines)


def _build_sections(blocks: list[Block]) -> list[_Section]:
    """Groups blocks into sections delimited by headings.

    Args:
        blocks (list[Block]): Ordered document blocks.

    Returns:
        list[_Section]: Sections that contain at least one content block.
    """
    sections: list[_Section] = []
    stack: list[tuple[int, str]] = []
    current = _Section(path=[], blocks=[])
    for block in blocks:
        if block.kind == "heading":
            if current.blocks:
                sections.append(current)
            while stack and stack[-1][0] >= block.level:
                stack.pop()
            stack.append((block.level, block.text))
            current = _Section(path=[title for _, title in stack], blocks=[])
        else:
            current.blocks.append(block)
    if current.blocks:
        sections.append(current)
    return sections


def _section_tokens(section: _Section) -> int:
    """Measures the content size of a section.

    Args:
        section (_Section): Section to measure.

    Returns:
        int: Estimated token count of all its blocks.
    """
    return sum(estimate_tokens(block.text) for block in section.blocks)


def _merge_small_sections(sections: list[_Section], min_tokens: int) -> list[_Section]:
    """Merges tiny sections into their next sibling so no chunk is a lone heading and one line.

    Args:
        sections (list[_Section]): Sections in document order.
        min_tokens (int): Size under which a section is merged forward.

    Returns:
        list[_Section]: Sections after merging.
    """
    sections = list(sections)
    if len(sections) > 1 and not sections[0].path and _section_tokens(sections[0]) < min_tokens:
        # [Preamble] A short text before the first heading (running header, document label)
        # carries no meaning alone; it is kept as a lead-in of the first titled section
        sections[1] = _Section(
            path=sections[1].path, blocks=[*sections[0].blocks, *sections[1].blocks]
        )
        sections = sections[1:]
    merged: list[_Section] = []
    index = 0
    while index < len(sections):
        current = _Section(path=list(sections[index].path), blocks=list(sections[index].blocks))
        index += 1
        while (
            _section_tokens(current) < min_tokens
            and index < len(sections)
            and current.path
            and sections[index].path[:-1] == current.path[:-1]
            and len(sections[index].path) == len(current.path)
        ):
            sibling = sections[index]
            # [Keep Both Titles] The sibling title becomes an inline heading inside the merged text
            level = min(len(sibling.path), 6)
            current.blocks.append(
                Block(kind="heading", text=sibling.path[-1], level=level, page=_first_page(sibling))
            )
            current.blocks.extend(sibling.blocks)
            index += 1
        merged.append(current)
    return merged


def _first_page(section: _Section) -> int | None:
    """Returns the first known page of a section.

    Args:
        section (_Section): Section to inspect.

    Returns:
        int | None: First page number, or None for non-paginated formats.
    """
    return next((block.page for block in section.blocks if block.page is not None), None)


def _split_table(block: Block, budget: int) -> list[str]:
    """Splits a table into row groups that each repeat the header lines.

    Args:
        block (Block): Table block.
        budget (int): Maximum tokens per group.

    Returns:
        list[str]: Markdown table fragments.
    """
    header = "\n".join(block.table_header)
    header_tokens = estimate_tokens(header)
    groups: list[str] = []
    rows: list[str] = []
    size = header_tokens
    for row in block.table_rows:
        row_tokens = estimate_tokens(row) + 1
        if rows and size + row_tokens > budget:
            groups.append("\n".join([header, *rows]))
            rows, size = [], header_tokens
        rows.append(row)
        size += row_tokens
    if rows or not groups:
        groups.append("\n".join([header, *rows]))
    return groups


def _split_lines(text: str, budget: int) -> list[str]:
    """Splits an oversized code block or list at line boundaries.

    Args:
        text (str): Block source.
        budget (int): Maximum tokens per fragment.

    Returns:
        list[str]: Fragments that never cut a line.
    """
    fragments: list[str] = []
    lines: list[str] = []
    size = 0
    for line in text.splitlines():
        line_tokens = estimate_tokens(line) + 1
        if lines and size + line_tokens > budget:
            fragments.append("\n".join(lines))
            lines, size = [], 0
        lines.append(line)
        size += line_tokens
    if lines:
        fragments.append("\n".join(lines))
    return fragments


def _to_units(blocks: list[Block], budget: int, overlap: int) -> list[_Unit]:
    """Turns section blocks into packable units, splitting only what cannot fit.

    Args:
        blocks (list[Block]): Section content blocks.
        budget (int): Token budget available for chunk content.
        overlap (int): Overlap used when prose must be split.

    Returns:
        list[_Unit]: Units in document order.
    """
    prose_splitter = RecursiveCharacterTextSplitter(
        chunk_size=budget,
        chunk_overlap=min(overlap, budget // 2),
        length_function=estimate_tokens,
        # [Boundaries] Paragraphs first, then lines, then sentences; never mid-sentence if avoidable
        separators=["\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " "],
        keep_separator="end",
    )
    units: list[_Unit] = []
    for source_id, block in enumerate(blocks):
        text = f"{'#' * block.level} {block.text}" if block.kind == "heading" else block.text
        tokens = estimate_tokens(text)
        if tokens <= budget:
            units.append(_Unit(text=text, page=block.page, kind=block.kind, source_id=source_id))
        elif block.kind == "table" and block.table_rows:
            for fragment in _split_table(block, budget):
                units.append(
                    _Unit(text=fragment, page=block.page, kind="table", source_id=source_id)
                )
        elif block.kind in {"code", "list", "quote"}:
            if tokens <= budget * _ATOMIC_HARD_LIMIT_FACTOR:
                # [Atomic] Slightly oversized structural blocks stay whole as their own chunk
                units.append(
                    _Unit(text=text, page=block.page, kind=block.kind, source_id=source_id)
                )
            else:
                for fragment in _split_lines(text, budget):
                    units.append(
                        _Unit(text=fragment, page=block.page, kind=block.kind, source_id=source_id)
                    )
        else:
            for fragment in prose_splitter.split_text(text):
                units.append(
                    _Unit(text=fragment.strip(), page=block.page, kind="text", source_id=source_id)
                )
    return units


def _overlap_tail(text: str, overlap_tokens: int) -> str:
    """Returns the last whole sentences of a text that fit in the overlap budget.

    Args:
        text (str): Previous prose unit.
        overlap_tokens (int): Overlap budget.

    Returns:
        str: Trailing sentences, or an empty string when even one sentence is too long.
    """
    if overlap_tokens <= 0:
        return ""
    sentences = [s for s in _SENTENCE_END_RE.split(text.strip()) if s]
    tail: list[str] = []
    size = 0
    for sentence in reversed(sentences):
        sentence_tokens = estimate_tokens(sentence) + 1
        if size + sentence_tokens > overlap_tokens:
            break
        tail.insert(0, sentence)
        size += sentence_tokens
    # [No Duplicate Chunk] Carrying over the whole unit would just duplicate it
    if len(tail) == len(sentences):
        return ""
    return " ".join(tail)


def chunk_blocks(
    blocks: list[Block],
    filename: str,
    options: ChunkingOptions,
    document_title: str | None = None,
) -> list[ChunkDraft]:
    """Chunks document blocks section by section.

    Args:
        blocks (list[Block]): Ordered document blocks from any parser.
        filename (str): Source file name written into every chunk header.
        options (ChunkingOptions): Chunk size, overlap and merge thresholds.
        document_title (str | None): Optional title from document metadata.

    Returns:
        list[ChunkDraft]: Self-contained chunks in document order.
    """
    budget = max(options.chunk_tokens - _HEADER_RESERVE_TOKENS, 50)
    sections = _merge_small_sections(_build_sections(blocks), options.min_section_tokens)
    drafts: list[ChunkDraft] = []

    for section in sections:
        units = _to_units(section.blocks, budget, options.overlap_tokens)
        current: list[_Unit] = []
        size = 0

        def flush(units_in_chunk: list[_Unit], path: list[str]) -> None:
            """Emits one chunk from the accumulated units.

            Args:
                units_in_chunk (list[_Unit]): Units forming the chunk body.
                path (list[str]): Heading breadcrumb of the section.
            """
            pages = [unit.page for unit in units_in_chunk if unit.page is not None]
            page_start = min(pages) if pages else None
            page_end = max(pages) if pages else None
            header = build_context_header(filename, path, page_start, page_end, document_title)
            body = "\n\n".join(unit.text for unit in units_in_chunk if unit.text)
            drafts.append(
                ChunkDraft(
                    text=f"{header}\n\n{body}",
                    heading_path=list(path),
                    page_start=page_start,
                    page_end=page_end,
                )
            )

        for unit in units:
            unit_tokens = estimate_tokens(unit.text) + 2
            if current and size + unit_tokens > budget:
                previous = current[-1]
                flush(current, section.path)
                current, size = [], 0
                # [Continuity] Carry the end of the previous paragraph into the next chunk
                if (
                    previous.kind == "text"
                    and unit.kind == "text"
                    and previous.source_id != unit.source_id
                ):
                    tail = _overlap_tail(previous.text, options.overlap_tokens)
                    if tail:
                        current.append(
                            _Unit(text=tail, page=previous.page, kind="text", source_id=-1)
                        )
                        size = estimate_tokens(tail) + 2
            current.append(unit)
            size += unit_tokens
        if current:
            flush(current, section.path)

    return drafts


def heading_paths_by_page(blocks: list[Block]) -> dict[int, list[str]]:
    """Returns the heading breadcrumb in force on each page of a paginated document.

    A page takes the breadcrumb of its last heading, or the one carried over from earlier
    pages when it has none, so that visual content gets its context even when the page holds
    nothing but a title and a chart.

    Args:
        blocks (list[Block]): Ordered document blocks with page numbers.

    Returns:
        dict[int, list[str]]: Breadcrumb by page number.
    """
    stack: list[tuple[int, str]] = []
    paths: dict[int, list[str]] = {}
    for block in blocks:
        if block.page is None:
            continue
        if block.kind == "heading":
            while stack and stack[-1][0] >= block.level:
                stack.pop()
            stack.append((block.level, block.text))
        paths[block.page] = [title for _, title in stack]
    return paths


def visual_description_chunks(
    filename: str,
    descriptions: list[Any],
    page_paths: dict[int, list[str]],
    options: ChunkingOptions,
    vision_model: str,
) -> list[ChunkDraft]:
    """Turns page descriptions from a vision model into extra, self-contained chunks.

    Each description is attached to its page and inherits the heading path in force on that
    page, so it is retrieved in the right context; long descriptions are split at
    paragraph and sentence boundaries.

    Args:
        filename (str): Source file name.
        descriptions (list[Any]): ``PageDescription`` results (``page`` and ``text``).
        page_paths (dict[int, list[str]]): Heading breadcrumb by page number.
        options (ChunkingOptions): Chunk size and overlap.
        vision_model (str): ``provider/model`` that wrote the descriptions.

    Returns:
        list[ChunkDraft]: One or more ``visual_description`` chunks per described page.
    """
    budget = max(options.chunk_tokens - _HEADER_RESERVE_TOKENS, 50)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=budget,
        chunk_overlap=min(options.overlap_tokens, budget // 2),
        length_function=estimate_tokens,
        separators=["\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " "],
        keep_separator="end",
    )
    drafts: list[ChunkDraft] = []
    for description in descriptions:
        if not description.text:
            continue
        page = int(description.page)
        # [Carry Over] A page with no block of its own inherits the closest earlier breadcrumb
        previous = [number for number in page_paths if number <= page]
        path = page_paths[max(previous)] if previous else []
        header = build_context_header(filename, path, page, page)
        header += "\nContent: visual description of the page (charts, tables, images)"
        for part in splitter.split_text(description.text):
            drafts.append(
                ChunkDraft(
                    text=f"{header}\n\n{part.strip()}",
                    heading_path=list(path),
                    page_start=page,
                    page_end=page,
                    chunk_type="visual_description",
                    extra={"vision_model": vision_model},
                )
            )
    return drafts
