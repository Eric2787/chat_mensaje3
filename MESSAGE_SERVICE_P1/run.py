"""Punto de entrada ejecutable de MESSAGE_SERVICE_P1."""

from __future__ import annotations

import ssl

import uvicorn

from settings import get_settings


def build_uvicorn_kwargs() -> dict[str, object]:
    """Construye argumentos seguros para iniciar Uvicorn segun configuracion."""
    settings = get_settings()
    kwargs: dict[str, object] = {
        "app": "app.main:create_app",
        "factory": True,
        "host": settings.host,
        "port": settings.port,
        "workers": settings.workers,
        "log_level": settings.log_level.lower(),
        "access_log": False,
        "server_header": False,
        "date_header": True,
    }
    if settings.tls_enabled and settings.server_ssl_cert_path and settings.server_ssl_key_path:
        kwargs["ssl_certfile"] = str(settings.server_ssl_cert_path)
        kwargs["ssl_keyfile"] = str(settings.server_ssl_key_path)
        kwargs["ssl_version"] = ssl.PROTOCOL_TLS_SERVER
        if settings.tls_ca_cert_path:
            kwargs["ssl_ca_certs"] = str(settings.tls_ca_cert_path)
    return kwargs


def main() -> None:
    """Inicia el servidor ASGI de MESSAGE_SERVICE_P1."""
    uvicorn.run(**build_uvicorn_kwargs())


if __name__ == "__main__":
    main()
