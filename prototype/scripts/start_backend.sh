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

if [ ! -x "$VENV/bin/uvicorn" ]; then
  echo "error: uvicorn not found at $VENV/bin/uvicorn; create the venv first" >&2
  exit 1
fi

cd "$ROOT/backend"
nohup "$VENV/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000 > "$LOG_FILE" 2>&1 &
PID=$!
echo "$PID" > "$PID_FILE"

for _ in $(seq 1 30); do
  if ! kill -0 "$PID" 2>/dev/null; then
    echo "error: backend exited immediately; log tail:" >&2
    tail -20 "$LOG_FILE" >&2 || true
    rm -f "$PID_FILE"
    exit 1
  fi
  if curl -fsS http://127.0.0.1:8000/api/state >/dev/null 2>&1; then
    echo "backend started (pid $PID), log: $LOG_FILE"
    exit 0
  fi
  sleep 0.5
done

echo "error: backend did not become ready within 15s; log tail:" >&2
tail -20 "$LOG_FILE" >&2 || true
rm -f "$PID_FILE"
exit 1
