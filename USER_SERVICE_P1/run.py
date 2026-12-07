"""Punto de entrada ejecutable para USER_SERVICE_P1."""

from __future__ import annotations

import uvicorn

from settings import get_settings


def main() -> None:
    """Inicia Uvicorn con la configuracion validada del servicio de usuarios."""
    settings = get_settings()
    ssl_kwargs: dict[str, str] = {}
    if settings.TLS_ENABLED and settings.TLS_CERT_PATH and settings.TLS_KEY_PATH:
        ssl_kwargs["ssl_certfile"] = settings.TLS_CERT_PATH
        ssl_kwargs["ssl_keyfile"] = settings.TLS_KEY_PATH

    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        log_config=None,
        access_log=False,
        **ssl_kwargs,
    )


if __name__ == "__main__":
    main()
