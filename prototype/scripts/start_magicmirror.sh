#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/MagicMirror"

if [[ "${1:-}" == "--bg" ]]; then
  LOG="$ROOT/MagicMirror/mm.log"
  nohup node --run server > "$LOG" 2>&1 &
  PID=$!
  echo "$PID" > "$ROOT/MagicMirror/mm.pid"

  for _ in $(seq 1 30); do
    if ! kill -0 "$PID" 2>/dev/null; then
      echo "error: MagicMirror exited immediately; log tail:" >&2
      tail -20 "$LOG" >&2 || true
      rm -f "$ROOT/MagicMirror/mm.pid"
      exit 1
    fi
    if curl -fsS http://127.0.0.1:8080/ >/dev/null 2>&1; then
      echo "MagicMirror started (pid $PID), log: $LOG"
      exit 0
    fi
    sleep 0.5
  done

  echo "error: MagicMirror did not become ready within 15s; log tail:" >&2
  tail -20 "$LOG" >&2 || true
  rm -f "$ROOT/MagicMirror/mm.pid"
  exit 1
else
  echo "MagicMirror server: http://127.0.0.1:8080 (Ctrl+C to stop)"
  exec node --run server
fi
