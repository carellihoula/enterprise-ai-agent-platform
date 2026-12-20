# Self-hosted deployment

Run the whole platform on your own server with Docker Compose. Your data never leaves it:
conversations, uploaded files, knowledge bases (stored in PostgreSQL with pgvector) and the
provider keys you add (encrypted in the database).

## Requirements

- A Linux server with Docker Engine and Docker Compose v2 (`docker compose`).
- 2 CPU, 4 GB RAM and 20 GB of disk to start; more if you run local models.
- For HTTPS: a domain name pointing to the server, and ports 80 and 443 open.

## Install

```bash
curl -fsSL https://github.com/carellihoula/enterprise-ai-agent-platform/releases/latest/download/get.sh | bash
```

It downloads this folder for the latest release and runs `install.sh`, which asks for the
address, the HTTPS mode and the database (included, or your own PostgreSQL, tested before
starting). From a clone of the repository, run `./install.sh` here: it asks the same questions.

To try it on your own machine over plain HTTP, answer `localhost` (or `./install.sh localhost`),
then open http://localhost.

Internal network with your company's certificate (put `cert.pem` and `key.pem` in `certs/`):
`HTTPS_MODE=certificate ./install.sh ai.corp.internal`. Behind your own reverse proxy, see
[HTTPS and networks](../../docs/self-hosted.md#https-and-networks).

`install.sh` creates `.env` with random secrets, downloads the images, starts the services and
waits until the platform is ready. Open the address it prints: the first screen creates your
organization and the administrator account, with the setup code printed by the installer
(also in `docker compose logs backend | grep "Setup code"`). It is shown only once.

## What runs

| Service | Role |
|---|---|
| `caddy` | Serves the platform on your domain with automatic HTTPS; `/api` goes to the backend |
| `frontend` | Web application |
| `backend` | API and agents; prepares the database on every start |
| `postgres` | All data, including knowledge base vectors (pgvector) |
| `redis` | Cache, sessions and rate limits |

Data lives in Docker volumes: `postgres_data`, `uploads`, `redis_data`, `caddy_data`.

## Configuration

Everything is in `.env` (see `.env.example` for every option):

- `PUBLIC_URL`, `SITE_ADDRESS`: where the platform is served.
- `ALLOW_PUBLIC_SIGNUP=false`: people join on invitation (default).
- `SMTP_*`: an email server for invitations and password resets (optional: without one, the
  app shows invitation and reset links to copy and send yourself).
- `OLLAMA_BASE_URL`: local models served by Ollama on this server, for example
  `http://host.docker.internal:11434`.
- `AUTH_MODE`, `OIDC_*`: enterprise sign-in (Keycloak, Entra ID, Okta...).

Single sign-on and the email server are easier to set in the app: **Settings > Instance**
(administrator only), which also shows the health of every service and lets you copy a
password reset link for any account. Values saved there take precedence over `.env`. Model
provider keys are added in the app, on the Models page.

After changing `.env`: `docker compose up -d`.

## Upgrade

```bash
./backup.sh
curl -fsSL https://github.com/carellihoula/enterprise-ai-agent-platform/releases/latest/download/get.sh | bash
```

The installer downloads the new release, sets `PLATFORM_VERSION` in `.env` and restarts; `.env`,
certificates and backups are kept. The backend applies database migrations on start. Without the
installer: change `PLATFORM_VERSION` in `.env`, then `docker compose pull && docker compose up -d`.

## Backup and restore

`backup.sh` saves the database, the uploaded files and `.env` (it holds `SECRET_KEY`, without
which stored provider keys and SSO/email secrets cannot be decrypted) into `backups/<date>/`,
keeping the 7 most recent. It can run while people use the platform.

```bash
./backup.sh
```

Schedule it nightly with cron and copy the `backups` folder to another machine:

```bash
0 2 * * * /opt/ai-platform/backup.sh >> /var/log/ai-platform-backup.log 2>&1
```

`BACKUP_DIR` changes the destination and `KEEP` the number of backups kept (`0` keeps all).

To restore, on the same server or on a fresh install (run `install.sh` first, then
`cp backups/<date>/env .env` to get the original secret key back):

```bash
./restore.sh backups/2026-01-31_020000
```

## Use your own PostgreSQL

Set `DATABASE_URL` and `BUNDLED_POSTGRES=0` in `.env`, for example
`DATABASE_URL=postgresql+psycopg://user:password@db.internal:5432/ai_platform`, then run
`docker compose up -d`. `docker-compose.yml` stays unchanged. The backups then cover uploaded
files and `.env` only: back up your database with your own tools. The server needs the
`pgvector` extension (available on Amazon RDS, Azure Database, Google Cloud SQL), and the user
must be allowed to run `CREATE EXTENSION vector`, or an administrator must run it once.

## Limits of this version

- Local (stdio) MCP servers are disabled: they need a sandbox with Docker access. Remote MCP
  servers (Streamable HTTP, SSE) work.
- One backend instance: running several replicas behind a load balancer is not supported yet.

## Troubleshooting

- `docker compose run --rm backend doctor`: checks the configuration, database, Redis, storage
  and disk space, and explains each problem. It changes nothing and works when the backend
  cannot start.
- `docker compose logs backend`: the `[Preflight]` lines show the same checks at each start;
  the `[Database]` line says whether the schema was installed or upgraded.
- `docker compose ps`: every service should be `running`, the backend `healthy`.
