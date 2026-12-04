"""Knowledge base services: document parsing, chunking, embeddings, indexing and retrieval.

Every supported format is first turned into a flat list of structural blocks (headings,
paragraphs, code, lists, tables). A single section-aware chunker then turns those blocks into
self-contained chunks that always carry their context (file, heading path, page), so PDF,
Markdown and ODT files follow exactly the same chunking rules.
"""
