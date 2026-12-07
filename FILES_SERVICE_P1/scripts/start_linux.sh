#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_DIR="$(dirname "$SCRIPT_DIR")"
cd "$SERVICE_DIR"

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

mkdir -p logs storage/encrypted_files
.venv/bin/python scripts/validate_environment.py
nohup .venv/bin/python run.py > logs/stdout.log 2>&1 &
echo $! > logs/files_service_p1.pid
echo "FILES_SERVICE_P1 iniciado con PID $(cat logs/files_service_p1.pid)."
