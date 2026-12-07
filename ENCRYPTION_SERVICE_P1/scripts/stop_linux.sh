#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PID_FILE="${SERVICE_DIR}/logs/encryption_service.pid"

if [[ ! -f "${PID_FILE}" ]]; then
  echo "ENCRYPTION_SERVICE_P1 no tiene PID activo."
  exit 0
fi

PID="$(cat "${PID_FILE}")"
if kill -0 "${PID}" 2>/dev/null; then
  kill -TERM "${PID}"
  sleep 2
  if kill -0 "${PID}" 2>/dev/null; then
    kill -KILL "${PID}"
  fi
fi
rm -f "${PID_FILE}"
echo "ENCRYPTION_SERVICE_P1 detenido."
