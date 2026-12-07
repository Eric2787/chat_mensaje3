"""Valida configuracion y disponibilidad de Tkinter para GUI_CLIENT_P1."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SERVICE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVICE_ROOT))

from settings import Settings  # noqa: E402


def main() -> int:
    """Valida Pydantic Settings y verifica modulo tkinter y certificado CA."""
    try:
        settings = Settings()
    except Exception as exc:
        print(f"ERROR de configuracion: {exc}", file=sys.stderr)
        return 1

    if not settings.HEADLESS_MODE and importlib.util.find_spec("tkinter") is None:
        print("ERROR: Falta tkinter en el interprete Python.", file=sys.stderr)
        return 1
    if settings.TLS_CA_FILE and not Path(settings.TLS_CA_FILE).is_file():
        print(f"ERROR: Falta TLS_CA_FILE={settings.TLS_CA_FILE}", file=sys.stderr)
        return 1
    print(f"Entorno validado correctamente para {settings.SERVICE_NAME} -> {settings.GATEWAY_BASE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
