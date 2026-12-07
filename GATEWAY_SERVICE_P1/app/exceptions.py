"""Excepciones normalizadas y construccion segura de respuestas de error del Gateway."""

from __future__ import annotations

import re
from typing import Any

from fastapi.responses import JSONResponse

_INTERNAL_ENDPOINT_PATTERN = re.compile(
    r"https?://[A-Za-z0-9._-]+(?::\d+)?|wss?://[A-Za-z0-9._-]+(?::\d+)?|\b(?:\d{1,3}\.){3}\d{1,3}\b"
)


def sanitize_external_message(message: str) -> str:
    """Elimina direcciones IP internas o URLs internas de mensajes expuestos al cliente."""
    return _INTERNAL_ENDPOINT_PATTERN.sub("[REDACTED_ENDPOINT]", message)


class GatewayError(Exception):
    """Excepcion base normalizada para errores manejados en GATEWAY_SERVICE_P1."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Inicializa el error HTTP con codigo canonico y detalles seguros."""
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = sanitize_external_message(message)
        self.details = details or []
        self.headers = headers or {}


def build_error_payload(
    code: str,
    message: str,
    correlation_id: str,
    details: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Construye el contrato JSON normalizado de errores para todos los servicios."""
    return {
        "error": {
            "code": code,
            "message": sanitize_external_message(message),
            "correlation_id": correlation_id,
            "details": details or [],
        }
    }


def build_error_response(
    status_code: int,
    code: str,
    message: str,
    correlation_id: str,
    details: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Devuelve una JSONResponse con el formato normalizado de error."""
    response_headers = {"X-Correlation-ID": correlation_id}
    if headers:
        response_headers.update(headers)
    return JSONResponse(
        status_code=status_code,
        content=build_error_payload(
            code=code,
            message=message,
            correlation_id=correlation_id,
            details=details,
        ),
        headers=response_headers,
    )
