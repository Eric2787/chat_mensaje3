#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_DIR="$(dirname "$SCRIPT_DIR")"
cd "$SERVICE_DIR"

PID_FILE="logs/authentication_service.pid"
if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "AUTHENTICATION_SERVICE_P1 ya esta en ejecucion (PID $(cat "$PID_FILE"))."
  exit 0
fi

source .venv/bin/activate
python scripts/validate_environment.py
nohup python run.py >> logs/stdout.log 2>> logs/stderr.log &
echo $! > "$PID_FILE"
echo "AUTHENTICATION_SERVICE_P1 iniciado con PID $(cat "$PID_FILE")."
