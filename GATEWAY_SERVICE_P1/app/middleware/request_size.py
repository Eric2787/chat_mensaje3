"""Middleware de control estricto de tamano maximo de peticion."""

from __future__ import annotations

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.exceptions import build_error_response
from app.logging_config import CORRELATION_ID_CTX


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Rechaza peticiones cuyo cuerpo supere MAX_REQUEST_SIZE_BYTES."""

    def __init__(
        self,
        app,
        *,
        max_bytes: int,
        file_max_bytes: int | None = None,
    ) -> None:  # type: ignore[no-untyped-def]
        """Configura el limite maximo permitido en bytes para peticiones y archivos."""
        super().__init__(app)
        self._max_bytes = max_bytes
        self._file_max_bytes = file_max_bytes or max_bytes

    def _effective_limit(self, request: Request) -> int:
        """Aplica el limite extendido unicamente en rutas de subida de archivos."""
        if request.url.path.startswith("/api/v1/files"):
            return self._file_max_bytes
        return self._max_bytes

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Verifica Content-Length y el cuerpo real antes de procesar la ruta."""
        correlation_id = getattr(request.state, "correlation_id", CORRELATION_ID_CTX.get())
        limit_bytes = self._effective_limit(request)
        content_length = request.headers.get("Content-Length")
        if content_length is not None:
            try:
                declared_size = int(content_length)
            except ValueError:
                return build_error_response(
                    status_code=400,
                    code="INVALID_CONTENT_LENGTH",
                    message="Encabezado Content-Length invalido.",
                    correlation_id=correlation_id,
                )
            if declared_size > limit_bytes:
                return build_error_response(
                    status_code=413,
                    code="PAYLOAD_TOO_LARGE",
                    message="La peticion excede el tamano maximo permitido.",
                    correlation_id=correlation_id,
                )

        if request.method in {"POST", "PUT", "PATCH"}:
            body = await request.body()
            if len(body) > limit_bytes:
                return build_error_response(
                    status_code=413,
                    code="PAYLOAD_TOO_LARGE",
                    message="La peticion excede el tamano maximo permitido.",
                    correlation_id=correlation_id,
                )

        return await call_next(request)
