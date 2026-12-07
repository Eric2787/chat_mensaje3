"""Verificador rapido de salud HTTP para GATEWAY_SERVICE_P1."""

from __future__ import annotations

import os
import sys

import httpx


def main() -> int:
    """Consulta /health/ready con verificacion TLS estricta y devuelve codigo de salida."""
    base_url = os.environ.get("GATEWAY_HEALTH_URL", "http://127.0.0.1:8000").rstrip("/")
    ca_file = os.environ.get("INTERNAL_TLS_CA_FILE")
    verify: bool | str = ca_file if ca_file else True
    try:
        response = httpx.get(f"{base_url}/health/ready", timeout=3.0, verify=verify)
        print(response.text)
        return 0 if response.status_code == 200 else 1
    except httpx.HTTPError as exc:
        print(f"Error consultando Gateway: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
