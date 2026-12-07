"""Verificacion de salud HTTP para MONITORING_SERVICE_P1."""

from __future__ import annotations

import ssl
import sys
from pathlib import Path
from urllib.request import urlopen

SERVICE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVICE_ROOT))

from settings import get_settings  # noqa: E402


def main() -> int:
    """Consulta /health/live y /health/ready del servicio de monitoreo."""
    settings = get_settings()
    scheme = "https" if settings.TLS_ENABLED else "http"
    host = "127.0.0.1" if settings.HOST == "0.0.0.0" else settings.HOST
    base_url = f"{scheme}://{host}:{settings.PORT}"
    ctx = ssl.create_default_context()
    if settings.TLS_CA_FILE:
        ctx.load_verify_locations(cafile=str(settings.TLS_CA_FILE))

    for endpoint in ("/health/live", "/health/ready"):
        with urlopen(f"{base_url}{endpoint}", timeout=5, context=ctx) as resp:  # nosec B310
            if resp.status != 200:
                print(f"ERROR: {endpoint} devolvio {resp.status}", file=sys.stderr)
                return 1
    print(f"OK: MONITORING_SERVICE_P1 saludable en {base_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
