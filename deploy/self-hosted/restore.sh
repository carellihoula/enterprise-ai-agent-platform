#!/usr/bin/env bash
# Restores a backup made by backup.sh, replacing the current data.
#
#   ./restore.sh backups/2026-01-31_020000
#
# Works on the original server or on a fresh install (run install.sh first). The current
# database and uploaded files are replaced; the platform is unavailable for the duration.
set -euo pipefail

cd "$(dirname "$0")"

fail() { echo "Error: $*" >&2; exit 1; }

source_dir="${1:-}"
[ -n "$source_dir" ] || fail "Usage: ./restore.sh <backup folder>"
[ -f "$source_dir/uploads.tgz" ] || fail "No uploads.tgz in $source_dir."
[ -f .env ] || fail "No .env here: run install.sh first, or copy $source_dir/env to .env."
# [External DB] BUNDLED_POSTGRES=0 in .env means the database is the customer's own server
bundled_db() { [ "$(grep -E '^BUNDLED_POSTGRES=' .env | tail -n1 | cut -d= -f2- | tr -d "\"' ")" != "0" ]; }
if bundled_db; then
  [ -f "$source_dir/database.dump" ] || fail "No database.dump in $source_dir."
fi

secret_of() { grep -E '^SECRET_KEY=' "$1" | head -n1 | cut -d= -f2-; }
if [ -f "$source_dir/env" ] && [ "$(secret_of .env)" != "$(secret_of "$source_dir/env")" ]; then
  echo "Warning: SECRET_KEY in .env differs from the backup's. Stored provider keys and SSO/email"
  echo "secrets would not decrypt. Copy the backup's key first:  cp $source_dir/env .env"
  echo
fi

if bundled_db; then
  echo "This replaces the database and uploaded files with the backup from $source_dir."
else
  echo "This replaces the uploaded files with the backup from $source_dir. Your own PostgreSQL is"
  echo "not touched: restore it first, from the same point in time, with your usual tools."
fi
read -r -p "Type 'restore' to continue: " answer
[ "$answer" = "restore" ] || fail "Cancelled."

docker compose stop backend frontend >/dev/null 2>&1 || true

if bundled_db; then
  docker compose up -d --wait postgres
  echo "Restoring the database..."
  # [Idempotence] --clean --if-exists drops what the backup recreates, so a non-empty database works
  docker compose exec -T postgres sh -c \
    'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' \
    < "$source_dir/database.dump"
fi

echo "Restoring uploaded files..."
docker compose run --rm --no-deps -T --entrypoint sh backend \
  -c 'find /data/uploads -mindepth 1 -delete && tar xzf - -C /data' < "$source_dir/uploads.tgz"

# [Schema] The backend upgrades a backup made by an older version on start
docker compose up -d
echo "Done. The platform is starting again: docker compose ps"
