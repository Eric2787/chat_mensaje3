"""Valida entorno y configuracion para GATEWAY_SERVICE_P1."""

from __future__ import annotations

import sys
from pathlib import Path

SERVICE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVICE_ROOT))

from settings import Settings  # noqa: E402


def main() -> int:
    """Valida Pydantic Settings, clave publica JWT y rutas TLS."""
    try:
        settings = Settings()
    except Exception as exc:
        print(f"ERROR de configuracion: {exc}", file=sys.stderr)
        return 1

    if settings.JWT_PUBLIC_KEY_PATH and not Path(settings.JWT_PUBLIC_KEY_PATH).is_file():
        print(f"ERROR: Falta JWT_PUBLIC_KEY_PATH={settings.JWT_PUBLIC_KEY_PATH}", file=sys.stderr)
        return 1
    if settings.TLS_ENABLED:
        for attr in ("TLS_CERT_FILE", "TLS_KEY_FILE"):
            p = getattr(settings, attr)
            if p is None or not Path(p).is_file():
                print(f"ERROR: Falta {attr}={p}", file=sys.stderr)
                return 1
    print(f"Entorno validado correctamente para {settings.SERVICE_NAME}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
