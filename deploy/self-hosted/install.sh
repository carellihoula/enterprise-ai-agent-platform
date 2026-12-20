#!/usr/bin/env bash
# Installs (or restarts) the self-hosted platform on this server.
#
#   ./install.sh                     Ask the questions: address, HTTPS, database
#   ./install.sh ai.example.com      Serve on this domain, with automatic HTTPS
#   ./install.sh localhost           Try it locally over plain HTTP
#
# Answers can be given in advance, for unattended installs (no question is asked without a
# terminal; the address is then required):
#   HTTPS_MODE=auto|certificate|internal   How HTTPS certificates are obtained:
#                                    auto: Let's Encrypt (public domain)
#                                    certificate: your company's (certs/cert.pem, certs/key.pem)
#                                    internal: Caddy's own authority (tests)
#   DATABASE_URL=postgresql+psycopg://user:password@host:5432/db
#                                    Your own PostgreSQL instead of the bundled one
#   SKIP_PULL=1                      Use images already on this server (offline install)
#
# The first run creates .env with random secrets; later runs keep it and only update the
# containers. Then open the address shown at the end to create the administrator account.
set -euo pipefail

cd "$(dirname "$0")"

fail() {
  echo "Error: $*" >&2
  exit 1
}

command -v docker >/dev/null 2>&1 || fail "Docker is not installed (https://docs.docker.com/engine/install/)."
docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is required (the 'docker compose' command)."

interactive=0
[ -t 0 ] && interactive=1

random_secret() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 32
  else
    head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n'
  fi
}

set_env() {
  # Replaces KEY=... in .env, or appends it. The value is passed through the environment, so
  # characters such as & | / in a database URL are written as they are
  local key="$1"
  SET_ENV_VALUE="$2" awk -v key="$key" '
    BEGIN { value = ENVIRON["SET_ENV_VALUE"]; done = 0 }
    index($0, key "=") == 1 { print key "=" value; done = 1; next }
    { print }
    END { if (!done) print key "=" value }
  ' .env >.env.tmp
  cat .env.tmp >.env && rm -f .env.tmp
}

get_env() {
  grep -E "^$1=" .env | tail -n1 | cut -d= -f2- || true
}

ask() {
  # Prints the answer to the question $1, or the default $2 when the answer is empty
  local answer
  read -rp "$1${2:+ [$2]}: " answer
  echo "${answer:-$2}"
}

url_encode() {
  # [Database URL] Encodes every byte but unreserved characters, so any password works
  local LC_ALL=C text="$1" out="" char i
  for ((i = 0; i < ${#text}; i++)); do
    char="${text:i:1}"
    case "$char" in
      [a-zA-Z0-9.~_-]) out+="$char" ;;
      *) out+="$(printf '%%%02X' "'$char")" ;;
    esac
  done
  echo "$out"
}

ask_https_mode() {
  # Prints auto, certificate or internal; the menu goes to standard error, shown on the terminal
  {
    echo
    echo "How should HTTPS certificates be obtained?"
    echo "  1) Automatically, from Let's Encrypt (public domain, ports 80 and 443 open to the internet)"
    echo "  2) Your company's certificate (you copy it to certs/cert.pem and certs/key.pem)"
    echo "  3) The platform's own authority (internal tests; browsers show a warning)"
  } >&2
  case "$(ask "Choice" 1)" in
    1) echo auto ;;
    2) echo certificate ;;
    3) echo internal ;;
    *) echo "Answer 1, 2 or 3." >&2 ;;
  esac
}

ask_database() {
  # Asks for the customer's PostgreSQL and writes DATABASE_URL to .env
  echo
  echo "Connection to your PostgreSQL (version 16 with pgvector; see docs/self-hosted.md):"
  local host port name user password ssl
  host="$(ask "  Host" "")"
  [ -n "$host" ] || fail "A host is required."
  case "$host" in
    localhost | 127.0.0.1)
      # [Containers] localhost would be the backend container itself
      host="host.docker.internal"
      echo "  The database is on this server: the platform reaches it as host.docker.internal."
      echo "  PostgreSQL must listen on the Docker network (listen_addresses, pg_hba.conf)."
      ;;
  esac
  port="$(ask "  Port" 5432)"
  name="$(ask "  Database" ai_platform)"
  user="$(ask "  User" ai_platform)"
  read -rsp "  Password: " password
  echo
  ssl="$(ask "  Require SSL? (y/n)" n)"
  local url="postgresql+psycopg://$(url_encode "$user"):$(url_encode "$password")@${host}:${port}/$(url_encode "$name")"
  case "$ssl" in y | Y | yes) url+="?sslmode=require" ;; esac
  set_env DATABASE_URL "$url"
  set_env BUNDLED_POSTGRES 0
}

check_database() {
  # [Fail Fast] Tests the customer's database before starting, with the backend's own checks
  docker compose up -d --wait redis >/dev/null 2>&1 || true
  while true; do
    echo "Checking the database..."
    # [Prompts] No standard input: the check must not swallow the answers typed next
    if docker compose run --rm --no-deps -T backend doctor </dev/null; then
      return 0
    fi
    [ "$interactive" = 1 ] || fail "Fix DATABASE_URL in .env, then run ./install.sh again."
    case "$(ask "Enter the connection details again? (y/n)" y)" in
      y | Y | yes) ask_database ;;
      *) fail "Fix DATABASE_URL in .env, then run ./install.sh again." ;;
    esac
  done
}

created_env=0
if [ ! -f .env ]; then
  created_env=1
  domain="${1:-}"
  if [ -z "$domain" ]; then
    [ "$interactive" = 1 ] || fail "Give the address: ./install.sh ai.example.com (or localhost)."
    domain="$(ask "Address of the platform: a domain name such as ai.example.com, or localhost to try it" localhost)"
  fi
  https_mode="${HTTPS_MODE:-}"
  if [ "$domain" != "localhost" ] && [ -z "$https_mode" ]; then
    https_mode=auto
    if [ "$interactive" = 1 ]; then
      https_mode="$(ask_https_mode)"
      # [Subshell] A wrong answer prints nothing: stop here rather than fall back silently
      [ -n "$https_mode" ] || exit 1
    fi
  fi
  use_own_db=0
  if [ -n "${DATABASE_URL:-}" ]; then
    use_own_db=1
  elif [ "$interactive" = 1 ]; then
    echo
    echo "Database:"
    echo "  1) Included PostgreSQL, run and backed up by the platform (simplest)"
    echo "  2) Your own PostgreSQL server"
    case "$(ask "Choice" 1)" in
      1) ;;
      2) use_own_db=2 ;;
      *) fail "Answer 1 or 2." ;;
    esac
  fi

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
    set_env HTTPS_MODE "$https_mode"
  fi
  set_env SECRET_KEY "$(random_secret)"
  set_env POSTGRES_PASSWORD "$(random_secret)"
  if [ "$use_own_db" = 1 ]; then
    set_env DATABASE_URL "$DATABASE_URL"
    set_env BUNDLED_POSTGRES 0
  elif [ "$use_own_db" = 2 ]; then
    ask_database
  fi
  echo
  echo "Created .env with new secrets. Back it up: SECRET_KEY decrypts stored provider keys."
else
  echo "Keeping the existing .env."
fi

https_mode="$(get_env HTTPS_MODE)"
case "${https_mode:-auto}" in
  auto | internal) ;;
  certificate)
    grep -qE '^SITE_ADDRESS=:' .env &&
      fail "HTTPS_MODE=certificate needs a domain name as SITE_ADDRESS, not a port."
    # [Fail Fast] Caddy would otherwise restart in a loop on missing files
    [ -s certs/cert.pem ] && [ -s certs/key.pem ] ||
      fail "Copy your certificate (with intermediates) to $PWD/certs/cert.pem and its key to $PWD/certs/key.pem, then run ./install.sh again."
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

if [ "$(get_env BUNDLED_POSTGRES)" = "0" ]; then
  check_database
fi

echo "Starting the platform (the database is prepared on first start)..."
# [Preflight] When the backend cannot start, Compose stops here with "unhealthy": the loop
# below shows the reason instead
docker compose up -d || true

public_url="$(get_env PUBLIC_URL)"
echo -n "Waiting for the backend to be ready"
for _ in $(seq 1 90); do
  if [ "$(docker compose ps backend --format '{{.Health}}' 2>/dev/null)" = "healthy" ]; then
    echo
    code="$(docker compose logs --no-log-prefix backend 2>/dev/null |
      grep -oE 'Setup code: [A-Z0-9-]+' | tail -n1 | cut -d' ' -f3 || true)"
    if [ -n "$code" ]; then
      echo "Ready. Open ${public_url} to create the administrator account."
      echo "Setup code (asked on that page): ${code}"
    elif [ "$created_env" = 1 ]; then
      echo "Ready. Open ${public_url} to create the administrator account."
    else
      echo "Ready: ${public_url}"
    fi
    exit 0
  fi
  # [Preflight] A failed startup check stops the container: show why instead of waiting
  case "$(docker compose ps -a backend --format '{{.State}}' 2>/dev/null)" in
    restarting | exited)
      echo
      docker compose logs --no-log-prefix backend 2>/dev/null |
        grep -E '^\[(Preflight|Database)\] (FAIL|WARN|ERROR|The platform)' | tail -n 20 >&2 || true
      fail "The backend cannot start: fix the problems above in .env, then run: docker compose up -d
       Full report: docker compose run --rm backend doctor"
      ;;
  esac
  echo -n "."
  sleep 2
done
echo
fail "The backend did not become ready. Check the logs: docker compose logs backend"
