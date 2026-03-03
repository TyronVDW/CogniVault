#!/usr/bin/env bash
set -euo pipefail

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8000}"
WORKERS="${WORKERS:-1}"

if [ "${DEBUG:-false}" = "true" ]; then
    exec uvicorn app.main:app --host "$HOST" --port "$PORT" --reload
else
    exec uvicorn app.main:app --host "$HOST" --port "$PORT" --workers "$WORKERS"
fi
