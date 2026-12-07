"""Script de verificacion de salud HTTP para AUTHENTICATION_SERVICE_P1."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

SERVICE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVICE_ROOT))

from settings import get_settings  # noqa: E402


def main() -> int:
    """Consulta /health/live y /health/ready del servicio local."""
    settings = get_settings()
    scheme = "https" if settings.TLS_ENABLED else "http"
    base_url = f"{scheme}://{settings.HOST}:{settings.PORT}"
    verify: str | bool = settings.HTTP_CLIENT_CA_CERT_PATH or True

    try:
        with httpx.Client(base_url=base_url, timeout=5.0, verify=verify) as client:
            live = client.get("/health/live")
            ready = client.get("/health/ready")
            if live.status_code == 200 and ready.status_code == 200:
                print(f"OK: {settings.SERVICE_NAME} saludable en {base_url}")
                return 0
            print(
                f"ERROR: live={live.status_code}, ready={ready.status_code}",
                file=sys.stderr,
            )
            return 1
    except httpx.HTTPError as exc:
        print(f"ERROR: No se pudo conectar con {base_url}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
