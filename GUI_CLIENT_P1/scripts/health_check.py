"""Comprobacion de conectividad TLS hacia GATEWAY_SERVICE_P1 desde GUI_CLIENT_P1."""

from __future__ import annotations

import ssl
import sys
from pathlib import Path
from urllib.request import urlopen

SERVICE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVICE_ROOT))

from settings import get_settings  # noqa: E402


def main() -> int:
    """Verifica que el cliente GUI puede alcanzar /health/live del Gateway con TLS estricto."""
    settings = get_settings()
    ctx = ssl.create_default_context()
    if settings.TLS_CA_FILE:
        ctx.load_verify_locations(cafile=str(settings.TLS_CA_FILE))
    url = f"{settings.GATEWAY_BASE_URL}/health/live"
    with urlopen(url, timeout=5, context=ctx) as resp:  # nosec B310
        if resp.status != 200:
            print(f"ERROR: Gateway devolvio {resp.status}", file=sys.stderr)
            return 1
    print(f"OK: Gateway accesible desde GUI_CLIENT_P1 en {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
