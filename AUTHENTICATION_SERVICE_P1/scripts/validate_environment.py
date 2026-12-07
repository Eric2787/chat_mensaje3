"""Valida configuracion y artefactos requeridos antes de arrancar el servicio."""

from __future__ import annotations

import sys
from pathlib import Path

SERVICE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVICE_ROOT))

from settings import Settings  # noqa: E402


def main() -> int:
    """Valida Pydantic Settings, llaves RSA RS256 y rutas TLS/mTLS."""
    try:
        settings = Settings()
    except Exception as exc:
        print(f"ERROR de configuracion: {exc}", file=sys.stderr)
        return 1

    required_files: list[tuple[str, str]] = []
    if settings.JWT_PRIVATE_KEY_PATH:
        required_files.append(("JWT_PRIVATE_KEY_PATH", settings.JWT_PRIVATE_KEY_PATH))
    if settings.JWT_PUBLIC_KEY_PATH:
        required_files.append(("JWT_PUBLIC_KEY_PATH", settings.JWT_PUBLIC_KEY_PATH))
    if settings.TLS_ENABLED:
        required_files.append(("TLS_CERT_PATH", settings.TLS_CERT_PATH or ""))
        required_files.append(("TLS_KEY_PATH", settings.TLS_KEY_PATH or ""))
    if settings.HTTP_CLIENT_CERT_PATH and settings.HTTP_CLIENT_KEY_PATH:
        required_files.append(("HTTP_CLIENT_CERT_PATH", settings.HTTP_CLIENT_CERT_PATH))
        required_files.append(("HTTP_CLIENT_KEY_PATH", settings.HTTP_CLIENT_KEY_PATH))

    missing = [
        f"{name}={path}" for name, path in required_files if not Path(path).is_file()
    ]
    if missing:
        print("ERROR: Faltan archivos requeridos: " + ", ".join(missing), file=sys.stderr)
        return 1

    print(f"Entorno validado correctamente para {settings.SERVICE_NAME}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
