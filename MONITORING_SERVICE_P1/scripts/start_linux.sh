#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_DIR="$(dirname "$SCRIPT_DIR")"
cd "$SERVICE_DIR"
mkdir -p logs
.venv/bin/python scripts/validate_environment.py
nohup .venv/bin/python run.py >> logs/stdout.log 2>&1 &
echo $! > logs/service.pid
echo "MONITORING_SERVICE_P1 iniciado (PID $(cat logs/service.pid))."
