#!/bin/sh
# Prepares the database (install or upgrade), then starts the API.
# Any extra arguments replace the default server command (e.g. a shell for debugging).
set -e

python -m app.core.db_setup

if [ "$#" -gt 0 ]; then
  exec "$@"
fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
