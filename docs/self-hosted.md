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

One command, on the server (from version 0.2.0):

```bash
curl -fsSL https://github.com/carellihoula/enterprise-ai-agent-platform/releases/latest/download/get.sh | bash
```

It downloads the release bundle (`docker-compose.yml`, `Caddyfile`, scripts), checks its SHA-256,
unpacks it into `/opt/ai-platform` (or `~/ai-platform` without write access to `/opt`; set
`AI_PLATFORM_DIR` to choose), then runs `install.sh`, which asks three questions:

1. **Address**: a domain name such as `ai.example.com`, or `localhost` to try it;
2. **HTTPS**: Let's Encrypt (public domain), your company's certificate, or the platform's own
   authority (tests). See [HTTPS and networks](#https-and-networks);
3. **Database**: the included PostgreSQL, or your own server. For your own, it asks host, port,
   database, user and password, then tests the connection with the
   [doctor](#troubleshooting) before starting, and asks again if something is wrong.

`install.sh` then creates `.env` with a random `SECRET_KEY` and database password, downloads the
images, starts the stack and waits until the backend is healthy.

Unattended install: give the answers in advance, no question is asked without a terminal:

```bash
curl -fsSL https://github.com/carellihoula/enterprise-ai-agent-platform/releases/latest/download/get.sh | HTTPS_MODE=auto bash -s -- ai.example.com
curl -fsSL https://github.com/carellihoula/enterprise-ai-agent-platform/releases/latest/download/get.sh \
  | DATABASE_URL='postgresql+psycopg://ai_platform:PASSWORD@db.internal:5432/ai_platform' bash -s -- ai.example.com
```

A specific release: `AI_PLATFORM_VERSION=0.2.0`. Without internet access on the server, copy the
release bundle (`ai-platform-<version>.tar.gz` on the releases page) and the images
(`docker save` / `docker load`), unpack it and run `SKIP_PULL=1 ./install.sh ai.example.com`.
From a clone of the repository, `deploy/self-hosted/install.sh` works the same way.

Open the address it prints. The first page creates the **administrator account** and the
**organization**. It asks for the **setup code** printed at the end of the installation, so that
nobody who reaches the address before you can take over the instance. Lost it? On the server:
`docker compose logs backend | grep "Setup code"`. The page is shown once: afterwards people join
on invitation.

The home page then lists what is left to set up (a model provider, the email server, single
sign-on, your team), each with a button to the page where it is done. It disappears once done,
or when you hide it.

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
| `HTTPS_MODE`, `TRUSTED_PROXIES` | Certificates and reverse proxies: see [HTTPS and networks](#https-and-networks). |
| `ALLOW_PUBLIC_SIGNUP` | `false` (default): people join on invitation. |
| `PLATFORM_VERSION` | Image version to run; pin it (for example `0.1.0`) for predictable upgrades. |
| `OLLAMA_BASE_URL` | Local models served by Ollama, for example `http://host.docker.internal:11434`. |
| `SMTP_*`, `OIDC_*`, `AUTH_MODE` | Email and SSO, if you prefer `.env` to the app. |
| `MCP_STDIO_MODE` | Local MCP servers: `disabled` by default (see below). |

After changing `.env`: `docker compose up -d`.

## HTTPS and networks

`HTTPS_MODE` in `.env` decides where the HTTPS certificate comes from. Pick the case that matches
how people reach the platform.

| Case | `SITE_ADDRESS` | `HTTPS_MODE` | Certificate |
|---|---|---|---|
| Reachable from the Internet | your domain | `auto` (default) | Let's Encrypt, obtained and renewed by Caddy |
| Internal network or VPN only | your internal domain | `certificate` | Your company's certificate |
| Quick test on an internal network | your internal domain | `internal` | Caddy's own authority (browsers warn) |
| Behind your own reverse proxy | `:80` | (ignored) | Handled by your proxy |

After changing `.env`: `docker compose up -d`.

### Internal network: your company's certificate

Let's Encrypt has to reach the server from the Internet, so it cannot issue a certificate for a
platform only reachable inside your network. Use the certificate your IT team issues instead:

1. Put two PEM files in `deploy/self-hosted/certs/`:
   - `cert.pem`: the server certificate, **followed by its intermediate certificates**;
   - `key.pem`: its private key, **not protected by a passphrase**.
2. Install with the mode, or set it in an existing `.env`:

   ```bash
   HTTPS_MODE=certificate ./install.sh ai.corp.internal
   ```

The certificate must name the domain you install on. `certs/` is ignored by Git, and the files are
mounted read-only into Caddy. When you renew the certificate, replace the two files and run
`docker compose restart caddy`.

`HTTPS_MODE=internal` gives HTTPS without any file, with a certificate from Caddy's own authority.
Browsers show a warning until that authority's root certificate is trusted on each computer
(`docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt .`). Use it to test, not
for production.

### Behind your own reverse proxy

Many companies put applications behind a reverse proxy or load balancer that handles HTTPS: Nginx,
F5, HAProxy, AWS ALB, Azure Application Gateway. The platform then serves plain HTTP to that proxy.

In `.env`:

```bash
PUBLIC_URL=https://ai.example.com   # the address people open, with https
SITE_ADDRESS=:80                    # Caddy serves plain HTTP to your proxy
COOKIE_SECURE=true                  # people still use HTTPS
HTTP_PORT=8080                      # port your proxy forwards to (optional)
TRUSTED_PROXIES=10.0.0.5/32         # your proxy's address or range
```

Your proxy forwards everything (both `/` and `/api`) to that port, and must:

- **Not buffer responses.** Agent answers are streamed as server-sent events; a buffering proxy
  delivers them all at once at the end, or never.
- **Keep idle connections at least 60 seconds.** The platform sends a keep-alive every 15 seconds
  while an agent works, so common defaults are enough; do not go lower.
- **Send `X-Forwarded-For` with the real client address** and `X-Forwarded-Proto: https`.
  Set the client address itself rather than appending to a header the browser sent, so it
  cannot be forged.

`TRUSTED_PROXIES` matters: without it, the platform sees every person as your proxy's address.
Audit entries then show the wrong IP, and rate limits treat the whole company as one user.
Only list your proxies: any address in that list can claim to be someone else.

Nginx example:

```nginx
server {
    listen 443 ssl;
    server_name ai.example.com;
    # ssl_certificate and ssl_certificate_key as usual

    client_max_body_size 50m;              # uploaded documents

    location / {
        proxy_pass http://platform-host:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto https;
        proxy_buffering off;               # streamed answers
        proxy_read_timeout 3600s;
    }
}
```

On other proxies, look for the same settings: response buffering off (Azure Application Gateway,
F5 "response chunking"), idle timeout of 60 seconds or more (AWS ALB: 60 by default), and
`X-Forwarded-For` insertion.

## Documentation on your instance

Every instance serves this documentation at `/docs` (for example `https://ai.example.com/docs`),
so your users can read it without internet access. The pages are built into the frontend image
from the `docs/` folder of the release.

To serve it on its own subdomain as well, point `docs.<your domain>` at the server and list both
names in `SITE_ADDRESS`:

```bash
SITE_ADDRESS="ai.example.com, docs.ai.example.com"
```

A request to `docs.ai.example.com/agents` then shows the agents page.

## Use your own PostgreSQL

Set these two lines in `.env`, then run `docker compose up -d`. There is no need to edit
`docker-compose.yml`, so upgrades keep working as usual:

```bash
DATABASE_URL=postgresql+psycopg://ai_platform:PASSWORD@db.internal:5432/ai_platform
BUNDLED_POSTGRES=0
```

`BUNDLED_POSTGRES=0` stops the bundled PostgreSQL container; its data volume stays in place. In the
URL, encode special characters of the password (`@` becomes `%40`, `:` becomes `%3A`, `/` becomes
`%2F`). On first start the backend creates its tables in the database you point it to.

`backup.sh` and `restore.sh` then handle only uploaded files and `.env`: back up the database
with your own tools (managed-service snapshots, `pg_dump`), and restore both from the same point
in time.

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

Back up first, then run the installer again: it downloads the new release, sets
`PLATFORM_VERSION` in `.env` and restarts. `.env`, certificates and backups are kept.

```bash
/opt/ai-platform/backup.sh
curl -fsSL https://github.com/carellihoula/enterprise-ai-agent-platform/releases/latest/download/get.sh | bash
```

The backend upgrades the database on start (`docker compose logs backend` shows
"Schema upgraded"). Read the release notes first: they list anything to do by hand.

Without the installer (a clone, or an offline server): change `PLATFORM_VERSION` in `.env`, then
`docker compose pull && docker compose up -d`.

## Backup and restore

`backup.sh` saves the database, the uploaded files and `.env` into `backups/<date>/` (readable by
the owner only) and keeps the 7 most recent. It can run while people use the platform.

```bash
./backup.sh                         # BACKUP_DIR=/mnt/nas ./backup.sh, KEEP=14 ./backup.sh
```

Each run is recorded: **Settings > Instance > System status** shows the last backup and warns
when it is more than two days old, so a broken schedule does not go unnoticed. Run it nightly with
cron, and copy the `backups` folder to another machine:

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

Start with the doctor. It checks the configuration, the database (connection, version, pgvector,
rights, schema), Redis, file storage and disk space, explains each problem and how to fix it, and
changes nothing. It works even when the backend cannot start:

```bash
docker compose run --rm backend doctor
```

```text
OK    Secret key: Set
OK    Sign-in: Public URL https://ai.example.com
OK    Database: PostgreSQL 16.4 at postgresql+psycopg://ai_platform:***@db.internal:5432/ai_platform
FAIL  pgvector: The pgvector extension is not available on this PostgreSQL server. Install it ...
WARN  Redis: Redis unreachable: using the in-memory fallback. ...
```

`FAIL` stops the platform from starting, `WARN` is a limitation it runs with. The backend runs
the same checks each time it starts and stops with these lines in `docker compose logs backend`;
`install.sh` shows them too. A database that starts at the same time gets 60 seconds to accept
connections (`DATABASE_WAIT_SECONDS` in `.env`).

| Symptom | Check |
|---|---|
| The page does not load | `docker compose ps`: every service `running`, the backend `healthy`. |
| The backend restarts | `docker compose run --rm backend doctor`, or the `[Preflight]` lines of `docker compose logs backend`. |
| The setup page refuses the code | Copy it again from `docker compose logs backend \| grep "Setup code"`. It changes if `SECRET_KEY` changes. |
| Nobody stays signed in | `PUBLIC_URL` is `http://` while `COOKIE_SECURE=true`: the doctor reports it. Serve over HTTPS. |
| No HTTPS certificate | The domain must point to the server and ports 80 and 443 must be reachable; `docker compose logs caddy`. |
| Caddy restarts with `HTTPS_MODE=certificate` | `certs/cert.pem` and `certs/key.pem` exist, the key has no passphrase, and `SITE_ADDRESS` is a domain, not `:80`. |
| Answers appear all at once, or never | A reverse proxy in front buffers responses: turn buffering off (see [Behind your own reverse proxy](#behind-your-own-reverse-proxy)). |
| Audit entries all show the same IP | Set `TRUSTED_PROXIES` to your reverse proxy's address. |
| Emails are not sent | **Settings > Instance > Email server > Send test email**; without a server, copy the links shown. |
| SSO fails | **Test provider** in **Settings > Instance**; the redirect URI registered at the provider must match the one shown. |
| A provider key "stopped working" after a reinstall | `SECRET_KEY` changed: restore the original `.env`. |
