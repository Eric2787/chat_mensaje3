"""Validador previo de variables de entorno y archivos TLS para FILES_SERVICE_P1."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from settings import get_settings


def main() -> int:
    """Valida Pydantic Settings y existencia de certificados cuando TLS esta habilitado."""
    settings = get_settings()

    if settings.tls_enabled:
        for label, path in (
            ("TLS_CA_CERT_PATH", settings.tls_ca_cert_path),
            ("TLS_CLIENT_CERT_PATH", settings.tls_client_cert_path),
            ("TLS_CLIENT_KEY_PATH", settings.tls_client_key_path),
            ("SERVER_SSL_CERT_PATH", settings.server_ssl_cert_path),
            ("SERVER_SSL_KEY_PATH", settings.server_ssl_key_path),
        ):
            if path is not None and not path.is_file():
                print(f"ERROR: {label} no apunta a un archivo existente: {path}", file=sys.stderr)
                return 1

    settings.files_storage_dir.mkdir(parents=True, exist_ok=True)
    print(
        f"Entorno validado para {settings.service_name} "
        f"({settings.environment}) en puerto {settings.port}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
