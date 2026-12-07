"""Excepciones y respuestas JSON normalizadas para MONITORING_SERVICE_P1."""

from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse


class MonitoringError(Exception):
    """Error controlado del servicio de monitoreo."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa el error normalizado."""
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or []


def build_error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    correlation_id: str,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    """Construye la respuesta JSON estandar {"error": {...}}."""
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "correlation_id": correlation_id,
                "details": details or [],
            }
        },
        headers={"X-Correlation-ID": correlation_id},
    )
