#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_DIR="$(dirname "$SCRIPT_DIR")"
PID_FILE="$SERVICE_DIR/logs/message_service_p1.pid"

if [[ ! -f "$PID_FILE" ]]; then
  echo "No se encontro archivo PID en $PID_FILE."
  exit 0
fi

PID="$(cat "$PID_FILE")"
if kill -0 "$PID" >/dev/null 2>&1; then
  kill -TERM "$PID"
  for _ in {1..15}; do
    if ! kill -0 "$PID" >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
fi
rm -f "$PID_FILE"
echo "MESSAGE_SERVICE_P1 detenido."
