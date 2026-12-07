"""Verificador rapido de salud HTTP para MONITORING_SERVICE_P1."""

from __future__ import annotations

import os
import sys

import httpx


def main() -> int:
    """Consulta /health/ready con verificacion TLS estricta."""
    base_url = os.environ.get("MONITORING_HEALTH_URL", "http://127.0.0.1:9090").rstrip("/")
    ca_file = os.environ.get("TLS_CA_FILE")
    verify: bool | str = ca_file if ca_file else True
    try:
        response = httpx.get(f"{base_url}/health/ready", timeout=3.0, verify=verify)
        print(response.text)
        return 0 if response.status_code == 200 else 1
    except httpx.HTTPError as exc:
        print(f"Error consultando monitoreo: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
