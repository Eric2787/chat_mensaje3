"""Manejadores centralizados de excepciones en formato normalizado."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.domain.exceptions.auth_exceptions import AuthDomainError


def _error_payload(
    *,
    code: str,
    message: str,
    correlation_id: str,
    details: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    """Construye el cuerpo JSON normalizado de error."""
    return {
        "error": {
            "code": code,
            "message": message,
            "correlation_id": correlation_id,
            "details": details or [],
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Registra manejadores globales para errores de dominio, validacion y sistema."""

    @app.exception_handler(AuthDomainError)
    async def handle_auth_domain_error(request: Request, exc: AuthDomainError) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", "none")
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                code=exc.code,
                message=exc.message,
                correlation_id=correlation_id,
                details=exc.details,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", "none")
        details = [
            {
                "loc": ".".join(str(part) for part in err.get("loc", ())),
                "message": str(err.get("msg", "Invalid field")),
                "type": str(err.get("type", "validation_error")),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=_error_payload(
                code="VALIDATION_ERROR",
                message="Error de validacion en la solicitud.",
                correlation_id=correlation_id,
                details=details,
            ),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", "none")
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                code="HTTP_ERROR",
                message=str(exc.detail),
                correlation_id=correlation_id,
                details=[],
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", "none")
        return JSONResponse(
            status_code=500,
            content=_error_payload(
                code="INTERNAL_SERVER_ERROR",
                message="Error interno inesperado en el servidor.",
                correlation_id=correlation_id,
                details=[],
            ),
        )
