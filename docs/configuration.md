# Configuration reference

The backend reads its settings from environment variables, or from a `.env` file. Names are case
insensitive. On a self-hosted install, edit `deploy/self-hosted/.env` and run
`docker compose up -d`.

Single sign-on and the email server can also be set in the app (**Settings > Instance**); values
saved there take precedence over the variables below.

## General

| Variable | Default | Description |
|---|---|---|
| `DEPLOYMENT_MODE` | `saas` | `self_hosted` for an installation run by its owner (first-run setup, sign-in page first, instance organization). The self-hosted compose sets it. |
| `ENVIRONMENT` | `development` | Deployment profile. |
| `DEBUG` | `false` | Verbose debugging. |
| `SECRET_KEY` | insecure default | Signs sessions and encrypts stored secrets. **Required** in self-hosted mode (the backend refuses to start with the default or a short key). Never change it on an existing install. |
| `FRONTEND_URL` | `http://localhost:3000` | Public address of the app, used in email links. Self-hosted: `PUBLIC_URL`. |
| `BACKEND_URL` | `http://localhost:8000` | Public address of the API, used for sign-in callbacks. Self-hosted: `PUBLIC_URL`. |
| `API_V1_PREFIX` | `/api/v1` | API path prefix. |
| `NEXT_PUBLIC_DOCS_URL` | `/docs` | Frontend, at build time: where the landing page's documentation links point, for example `https://docs.example.com`. |

## Database, cache and files

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./platform.db` | PostgreSQL with pgvector in any real deployment, for example `postgresql+psycopg://user:password@host:5432/db`. |
| `DATABASE_WAIT_SECONDS` | `60` | How long the container waits at start for the database to accept connections. |
| `REDIS_HOST`, `REDIS_PORT` | `localhost`, `6379` | Redis. Without Redis the backend falls back to an in-memory cache (single process only). |
| `REDIS_URL` | — | Full Redis URL, overrides host and port. |
| `STORAGE_BACKEND` | `local` | `local` (disk) or `s3` (any S3-compatible storage: MinIO, AWS S3...). |
| `CHAT_UPLOADS_DIR` | — | Folder for uploaded files with local storage. |
| `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_BUCKET_NAME`, `S3_REGION`, `S3_USE_SSL` | — | S3 storage settings. |

## Sign-in and accounts

| Variable | Default | Description |
|---|---|---|
| `AUTH_MODE` | `local` | `local` (email and password), `oidc` (SSO only) or `hybrid`. |
| `ALLOW_PUBLIC_SIGNUP` | `true` | Anyone can create an account. Self-hosted default: `false` (invitation only). |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Lifetime of access tokens. |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `14` | Lifetime of sessions (rotating refresh tokens). |
| `COOKIE_SECURE` | `false` | Secure flag on session cookies; `true` behind HTTPS. |
| `RATE_LIMIT_ENABLED` | `true` | Rate limits on sign-in and chat endpoints. |
| `OIDC_ISSUER_URL`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` | — | Enterprise SSO (OpenID Connect). |
| `OIDC_REDIRECT_URI` | derived | Callback URL; defaults to `<BACKEND_URL>/api/v1/auth/oidc/callback`. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | — | "Sign in with Google". |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | — | "Sign in with GitHub". |
| `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_TENANT_ID` | —, —, `common` | "Sign in with Microsoft". |

## Email

| Variable | Default | Description |
|---|---|---|
| `SMTP_HOST` | — | SMTP server. Without it, invitation and reset links are shown to copy. |
| `SMTP_PORT` | `1025` | SMTP port: 587 with STARTTLS for most providers, or 465, which is always encrypted (implicit TLS). |
| `SMTP_USER`, `SMTP_PASSWORD` | — | SMTP login. |
| `SMTP_FROM` | `noreply@enterprise-ai.local` | Sender address. |
| `SMTP_USE_TLS` | `false` | Upgrade the connection with STARTTLS (port 587). Ignored on port 465. Keep it off only for a local test server such as Mailpit. |

## Models and tools

| Variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `MISTRAL_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` | — | Instance-wide fallback keys. Prefer adding keys per workspace in the app (**Models**), where they are encrypted. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server for local models, embeddings and vision. |
| `TOOL_TIMEOUT_SECONDS` | `120` | Time limit of one tool call (5–3600); a slower call fails and the agent adapts. |
| `TAVILY_API_KEY` | — | Enables the `web_search` built-in tool. |
| `MCP_STDIO_MODE` | `catalog` | Local MCP servers: `disabled` (remote only), `catalog` (approved servers in the sandbox image) or `unrestricted` (any command, in the sandbox). Self-hosted default: `disabled`. |

## Knowledge (RAG)

| Variable | Default | Description |
|---|---|---|
| `KNOWLEDGE_CHUNK_TOKENS` | `800` | Target chunk size. |
| `KNOWLEDGE_CHUNK_OVERLAP_TOKENS` | `100` | Overlap between consecutive chunks. |
| `KNOWLEDGE_SEARCH_TOP_K` | `6` | Chunks returned by a search. |
| `KNOWLEDGE_MAX_UPLOAD_BYTES` | `26214400` (25 MB) | Maximum size of one file. |
| `KNOWLEDGE_EMBEDDING_BATCH_SIZE` | `50` | Chunks embedded per provider request. |
| `KNOWLEDGE_TABLE_ROWS_PER_CHUNK` | `20` | Spreadsheet rows grouped into one embedded chunk. |
| `KNOWLEDGE_MAX_EMBEDDED_ROWS` | `5000` | Above this, spreadsheet rows are queried with SQL only, not embedded. |
| `KNOWLEDGE_MARKDOWN_MIN_SECTION_TOKENS` | `50` | Smaller Markdown sections merge with their sibling. |
| `KNOWLEDGE_VISION_LANGUAGE` | `French` | Language of page descriptions written by the vision model. |
| `KNOWLEDGE_MAX_VISUAL_PAGES` | `50` | PDF pages sent to the vision model per document. |
| `KNOWLEDGE_VISION_CONCURRENCY` | `2` | Simultaneous vision calls per ingestion. |
| `KNOWLEDGE_VISION_CACHE_TTL_DAYS` | `30` | Days an unused page description stays cached. |
| `KNOWLEDGE_IMAGE_AREA_RATIO`, `KNOWLEDGE_MIN_VECTOR_PATHS`, `KNOWLEDGE_VECTOR_AREA_RATIO`, `KNOWLEDGE_SCANNED_TEXT_CHARS` | `0.08`, `30`, `0.08`, `50` | Thresholds that decide which PDF pages are visual (images, charts, scans). |
| `KNOWLEDGE_DETECTION_DRY_RUN` | `false` | Log visual pages without calling the vision model, to tune the thresholds. |

## Observability

| Variable | Default | Description |
|---|---|---|
| `TELEMETRY_ENABLED` | `true` | Record traces (runs, model calls, tools) for the in-app trace view. Nothing is sent outside unless an exporter is set. |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | — | Self-hosted only: also export traces to your own tool (OTLP/HTTP), for example `http://collector:4318`. Initial value of **Settings > Instance > Observability export**, ignored once that section is saved. See [observability](observability.md#export-to-your-own-tools). |
| `OTEL_EXPORTER_OTLP_HEADERS` | — | Headers for the exporter, as `key=value,key2=value2`. |
| `OTEL_EXPORT_CONTENT` | `false` | Self-hosted only: also export prompts, answers and tool inputs and outputs, with secrets and emails masked. Never stored in the in-app trace view. See [observability](observability.md#prompts-and-answers). |
| `OTEL_SERVICE_NAME` | `enterprise-ai-agent-platform` | Service name in exported traces. |

## Self-hosted only (`deploy/self-hosted/.env`)

| Variable | Description |
|---|---|
| `PUBLIC_URL` | Address people open; sets `FRONTEND_URL` and `BACKEND_URL`. |
| `SITE_ADDRESS` | What Caddy serves: your domain (automatic HTTPS) or `:80`. |
| `HTTP_PORT` | Host port for HTTP (default 80). |
| `PLATFORM_VERSION` | Image version (`latest` or a pinned version). |
| `IMAGE_REGISTRY` | Where images are pulled from. |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Bundled database credentials (password generated by `install.sh`). |
