#!/bin/sh
set -eu

DB_PATH="${ARENA_DB_PATH:-/data/arena.db}"
DB_DIR="$(dirname "$DB_PATH")"
HOST="${ARENA_HOST:-0.0.0.0}"
PORT="${ARENA_PORT:-8000}"

# Fly.io initializes newly attached persistent volumes as root:root.
# Fix ownership once as root, then drop privileges to non-root user `arena`
# before starting Litestream or Uvicorn (preserving PID 1 signal forwarding).
if [ "$(id -u)" = "0" ]; then
  mkdir -p "$DB_DIR"
  chown -R arena:arena "$DB_DIR"
  exec gosu arena "$0" "$@"
fi

mkdir -p "$DB_DIR"

if [ -n "${LITESTREAM_REPLICA_URL:-}" ]; then
  echo "[entrypoint] LITESTREAM_REPLICA_URL is set; restoring if missing and starting WAL replication for $DB_PATH"
  litestream restore -if-db-not-exists -if-replica-exists -config /app/deploy/litestream.yml "$DB_PATH"
  exec litestream replicate -config /app/deploy/litestream.yml \
    -exec "agentic-society-api --host ${HOST} --port ${PORT}"
fi

exec agentic-society-api --host "$HOST" --port "$PORT"
