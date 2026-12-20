#!/usr/bin/env bash
# Installs (or restarts) the self-hosted platform on this server.
#
#   ./install.sh ai.example.com      Serve on this domain, with automatic HTTPS
#   ./install.sh localhost           Try it locally over plain HTTP
#   SKIP_PULL=1 ./install.sh ...     Use images already on this server (offline install)
#   HTTPS_MODE=certificate ./install.sh ai.corp.internal
#                                    Use your company's certificate (certs/cert.pem, certs/key.pem)
#   HTTPS_MODE=internal ./install.sh ai.corp.internal
#                                    Use a certificate from Caddy's own authority (tests)
#
# The first run creates .env with random secrets; later runs keep it and only update the
# containers. Then open the address shown at the end to create the administrator account.
set -euo pipefail

cd "$(dirname "$0")"

fail() { echo "Error: $*" >&2; exit 1; }

command -v docker >/dev/null 2>&1 || fail "Docker is not installed (https://docs.docker.com/engine/install/)."
docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is required (the 'docker compose' command)."

random_secret() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 32
  else
    head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n'
  fi
}

set_env() {
  # Replaces KEY=... in .env, or appends it.
  local key="$1" value="$2"
  if grep -qE "^${key}=" .env; then
    sed -i.bak "s|^${key}=.*|${key}=${value}|" .env && rm -f .env.bak
  else
    printf '%s=%s\n' "$key" "$value" >> .env
  fi
}

if [ ! -f .env ]; then
  domain="${1:-}"
  if [ -z "$domain" ]; then
    read -rp "Domain name for the platform (or 'localhost' to try it locally): " domain
  fi
  [ -n "$domain" ] || fail "A domain name (or 'localhost') is required."

  cp .env.example .env
  chmod 600 .env
  if [ "$domain" = "localhost" ]; then
    set_env PUBLIC_URL "http://localhost"
    set_env SITE_ADDRESS ":80"
    set_env COOKIE_SECURE "false"
  else
    set_env PUBLIC_URL "https://${domain}"
    set_env SITE_ADDRESS "${domain}"
    set_env COOKIE_SECURE "true"
    set_env HTTPS_MODE "${HTTPS_MODE:-auto}"
  fi
  set_env SECRET_KEY "$(random_secret)"
  set_env POSTGRES_PASSWORD "$(random_secret)"
  echo "Created .env with new secrets. Back it up: SECRET_KEY decrypts stored provider keys."
else
  echo "Keeping the existing .env."
fi

https_mode="$(grep -E '^HTTPS_MODE=' .env | cut -d= -f2- || true)"
case "${https_mode:-auto}" in
  auto | internal) ;;
  certificate)
    grep -qE '^SITE_ADDRESS=:' .env &&
      fail "HTTPS_MODE=certificate needs a domain name as SITE_ADDRESS, not a port."
    # [Fail Fast] Caddy would otherwise restart in a loop on missing files
    [ -s certs/cert.pem ] && [ -s certs/key.pem ] ||
      fail "HTTPS_MODE=certificate needs certs/cert.pem (certificate and intermediates) and certs/key.pem."
    ;;
  *) fail "Unknown HTTPS_MODE '${https_mode}' in .env: use auto, certificate or internal." ;;
esac

if [ "${SKIP_PULL:-0}" = "1" ]; then
  # Images already on this server (offline install: docker load, or a local build)
  echo "Using the images already present on this server."
else
  echo "Downloading the platform images..."
  docker compose pull
fi
echo "Starting the platform (the database is prepared on first start)..."
docker compose up -d

public_url="$(grep -E '^PUBLIC_URL=' .env | cut -d= -f2-)"
echo -n "Waiting for the backend to be ready"
for _ in $(seq 1 90); do
  if [ "$(docker compose ps backend --format '{{.Health}}' 2>/dev/null)" = "healthy" ]; then
    echo
    echo "Ready. Open ${public_url} to create the administrator account."
    exit 0
  fi
  # [Preflight] A failed startup check stops the container: show why instead of waiting
  case "$(docker compose ps -a backend --format '{{.State}}' 2>/dev/null)" in
    restarting|exited)
      echo
      docker compose logs --no-log-prefix backend 2>/dev/null \
        | grep -E '^\[(Preflight|Database)\] (FAIL|WARN|ERROR|The platform)' | tail -n 20 >&2 || true
      fail "The backend cannot start: fix the problems above in .env, then run: docker compose up -d
       Full report: docker compose run --rm backend doctor"
      ;;
  esac
  echo -n "."
  sleep 2
done
echo
fail "The backend did not become ready. Check the logs: docker compose logs backend"
