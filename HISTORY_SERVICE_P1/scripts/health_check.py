"""Comprobacion operativa de salud HTTP/HTTPS para HISTORY_SERVICE_P1."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.infrastructure.clients.base_http import build_tls_context
from settings import get_settings


def main() -> int:
    """Consulta /health/live y /health/ready del microservicio local."""
    settings = get_settings()
    scheme = "https" if (settings.tls_enabled and settings.server_ssl_cert_path) else "http"
    base_url = f"{scheme}://{settings.host}:{settings.port}"
    verify_ctx = build_tls_context(settings)

    with httpx.Client(base_url=base_url, timeout=5.0, verify=verify_ctx) as client:
        live = client.get("/health/live")
        ready = client.get("/health/ready")
        print(json.dumps({"live": live.json(), "ready": ready.json()}, indent=2))
        return 0 if live.status_code == 200 and ready.status_code == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
