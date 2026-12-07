#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PID_FILE="${SERVICE_DIR}/logs/encryption_service.pid"

cd "${SERVICE_DIR}"
if [[ -f "${PID_FILE}" ]] && kill -0 "$(cat "${PID_FILE}")" 2>/dev/null; then
  echo "ENCRYPTION_SERVICE_P1 ya esta en ejecucion (PID $(cat "${PID_FILE}"))."
  exit 0
fi

"${SERVICE_DIR}/.venv/bin/python" scripts/validate_environment.py
nohup "${SERVICE_DIR}/.venv/bin/python" run.py >/dev/null 2>&1 &
echo $! > "${PID_FILE}"
echo "ENCRYPTION_SERVICE_P1 iniciado con PID $(cat "${PID_FILE}")."
