"""Fabrica de aplicacion FastAPI para DATABASE_SERVICE_P1."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.routes.audit_encryption import router as audit_encryption_router
from app.api.routes.auth import router as auth_router
from app.api.routes.contacts_blocks import router as contacts_blocks_router
from app.api.routes.conversations_messages import router as conversations_messages_router
from app.api.routes.files import router as files_router
from app.api.routes.health import router as health_router
from app.api.routes.users import router as users_router
from app.application.services.database_service import DatabaseApplicationService
from app.domain.repositories.interfaces import DatabaseRepository
from app.infrastructure.database.oracle_pool import OraclePoolManager
from app.infrastructure.logging.logger import configure_logger, log_structured
from app.infrastructure.repositories.in_memory_backend import InMemoryDatabaseBackend
from app.infrastructure.repositories.oracle_backend import OracleDatabaseBackend
from app.security.service_auth import ServiceAuthVerifier
from app.utils.correlation import set_request_context
from app.utils.errors import register_exception_handlers
from app.utils.metrics import metrics_registry
from settings import Settings, get_settings


def _build_repository(settings: Settings) -> tuple[DatabaseRepository, OraclePoolManager | None]:
    """Construye el backend Oracle Thin o InMemory segun DB_BACKEND."""
    if settings.db_backend == "memory":
        return InMemoryDatabaseBackend(), None

    pool = OraclePoolManager(
        user=settings.oracle_user or "",
        password=settings.oracle_password.get_secret_value() if settings.oracle_password else "",
        dsn=settings.oracle_dsn or "",
        pool_min=settings.oracle_pool_min,
        pool_max=settings.oracle_pool_max,
        pool_increment=settings.oracle_pool_increment,
        pool_timeout=settings.oracle_pool_timeout,
        call_timeout_ms=settings.oracle_call_timeout_ms,
    )
    return OracleDatabaseBackend(pool), pool


class ObservabilityMiddleware:
    """Middleware ASGI puro para correlation_id, cabeceras de seguridad, metricas y logging JSON."""

    def __init__(self, app: ASGIApp, logger: logging.Logger) -> None:
        """Inicializa middleware con la app ASGI y el logger configurado."""
        self._app = app
        self._logger = logger

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Intercepta peticiones HTTP inyectando trazabilidad y registrando metricas."""
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        start = time.perf_counter()
        raw_headers = {
            k.decode("latin1").lower(): v.decode("latin1")
            for k, v in scope.get("headers", [])
        }
        correlation_id, request_id, actor_id = set_request_context(
            correlation_id=raw_headers.get("x-correlation-id"),
            request_id=raw_headers.get("x-request-id"),
            actor_id="anonymous",
        )
        state = scope.setdefault("state", {})
        state["correlation_id"] = correlation_id
        state["request_id"] = request_id
        state["actor_id"] = actor_id
        client = scope.get("client")
        source_ip = client[0] if client else "unknown"
        method = str(scope.get("method", "GET"))
        path = str(scope.get("path", ""))
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                headers = list(message.get("headers", []))
                existing = {hk.decode("latin1").lower() for hk, _ in headers}
                extra_headers = [
                    (b"x-correlation-id", correlation_id.encode("utf-8")),
                    (b"x-request-id", request_id.encode("utf-8")),
                    (b"x-content-type-options", b"nosniff"),
                    (b"cache-control", b"no-store"),
                ]
                for hk, hv in extra_headers:
                    if hk.decode("latin1") not in existing:
                        headers.append((hk, hv))
                message["headers"] = headers
            await send(message)

        try:
            await self._app(scope, receive, send_wrapper)
        finally:
            duration_ms = (time.perf_counter() - start) * 1000.0
            actor = str(scope.get("state", {}).get("actor_id", actor_id))
            metrics_registry.inc(
                "http_requests_total",
                {"method": method, "path": path, "status": str(status_code)},
            )
            log_structured(
                self._logger,
                logging.INFO if status_code < 400 else logging.WARNING,
                "http_request_completed",
                correlation_id=correlation_id,
                request_id=request_id,
                actor_id=actor,
                source_ip=source_ip,
                method=method,
                path=path,
                status_code=status_code,
                duration_ms=duration_ms,
                result="SUCCESS" if status_code < 400 else "FAILURE",
            )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Crea y configura la instancia FastAPI de DATABASE_SERVICE_P1."""
    cfg = settings or get_settings()
    logger = configure_logger(
        service_name=cfg.service_name,
        service_instance_id=cfg.service_instance_id,
        log_level=cfg.log_level,
        log_file_path=cfg.log_file_path,
        max_bytes=cfg.log_max_bytes,
        backup_count=cfg.log_backup_count,
    )
    repository, pool_manager = _build_repository(cfg)
    database_service = DatabaseApplicationService(repository)
    verifier = ServiceAuthVerifier.from_settings(
        required=cfg.service_auth_required,
        expected_audience=cfg.service_auth_audience,
        allowed_issuers=cfg.parsed_allowed_issuers(),
        public_keys_json=cfg.service_auth_public_keys_json,
        public_keys_dir=cfg.service_auth_public_keys_dir,
        clock_skew_seconds=cfg.service_auth_clock_skew_seconds,
        jti_ttl_seconds=cfg.service_auth_jti_ttl_seconds,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        log_structured(
            logger,
            logging.INFO,
            "service_startup",
            path="/startup",
            result=f"backend={cfg.db_backend}",
        )
        try:
            yield
        finally:
            if pool_manager is not None:
                pool_manager.close()
            log_structured(
                logger,
                logging.INFO,
                "service_shutdown",
                path="/shutdown",
                result="STOPPED",
            )

    app = FastAPI(
        title="DATABASE_SERVICE_P1",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.logger = logger
    app.state.database_service = database_service
    app.state.service_auth_verifier = verifier

    cors_origins = cfg.parsed_cors_origins()
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Authorization", "X-Service-Token", "X-Correlation-ID", "Content-Type"],
        )

    app.add_middleware(ObservabilityMiddleware, logger=logger)
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(users_router)
    app.include_router(contacts_blocks_router)
    app.include_router(auth_router)
    app.include_router(conversations_messages_router)
    app.include_router(files_router)
    app.include_router(audit_encryption_router)
    return app
