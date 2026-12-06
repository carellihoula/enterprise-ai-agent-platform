# Knowledge (RAG)

Knowledge bases let an agent answer from your documents. They are attached to an agent and belong
to its workspace: a search never returns documents from another workspace.

## Supported files

| Type | How it is processed |
|---|---|
| **PDF** | Text is extracted page by page. Pages that are mostly images, charts or scans are detected and described by a vision model, so their content becomes searchable too. |
| **Markdown** | Split along its headings, so each chunk keeps its section. |
| **ODT** | Converted to Markdown, then processed the same way. |
| **CSV, Excel (`.xlsx`, `.xls`)** | Each table becomes a real **SQL table** (see below), and its rows are also embedded for search. |

Files are limited to 25 MB each by default (`KNOWLEDGE_MAX_UPLOAD_BYTES`).

## How search works

1. **Chunking**: documents are split into chunks of about 800 tokens with some overlap.
2. **Embedding**: each chunk becomes a vector with the embedding model of the knowledge base.
3. **Storage**: vectors are stored in PostgreSQL with pgvector, with an HNSW index.
4. **Indexing is incremental**: re-uploading a document only re-embeds the chunks that changed.
5. **At answer time**, the agent calls the `search_knowledge` tool with its own query and gets the
   closest chunks with their file name, page or sheet, so it can cite its sources.

## Spreadsheets are queried, not guessed

Language models are bad at reading numbers out of text. When you upload a CSV or Excel file, each
table becomes a SQL table in a schema of your workspace. The agent uses the `query_tables` tool to
run **read-only** SQL on it: totals, averages and filters are computed by the database.

The query runs under a role that can only read the workspace's own tables. Statements that modify
data are refused.

## Embedding models

| Provider | Notes |
|---|---|
| **Google Gemini** | Free tier; 768-dimension vectors. |
| **OpenAI** | `text-embedding-3` models. |
| **Mistral** | Mistral embeddings. |
| **Ollama** | Local, for example `bge-m3` (1024 dimensions): documents never leave your network. |
| **OpenAI-compatible endpoint** | Any compatible embedding server. |

The embedding model is chosen when the knowledge base is created. Changing it later requires
re-indexing the documents.

## Visual pages

For PDFs, pages likely to carry information as images (photos, charts, scans) are sent to a
**vision model** that writes a description in `KNOWLEDGE_VISION_LANGUAGE`. Descriptions are cached.
Thresholds and limits are in the [configuration reference](configuration.md#knowledge-rag);
`KNOWLEDGE_DETECTION_DRY_RUN=true` logs which pages would be sent, without calling the model.

## Where the data lives

Everything (documents' metadata, chunks, vectors, spreadsheet tables) is in the platform's
PostgreSQL database; uploaded files are in its file storage. On a self-hosted install that is your
database and your volumes. Support for other vector databases (Qdrant first) is planned.
