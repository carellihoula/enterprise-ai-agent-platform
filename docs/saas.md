# Hosted version (SaaS)

The hosted version runs the same platform for individuals and small teams. Its main purpose is to
let people **discover the product without installing anything**. Companies that need their data on
their own infrastructure should use the [self-hosted edition](self-hosted.md).

## How it differs from self-hosted

| | Hosted | Self-hosted |
|---|---|---|
| Who runs the servers | The platform operator | You |
| Database, vectors, files | Managed by the operator | Your PostgreSQL, your volumes |
| Model keys | **Yours**: you bring your own key | Yours |
| Sign-up | Open, with email verification | On invitation by default |
| Home page | Product page, then sign-in | Straight to sign-in |
| Workspace | A personal workspace on sign-up; create team workspaces and invite people | One organization created at setup |
| Single sign-on | Google, GitHub and Microsoft sign-in when the operator enables them | Your own OIDC provider |
| Local (stdio) MCP servers | Approved catalog servers only, in a sandbox | Disabled by default; can be opened up |

## Bring your own key

The hosted version does not include model usage: you add your own provider key in **Models**, and
your provider bills you directly.

- **Free options**: Google Gemini (chat and embeddings), Groq and OpenRouter's free models let you
  try everything at no cost.
- **Create a dedicated key** for the platform, with a **spending limit** at your provider. You can
  revoke it at any time without affecting your other uses.
- **Knowledge bases need an embedding model too**: Gemini, OpenAI or Mistral keys work for that.
- Keys are stored **encrypted** and never shown again in full.

## Fair use

To keep the service sustainable, the operator may limit the number of agents, the size and number
of documents, and remove workspaces left inactive for a long time. Export what you need to keep.

## Operating a hosted instance

The hosted version is the same code as self-hosted, with `DEPLOYMENT_MODE=saas` (the default).
Things the operator configures:

- `ALLOW_PUBLIC_SIGNUP=true`, an SMTP server for verification emails, and optionally
  `GOOGLE_*`, `GITHUB_*`, `MICROSOFT_*` for social sign-in.
- `MCP_STDIO_MODE=catalog`: only approved MCP servers, pinned in the sandbox image.
- Rate limits stay enabled (`RATE_LIMIT_ENABLED=true`).
- Object storage for uploads (`STORAGE_BACKEND=s3` with any S3-compatible service).
- The public documentation on `docs.<domain>`: point the subdomain at the frontend, which serves
  the docs pages for any host starting with `docs.`, and build the frontend with
  `NEXT_PUBLIC_DOCS_URL=https://docs.<domain>` so the landing page links to it.

See the [configuration reference](configuration.md) for every variable.
