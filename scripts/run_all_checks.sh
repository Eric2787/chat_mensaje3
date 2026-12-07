#!/usr/bin/env bash
set -euo pipefail

# Ejecuta todas las verificaciones de politica, calidad, seguridad y pruebas en el repositorio y los 10 servicios.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"

SERVICES=(
  "GATEWAY_SERVICE_P1"
  "AUTHENTICATION_SERVICE_P1"
  "USER_SERVICE_P1"
  "MESSAGE_SERVICE_P1"
  "FILES_SERVICE_P1"
  "HISTORY_SERVICE_P1"
  "ENCRYPTION_SERVICE_P1"
  "AUDIT_SERVICE_P1"
  "DATABASE_SERVICE_P1"
  "MONITORING_SERVICE_P1"
  "GUI_CLIENT_P1"
)

echo "[1/6] Verificando politica cero-contenedores..."
"$PYTHON_BIN" "${ROOT_DIR}/scripts/verify_no_containers.py" --root "$ROOT_DIR"

echo "[2/6] Ejecutando ruff en raiz y servicios..."
if command -v ruff >/dev/null 2>&1; then
  ruff check "$ROOT_DIR"
else
  echo "[WARN] ruff no esta instalado en el entorno actual." >&2
fi

echo "[3/6] Ejecutando bandit en raiz y servicios..."
if command -v bandit >/dev/null 2>&1; then
  bandit -r "$ROOT_DIR" -c "${ROOT_DIR}/pyproject.toml"
else
  echo "[WARN] bandit no esta instalado en el entorno actual." >&2
fi

echo "[4/6] Ejecutando gitleaks..."
if command -v gitleaks >/dev/null 2>&1; then
  gitleaks detect --source "$ROOT_DIR" --config "${ROOT_DIR}/.gitleaks.toml" --no-git
else
  echo "[WARN] gitleaks no esta instalado en el entorno actual." >&2
fi

echo "[5/6] Ejecutando pruebas raiz (politica, baseline y contratos)..."
if "$PYTHON_BIN" -m pytest --version >/dev/null 2>&1; then
  "$PYTHON_BIN" -m pytest "${ROOT_DIR}/tests"
else
  echo "[FAIL] pytest no disponible." >&2
  exit 1
fi

echo "[6/6] Ejecutando pytest y pip-audit por cada servicio..."
for svc in "${SERVICES[@]}"; do
  svc_dir="${ROOT_DIR}/${svc}"
  if [[ ! -d "$svc_dir" ]]; then
    echo "[FAIL] Falta directorio de servicio: ${svc}" >&2
    exit 1
  fi

  svc_python="$PYTHON_BIN"
  if [[ -x "${svc_dir}/.venv/bin/python" ]]; then
    svc_python="${svc_dir}/.venv/bin/python"
  fi

  echo "--- Servicio: ${svc} ---"
  if [[ -d "${svc_dir}/tests" ]]; then
    "$svc_python" -m pytest "${svc_dir}/tests"
  fi

  if "$svc_python" -m pip_audit --version >/dev/null 2>&1; then
    if [[ -f "${svc_dir}/requirements.txt" ]]; then
      "$svc_python" -m pip_audit -r "${svc_dir}/requirements.txt"
    fi
  elif command -v pip-audit >/dev/null 2>&1 && [[ -f "${svc_dir}/requirements.txt" ]]; then
    pip-audit -r "${svc_dir}/requirements.txt"
  else
    echo "[WARN] pip-audit no instalado para ${svc}." >&2
  fi
done

echo "[+] Todas las verificaciones completadas con exito."
