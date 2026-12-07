"""Punto de entrada ejecutable de DATABASE_SERVICE_P1."""

from __future__ import annotations

import uvicorn

from app.main import create_app
from settings import get_settings


def main() -> None:
    """Inicia el servidor Uvicorn con configuracion TLS opcional."""
    settings = get_settings()
    app = create_app(settings)
    uvicorn_kwargs: dict[str, object] = {
        "host": settings.host,
        "port": settings.port,
        "log_config": None,
        "access_log": False,
        "server_header": False,
        "date_header": False,
    }
    if settings.tls_enabled:
        uvicorn_kwargs["ssl_certfile"] = settings.tls_cert_file
        uvicorn_kwargs["ssl_keyfile"] = settings.tls_key_file
        if settings.tls_ca_file:
            uvicorn_kwargs["ssl_ca_certs"] = settings.tls_ca_file
    uvicorn.run(app, **uvicorn_kwargs)


if __name__ == "__main__":
    main()
