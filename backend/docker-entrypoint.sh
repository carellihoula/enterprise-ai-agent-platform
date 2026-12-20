#!/bin/sh
# Prepares the database (install or upgrade), then starts the API.
# Any extra arguments replace the default server command (e.g. a shell for debugging).
#   doctor   Checks the configuration, database and services, changes nothing, and exits
set -e

# [Diagnostics] Runs before the database setup, which would stop the container on the problem
if [ "$1" = "doctor" ]; then
  exec python -m app.core.preflight
fi

python -m app.core.db_setup

if [ "$#" -gt 0 ]; then
  exec "$@"
fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
