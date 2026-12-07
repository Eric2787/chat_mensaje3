"""Fabrica de aplicacion FastAPI de FILES_SERVICE_P1."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.dependencies import ServiceContainer
from app.api.routes import files, health
from app.domain.exceptions import ServiceBaseError
from app.infrastructure.logging.logger import configure_logging, log_structured_event
from app.schemas.errors import ErrorPayload, NormalizedErrorResponse
from app.security.headers import SecurityHeadersMiddleware
from app.utils.correlation import (
    actor_id_ctx,
    correlation_id_ctx,
    get_correlation_id,
    request_id_ctx,
    sanitize_trace_id,
    source_ip_ctx,
)
from app.utils.metrics import metrics_registry
from settings import Settings, get_settings


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    correlation_id: str,
    details: list[dict[str, object]] | None = None,
) -> JSONResponse:
    """Construye respuesta JSON con el formato normalizado obligatorio."""
    envelope = NormalizedErrorResponse(
        error=ErrorPayload(
            code=code,
            message=message,
            correlation_id=correlation_id,
            details=details or [],
        )
    )
    return JSONResponse(status_code=status_code, content=envelope.model_dump())


def create_app(
    settings: Settings | None = None,
    *,
    container: ServiceContainer | None = None,
) -> FastAPI:
    """Construye y configura la instancia ASGI de FILES_SERVICE_P1."""
    active_settings = settings or get_settings()
    configure_logging(
        service_name=active_settings.service_name,
        log_level=active_settings.log_level,
        log_dir=active_settings.log_dir,
        max_bytes=active_settings.log_max_bytes,
        backup_count=active_settings.log_backup_count,
    )

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        """Inicializa y cierra el contenedor de dependencias HTTPX y almacenamiento."""
        active_container = container or ServiceContainer.build(active_settings)
        app_instance.state.container = active_container
        log_structured_event(
            level=logging.INFO,
            event_name="service_started",
            result="SUCCESS",
            details={"environment": active_settings.environment, "port": active_settings.port},
        )
        try:
            yield
        finally:
            await active_container.close()
            log_structured_event(
                level=logging.INFO,
                event_name="service_stopped",
                result="SUCCESS",
            )

    app = FastAPI(
        title="FILES_SERVICE_P1",
        version=active_settings.service_version,
        docs_url="/docs" if active_settings.environment != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    if container is not None:
        app.state.container = container

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Correlation-ID",
            "X-Request-ID",
            "Idempotency-Key",
        ],
    )

    @app.middleware("http")
    async def correlation_and_observability_middleware(request: Request, call_next):
        """Asigna contexto de trazabilidad, mide latencia y registra acceso JSON."""
        started = time.perf_counter()
        correlation_id = sanitize_trace_id(request.headers.get("x-correlation-id"))
        request_id = sanitize_trace_id(request.headers.get("x-request-id"))
        client_ip = request.client.host if request.client and request.client.host else "0.0.0.0"

        token_corr = correlation_id_ctx.set(correlation_id)
        token_req = request_id_ctx.set(request_id)
        token_ip = source_ip_ctx.set(client_ip)
        token_actor = actor_id_ctx.set("anonymous")

        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Correlation-ID"] = correlation_id
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            elapsed_seconds = time.perf_counter() - started
            duration_ms = elapsed_seconds * 1000.0
            route = request.scope.get("route")
            metric_path = getattr(route, "path", request.url.path)

            metrics_registry.inc(
                "files_service_http_requests_total",
                {
                    "method": request.method,
                    "path": metric_path,
                    "status_code": str(status_code),
                },
            )
            metrics_registry.inc(
                "files_service_http_duration_ms_sum",
                {"method": request.method, "path": metric_path},
                amount=duration_ms,
            )

            log_structured_event(
                level=logging.INFO if status_code < 500 else logging.ERROR,
                event_name="http_request_completed",
                result="SUCCESS" if status_code < 400 else "ERROR",
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                duration_ms=duration_ms,
                correlation_id=correlation_id,
                request_id=request_id,
                source_ip=client_ip,
            )
            correlation_id_ctx.reset(token_corr)
            request_id_ctx.reset(token_req)
            source_ip_ctx.reset(token_ip)
            actor_id_ctx.reset(token_actor)

    @app.exception_handler(ServiceBaseError)
    async def handle_service_error(_: Request, exc: ServiceBaseError) -> JSONResponse:
        """Maneja excepciones de dominio y dependencias externas."""
        return _error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            correlation_id=get_correlation_id(),
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        """Maneja errores de validacion Pydantic sin exponer datos sensibles."""
        safe_details = [
            {
                "field": ".".join(str(loc) for loc in err.get("loc", [])),
                "message": str(err.get("msg", "Valor invalido.")),
            }
            for err in exc.errors()
        ]
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
            message="La solicitud contiene campos invalidos o incompletos.",
            correlation_id=get_correlation_id(),
            details=safe_details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Normaliza excepciones HTTP estandar de Starlette/FastAPI."""
        return _error_response(
            status_code=exc.status_code,
            code=f"HTTP_{exc.status_code}",
            message=str(exc.detail) if exc.detail else "Error HTTP.",
            correlation_id=get_correlation_id(),
        )

    @app.exception_handler(Exception)
    async def handle_unhandled_error(_: Request, exc: Exception) -> JSONResponse:
        """Captura errores inesperados sin filtrar trazas internas."""
        log_structured_event(
            level=logging.ERROR,
            event_name="unhandled_exception",
            result="ERROR",
            status_code=500,
            details={"exception_type": type(exc).__name__},
        )
        return _error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_SERVER_ERROR",
            message="Error interno procesando la solicitud.",
            correlation_id=get_correlation_id(),
        )

    app.include_router(health.router)
    app.include_router(files.router)
    return app
