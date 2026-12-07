"""Punto de entrada ASGI para ejecutar GATEWAY_SERVICE_P1 con Uvicorn."""

from __future__ import annotations

import uvicorn

from app.main import create_app
from app.settings import get_settings


def main() -> None:
    """Carga configuracion validada y arranca el servidor HTTP/HTTPS del Gateway."""
    settings = get_settings()
    app = create_app(settings)

    ssl_kwargs: dict[str, str] = {}
    if settings.TLS_ENABLED:
        ssl_kwargs["ssl_certfile"] = str(settings.TLS_CERT_FILE)
        ssl_kwargs["ssl_keyfile"] = str(settings.TLS_KEY_FILE)

    uvicorn.run(
        app,
        host=settings.HOST,
        port=settings.PORT,
        log_config=None,
        server_header=False,
        date_header=False,
        **ssl_kwargs,
    )


if __name__ == "__main__":
    main()
