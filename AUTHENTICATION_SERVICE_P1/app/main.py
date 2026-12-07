"""Ensamblaje de la aplicacion FastAPI para AUTHENTICATION_SERVICE_P1."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.error_handlers import register_exception_handlers
from app.api.middleware import RequestContextMiddleware
from app.api.routes.auth_routes import router as auth_router
from app.api.routes.health_routes import router as health_router
from app.domain.repositories.auth_repository import AuthRepository
from app.infrastructure.clients.audit_client import AuditServiceClient
from app.infrastructure.database.client_factory import create_infrastructure_clients
from app.infrastructure.logging.logger import configure_logging
from app.infrastructure.repositories.http_auth_repository import HttpAuthRepository
from app.security.jwt_provider import RS256JwtProvider
from app.security.password_hasher import Argon2PasswordService
from app.security.rate_limiter import SlidingWindowRateLimiter
from settings import Settings, get_settings


def create_app(
    *,
    settings: Settings | None = None,
    auth_repository_override: AuthRepository | None = None,
    audit_client_override: AuditServiceClient | None = None,
) -> FastAPI:
    """Fabrica de la aplicacion FastAPI con inyeccion opcional para pruebas."""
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
        if auth_repository_override is None or audit_client_override is None:
            infra_clients = create_infrastructure_clients(settings=cfg, logger=logger)

        application.state.settings = cfg
        application.state.logger = logger
        application.state.auth_repository = auth_repository_override or HttpAuthRepository(
            infra_clients.database_client  # type: ignore[union-attr]
        )
        application.state.audit_client = audit_client_override or infra_clients.audit_client  # type: ignore[union-attr]
        application.state.password_hasher = Argon2PasswordService(
            time_cost=cfg.ARGON2_TIME_COST,
            memory_cost=cfg.ARGON2_MEMORY_COST,
            parallelism=cfg.ARGON2_PARALLELISM,
        )
        if cfg.JWT_PRIVATE_KEY_PATH and cfg.JWT_PUBLIC_KEY_PATH:
            application.state.jwt_provider = RS256JwtProvider(
                private_key_path=cfg.JWT_PRIVATE_KEY_PATH,
                public_key_path=cfg.JWT_PUBLIC_KEY_PATH,
                issuer=cfg.JWT_ISSUER,
                audience=cfg.JWT_AUDIENCE,
                access_token_expire_minutes=cfg.ACCESS_TOKEN_EXPIRE_MINUTES,
            )
        else:
            application.state.jwt_provider = None
        application.state.rate_limiter = SlidingWindowRateLimiter(
            max_requests=cfg.RATE_LIMIT_REQUESTS,
            window_seconds=cfg.RATE_LIMIT_WINDOW_SECONDS,
        )
        try:
            yield
        finally:
            if infra_clients is not None:
                await infra_clients.close()

    application = FastAPI(
        title="AUTHENTICATION_SERVICE_P1",
        version="1.0.0",
        description="Servicio de autenticacion RS256, Argon2id y refresh tokens rotativos.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Correlation-ID", "X-Service-Token"],
    )
    application.add_middleware(RequestContextMiddleware, logger=logger)
    register_exception_handlers(application)

    application.include_router(health_router)
    application.include_router(auth_router)
    return application


app = create_app()
