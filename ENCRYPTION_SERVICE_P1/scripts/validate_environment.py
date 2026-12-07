"""Validador previo de variables de entorno para ENCRYPTION_SERVICE_P1."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from settings import Settings


def main() -> int:
    """Valida configuracion de ENCRYPTION_SERVICE_P1 antes del arranque."""
    try:
        cfg = Settings()
        print(
            f"Configuracion valida para {cfg.service_name} "
            f"(active_key_version={cfg.encryption_active_key_version}, port={cfg.port})."
        )
        return 0
    except Exception as exc:
        print(f"Configuracion invalida: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
