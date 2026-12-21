#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/MagicMirror"

if [[ "${1:-}" == "--bg" ]]; then
  nohup node --run server > "$ROOT/MagicMirror/mm.log" 2>&1 &
  echo $! > "$ROOT/MagicMirror/mm.pid"
  echo "MagicMirror started (pid $(< "$ROOT/MagicMirror/mm.pid"))"
else
  echo "MagicMirror server: http://127.0.0.1:8080 (Ctrl+C to stop)"
  exec node --run server
fi
