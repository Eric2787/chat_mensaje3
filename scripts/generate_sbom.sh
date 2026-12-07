#!/usr/bin/env bash
set -euo pipefail

# Genera SBOM en formato CycloneDX JSON para cada uno de los 10 servicios de chat_distribuido_p1.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${ROOT_DIR}/sbom"
PYTHON_BIN="${PYTHON_BIN:-python3}"

SERVICES=(
  "GATEWAY_SERVICE_P1"
  "AUTHENTICATION_SERVICE_P1"
  "USER_SERVICE_P1"
  "MESSAGE_SERVICE_P1"
  "HISTORY_SERVICE_P1"
  "ENCRYPTION_SERVICE_P1"
  "AUDIT_SERVICE_P1"
  "DATABASE_SERVICE_P1"
  "MONITORING_SERVICE_P1"
  "GUI_CLIENT_P1"
)

mkdir -p "$OUT_DIR"

for svc in "${SERVICES[@]}"; do
  svc_dir="${ROOT_DIR}/${svc}"
  req_file="${svc_dir}/requirements.txt"
  out_file="${OUT_DIR}/${svc}.cyclonedx.json"

  if [[ ! -d "$svc_dir" ]]; then
    echo "[WARN] Directorio no encontrado: ${svc_dir}" >&2
    continue
  fi

  svc_python="$PYTHON_BIN"
  if [[ -x "${svc_dir}/.venv/bin/python" ]]; then
    svc_python="${svc_dir}/.venv/bin/python"
  fi

  if [[ -f "$req_file" ]]; then
    "$svc_python" -m cyclonedx_py requirements "$req_file" --output-format JSON -o "$out_file"
  else
    "$svc_python" -m cyclonedx_py environment --output-format JSON -o "$out_file"
  fi
  echo "[+] SBOM CycloneDX generado: ${out_file}"
done
