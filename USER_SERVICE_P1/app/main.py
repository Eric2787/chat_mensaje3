"""Ensamblaje de la aplicacion FastAPI para USER_SERVICE_P1."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.error_handlers import register_exception_handlers
from app.api.middleware import RequestContextMiddleware
from app.api.routes.contact_routes import blocks_router, contacts_router
from app.api.routes.health_routes import router as health_router
from app.api.routes.user_routes import router as user_router
from app.domain.repositories.user_repository import UserRepository
from app.infrastructure.clients.audit_client import AuditServiceClient
from app.infrastructure.database.client_factory import create_infrastructure_clients
from app.infrastructure.logging.logger import configure_logging
from app.infrastructure.repositories.http_user_repository import HttpUserRepository
from app.security.jwt_verifier import RS256JwtVerifier
from settings import Settings, get_settings


def create_app(
    *,
    settings: Settings | None = None,
    user_repository_override: UserRepository | None = None,
    audit_client_override: AuditServiceClient | None = None,
) -> FastAPI:
    """Fabrica de la aplicacion FastAPI con soporte de inyeccion en tests."""
    cfg = settings or get_settings()
    logger = configure_logging(
        service_name=cfg.SERVICE_NAME,
        service_instance_id=cfg.SERVICE_INSTANCE_ID,
        log_level=cfg.LOG_LEVEL,
        log_file_path=cfg.LOG_FILE_PATH,
        max_bytes=cfg.LOG_MAX_BYTES,
        backup_count=cfg.LOG_BACKUP_COUNT,
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        infra_clients = None
        if user_repository_override is None or audit_client_override is None:
            infra_clients = create_infrastructure_clients(settings=cfg, logger=logger)

        application.state.settings = cfg
        application.state.logger = logger
        application.state.user_repository = user_repository_override or HttpUserRepository(
            infra_clients.database_client  # type: ignore[union-attr]
        )
        application.state.audit_client = audit_client_override or infra_clients.audit_client  # type: ignore[union-attr]
        application.state.jwt_verifier = (
            RS256JwtVerifier(
                public_key_path=cfg.JWT_PUBLIC_KEY_PATH,
                issuer=cfg.JWT_ISSUER,
                audience=cfg.JWT_AUDIENCE,
            )
            if cfg.JWT_PUBLIC_KEY_PATH
            else None
        )
        try:
            yield
        finally:
            if infra_clients is not None:
                await infra_clients.close()

    application = FastAPI(
        title="USER_SERVICE_P1",
        version="1.0.0",
        description="Servicio de perfiles, busqueda, contactos, bloqueos y privacidad.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Correlation-ID", "X-Service-Token"],
    )
    application.add_middleware(RequestContextMiddleware, logger=logger)
    register_exception_handlers(application)

    application.include_router(health_router)
    application.include_router(user_router)
    application.include_router(contacts_router)
    application.include_router(blocks_router)
    return application


app = create_app()
