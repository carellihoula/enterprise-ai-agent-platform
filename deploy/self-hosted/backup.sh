#!/usr/bin/env bash
# Backs up the self-hosted platform: database, uploaded files and the .env file.
#
#   ./backup.sh                  Write backups/<date>/ next to this script
#   BACKUP_DIR=/mnt/nas ./backup.sh
#   KEEP=14 ./backup.sh          Keep the 14 most recent backups (default 7, 0 keeps all)
#
# Safe to run while the platform is in use: pg_dump takes a consistent snapshot.
# Schedule it with cron, for example every night at 2am:
#   0 2 * * * /opt/ai-platform/backup.sh >> /var/log/ai-platform-backup.log 2>&1
set -euo pipefail

cd "$(dirname "$0")"

fail() { echo "Error: $*" >&2; exit 1; }

[ -f .env ] || fail "No .env here: run this script from the installation folder."
# [External DB] BUNDLED_POSTGRES=0 in .env means the database is the customer's own server
bundled_db() { [ "$(grep -E '^BUNDLED_POSTGRES=' .env | tail -n1 | cut -d= -f2- | tr -d "\"' ")" != "0" ]; }
if bundled_db; then
  docker compose ps --status running --services | grep -qx postgres \
    || fail "The database is not running (docker compose up -d)."
fi

root="${BACKUP_DIR:-$PWD/backups}"
target="$root/$(date +%Y-%m-%d_%H%M%S)"
mkdir -p "$target"
# [Secrets] The backup holds SECRET_KEY and every stored credential: only the owner may read it
chmod 700 "$target"

echo "Backing up to $target"

if bundled_db; then
  # [Container Env] Read user and database names inside the container, so .env is never parsed here
  docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' \
    > "$target/database.dump"
  echo "  database      $(du -h "$target/database.dump" | cut -f1)"
else
  echo "  database      skipped: your own PostgreSQL, back it up with your usual tools"
fi

if docker compose ps --status running --services | grep -qx backend; then
  docker compose exec -T backend tar czf - -C /data uploads > "$target/uploads.tgz"
else
  docker compose run --rm --no-deps -T --entrypoint tar backend czf - -C /data uploads \
    > "$target/uploads.tgz"
fi
echo "  files         $(du -h "$target/uploads.tgz" | cut -f1)"

cp .env "$target/env"
chmod 600 "$target"/*
echo "  settings      .env"

# [Status Page] Settings > Instance shows the last backup; a failure here never fails the backup
size="$(du -sk "$target" | cut -f1)"
included=no
bundled_db && included=yes
if docker compose ps --status running --services | grep -qx backend; then
  docker compose exec -T backend python -m app.core.backup_record \
    --size "$((size * 1024))" --database "$included" >/dev/null 2>&1 || true
fi

keep="${KEEP:-7}"
if [ "$keep" -gt 0 ]; then
  # [Retention] Folder names sort by date, so everything before the last $keep is older
  ls -1d "$root"/????-??-??_?????? 2>/dev/null | head -n "-$keep" | while read -r old; do
    rm -rf -- "$old"
    echo "  removed old   $(basename "$old")"
  done
fi

echo "Done. Copy $root to another machine: a backup on the same disk does not survive its loss."
