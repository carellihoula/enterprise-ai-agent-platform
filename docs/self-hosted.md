# Self-hosted

Install the platform on your own server. Documents, conversations, traces and provider keys stay in
your infrastructure. This is the main edition of the platform.

The files live in [`deploy/self-hosted/`](../deploy/self-hosted/); its
[README](../deploy/self-hosted/README.md) is the short version of this guide.

## Requirements

- A Linux server with **Docker** and **Docker Compose v2** (`docker compose`).
- **2 CPU and 4 GB of RAM** at least; more if you run local models on the same machine.
- A **domain name** pointing to the server, with ports 80 and 443 open, for automatic HTTPS.
  To try it out, `localhost` works over plain HTTP.

## Install

```bash
git clone https://github.com/carellihoula/enterprise-ai-agent-platform.git
cd enterprise-ai-agent-platform/deploy/self-hosted
./install.sh ai.example.com
```

`install.sh`:

1. creates `.env` from `.env.example` with a random `SECRET_KEY` and database password;
2. downloads the platform images (`SKIP_PULL=1 ./install.sh ...` uses images already on the
   server, for an offline install from `docker load`);
3. starts the stack and waits until the backend is healthy.

Open the address it prints. The first page creates the **administrator account** and the
**organization**. It is shown once: afterwards people join on invitation.

> Keep `.env` private and backed up. `SECRET_KEY` encrypts the provider keys and SSO/email secrets
> stored in the database: without it they cannot be decrypted.

## What runs

| Service | Role |
|---|---|
| `caddy` | Reverse proxy and automatic HTTPS. Serves the app and sends `/api/*` to the backend. |
| `frontend` | The web interface (Next.js). |
| `backend` | The API and the agent runtime (FastAPI). Prepares the database on start. |
| `postgres` | PostgreSQL 16 with pgvector: all data, including knowledge vectors. |
| `redis` | Sessions cache, rate limits and live runs. |

Data lives in Docker volumes: `postgres_data`, `uploads`, `redis_data`, `caddy_data`.

On every start the backend prepares the database: an empty database is installed, an existing one
is upgraded to the current schema. Two backends starting together wait for each other.

## Configure

Day-to-day settings are in the app, under **Settings > Instance** (instance administrators only):

- **System status**: version, database and pgvector, cache, file storage, email and SSO health.
- **Single sign-on**: your OpenID Connect provider (Microsoft Entra ID, Google Workspace, Okta,
  Keycloak...). The page shows the redirect URI to register at the provider, and a button tests
  the provider. You can restrict sign-in to your email domains. People who sign in for the first
  time join the organization as members.
- **Email server**: optional. Without it, invitations and password resets show a link to copy and
  send yourself. A button sends a test email.
- **Accounts**: every account of the instance, with a single-use password reset link (valid 24 h).

Values saved in the app take precedence over `.env`. Secrets are encrypted and only shown masked.

Everything else is in `.env` (see the [configuration reference](configuration.md)). The most
useful variables:

| Variable | Purpose |
|---|---|
| `PUBLIC_URL`, `SITE_ADDRESS` | Where the platform is served. |
| `ALLOW_PUBLIC_SIGNUP` | `false` (default): people join on invitation. |
| `PLATFORM_VERSION` | Image version to run; pin it (for example `0.1.0`) for predictable upgrades. |
| `OLLAMA_BASE_URL` | Local models served by Ollama, for example `http://host.docker.internal:11434`. |
| `SMTP_*`, `OIDC_*`, `AUTH_MODE` | Email and SSO, if you prefer `.env` to the app. |
| `MCP_STDIO_MODE` | Local MCP servers: `disabled` by default (see below). |

After changing `.env`: `docker compose up -d`.

## Use your own PostgreSQL

Remove the `postgres` service from `docker-compose.yml` and set `DATABASE_URL` in `.env`:

```bash
DATABASE_URL=postgresql+psycopg://ai_platform:PASSWORD@db.internal:5432/ai_platform
```

The database must provide:

- **PostgreSQL** (version 16 is the tested one) with the **pgvector** extension, version **0.5 or
  newer** (HNSW indexes). Amazon RDS, Azure Database for PostgreSQL and Google Cloud SQL offer it.
- The right to run `CREATE EXTENSION vector`, or an administrator runs it once.
- The rights to **create schemas and roles** (`CREATEROLE`): spreadsheets uploaded to knowledge
  bases become tables in one schema per workspace, read through a read-only role. On managed
  services the administrator role has it (`rds_superuser` on RDS, `azure_pg_admin` on Azure,
  `cloudsqlsuperuser` on Cloud SQL).

Statements to hand to your database administrator:

```sql
CREATE ROLE ai_platform LOGIN PASSWORD '...' CREATEROLE;
CREATE DATABASE ai_platform OWNER ai_platform;
\c ai_platform
CREATE EXTENSION IF NOT EXISTS vector;
```

## Local models

Run [Ollama](https://ollama.com) on the server (or another machine) and set `OLLAMA_BASE_URL`.
Then, in **Models**, add the Ollama provider. Ollama also serves embeddings for knowledge bases
(for example `bge-m3`), so documents never leave your network. See [models](models.md#local-models).

## Local MCP servers

Remote MCP servers (Streamable HTTP, SSE) work out of the box. Local (stdio) MCP servers run inside
a disposable Docker sandbox, which needs access to the Docker socket. They are disabled by default
(`MCP_STDIO_MODE=disabled`), because giving a container the Docker socket gives it control of the
host. Enable them only if you accept that trade-off; see [tools and MCP](tools-and-mcp.md#sandbox).

## Upgrade

```bash
cd deploy/self-hosted
./backup.sh
docker compose pull
docker compose up -d
```

The backend upgrades the database on start (`docker compose logs backend` shows
"Schema upgraded"). Read the release notes first: they list anything to do by hand. With a pinned
`PLATFORM_VERSION`, change it in `.env` before pulling.

## Backup and restore

`backup.sh` saves the database, the uploaded files and `.env` into `backups/<date>/` (readable by
the owner only) and keeps the 7 most recent. It can run while people use the platform.

```bash
./backup.sh                         # BACKUP_DIR=/mnt/nas ./backup.sh, KEEP=14 ./backup.sh
```

Run it nightly with cron, and copy the `backups` folder to another machine:

```bash
0 2 * * * /opt/ai-platform/deploy/self-hosted/backup.sh >> /var/log/ai-platform-backup.log 2>&1
```

To restore, on the same server or a fresh install (run `install.sh` first, then
`cp backups/<date>/env .env` to get the original secret key back):

```bash
./restore.sh backups/2026-01-31_020000
```

It asks for confirmation, warns when `SECRET_KEY` differs from the backup's, replaces the database
and the files, and restarts the platform.

## Limits of this version

- One backend instance; several replicas behind a load balancer are not supported yet.
- Local (stdio) MCP servers are disabled by default (see above).
- Knowledge vectors are stored with pgvector only.

## Troubleshooting

| Symptom | Check |
|---|---|
| The page does not load | `docker compose ps`: every service `running`, the backend `healthy`. |
| The backend restarts | `docker compose logs backend`: the first lines explain configuration errors (secret key, pgvector, database rights). |
| No HTTPS certificate | The domain must point to the server and ports 80 and 443 must be reachable; `docker compose logs caddy`. |
| Emails are not sent | **Settings > Instance > Email server > Send test email**; without a server, copy the links shown. |
| SSO fails | **Test provider** in **Settings > Instance**; the redirect URI registered at the provider must match the one shown. |
| A provider key "stopped working" after a reinstall | `SECRET_KEY` changed: restore the original `.env`. |
