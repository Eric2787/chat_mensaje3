#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_DIR="$(dirname "$SCRIPT_DIR")"
cd "$SERVICE_DIR"

PID_FILE="logs/authentication_service.pid"
if [ ! -f "$PID_FILE" ]; then
  echo "No se encontro PID file; AUTHENTICATION_SERVICE_P1 no esta corriendo."
  exit 0
fi

PID="$(cat "$PID_FILE")"
if kill -0 "$PID" 2>/dev/null; then
  kill -TERM "$PID"
  for _ in $(seq 1 15); do
    if ! kill -0 "$PID" 2>/dev/null; then
      break
    fi
    sleep 1
  done
  if kill -0 "$PID" 2>/dev/null; then
    kill -KILL "$PID"
  fi
  echo "AUTHENTICATION_SERVICE_P1 detenido (PID $PID)."
fi
rm -f "$PID_FILE"
