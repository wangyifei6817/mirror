#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="$ROOT/backend/.venv"
PID_FILE="$ROOT/backend/backend.pid"
LOG_FILE="$ROOT/backend/backend.log"

if [ -f "$PID_FILE" ] && kill -0 "$(< "$PID_FILE")" 2>/dev/null; then
  echo "backend already running (pid $(< "$PID_FILE"))"
  exit 0
fi

cd "$ROOT/backend"
nohup "$VENV/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000 > "$LOG_FILE" 2>&1 &
echo $! > "$PID_FILE"
echo "backend started (pid $(< "$PID_FILE")), log: $LOG_FILE"
