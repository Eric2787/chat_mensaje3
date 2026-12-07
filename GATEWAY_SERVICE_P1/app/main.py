"""Fabrica de aplicacion FastAPI y ciclo de vida de GATEWAY_SERVICE_P1."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.clients.backend_proxy import BackendProxyClient, build_internal_ssl_context
from app.clients.resilience import CircuitBreakerRegistry
from app.logging_config import configure_logging
from app.metrics import GatewayMetricsRegistry
from app.middleware.correlation import CorrelationAndAuditMiddleware
from app.middleware.error_handler import register_exception_handlers
from app.middleware.rate_limit import IpRateLimitMiddleware, SlidingWindowRateLimiter
from app.middleware.request_size import RequestSizeLimitMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.routers.health import router as health_router
from app.routers.proxy import router as proxy_router
from app.routers.ws import router as ws_router
from app.security.jwt_validator import RS256JwtValidator
from app.security.service_token import ServiceTokenMinter
from app.settings import Settings, get_settings


def create_app(
    settings: Settings | None = None,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> FastAPI:
    """Construye la instancia FastAPI del API Gateway con todas sus capas defensivas."""
    cfg = settings or get_settings()
    logger = configure_logging(
        service_name=cfg.SERVICE_NAME,
        log_dir=cfg.LOG_DIR,
        log_level=cfg.LOG_LEVEL,
        max_bytes=cfg.LOG_MAX_BYTES,
        backup_count=cfg.LOG_BACKUP_COUNT,
    )
    metrics = GatewayMetricsRegistry()
    ip_rate_limiter = SlidingWindowRateLimiter(
        window_seconds=cfg.RATE_LIMIT_WINDOW_SECONDS,
        max_requests=cfg.RATE_LIMIT_IP_MAX_REQUESTS,
    )
    actor_rate_limiter = SlidingWindowRateLimiter(
        window_seconds=cfg.RATE_LIMIT_WINDOW_SECONDS,
        max_requests=cfg.RATE_LIMIT_ACTOR_MAX_REQUESTS,
    )
    circuit_breakers = CircuitBreakerRegistry(
        failure_threshold=cfg.CIRCUIT_BREAKER_FAILURE_THRESHOLD,
        recovery_timeout_seconds=cfg.CIRCUIT_BREAKER_RECOVERY_TIMEOUT_SECONDS,
        half_open_max_calls=cfg.CIRCUIT_BREAKER_HALF_OPEN_MAX_CALLS,
    )
    jwt_validator = RS256JwtValidator(
        public_key_pem=cfg.JWT_PUBLIC_KEY_PEM,
        public_key_path=cfg.JWT_PUBLIC_KEY_PATH,
        issuer=cfg.JWT_ISSUER,
        audience=cfg.JWT_AUDIENCE,
    )
    token_minter = ServiceTokenMinter(
        shared_secret=cfg.SERVICE_TOKEN_SHARED_SECRET.get_secret_value(),
        issuer=cfg.SERVICE_NAME,
        ttl_seconds=cfg.SERVICE_TOKEN_TTL_SECONDS,
    )
    internal_ssl_context = build_internal_ssl_context(cfg.INTERNAL_TLS_CA_FILE)

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(
        timeout=httpx.Timeout(
            timeout=cfg.HTTP_TIMEOUT_SECONDS,
            connect=cfg.HTTP_CONNECT_TIMEOUT_SECONDS,
        ),
        verify=internal_ssl_context,
        follow_redirects=False,
    )

    service_urls = {
        "AUTHENTICATION_SERVICE_P1": str(cfg.AUTH_SERVICE_URL),
        "USER_SERVICE_P1": str(cfg.USER_SERVICE_URL),
        "MESSAGE_SERVICE_P1": str(cfg.MESSAGE_SERVICE_URL),
        "HISTORY_SERVICE_P1": str(cfg.HISTORY_SERVICE_URL),
        "AUDIT_SERVICE_P1": str(cfg.AUDIT_SERVICE_URL),
        "FILES_SERVICE_P1": str(cfg.FILES_SERVICE_URL),
    }
    backend_proxy = BackendProxyClient(
        http_client=client,
        service_urls=service_urls,
        token_minter=token_minter,
        circuit_breakers=circuit_breakers,
        metrics=metrics,
        logger=logger,
        retry_max_attempts=cfg.RETRY_MAX_ATTEMPTS,
        retry_base_delay=cfg.RETRY_BASE_DELAY_SECONDS,
        retry_max_delay=cfg.RETRY_MAX_DELAY_SECONDS,
    )

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        """Gestiona cierre limpio del cliente HTTPX al apagar el servicio."""
        try:
            yield
        finally:
            if owns_client:
                await client.aclose()

    app = FastAPI(
        title="GATEWAY_SERVICE_P1",
        version="1.0.0",
        docs_url=None if cfg.ENVIRONMENT == "production" else "/docs",
        redoc_url=None,
        openapi_url=None if cfg.ENVIRONMENT == "production" else "/openapi.json",
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.logger = logger
    app.state.metrics = metrics
    app.state.ip_rate_limiter = ip_rate_limiter
    app.state.actor_rate_limiter = actor_rate_limiter
    app.state.circuit_breakers = circuit_breakers
    app.state.jwt_validator = jwt_validator
    app.state.token_minter = token_minter
    app.state.internal_ssl_context = internal_ssl_context
    app.state.backend_proxy = backend_proxy

    register_exception_handlers(app, logger)

    app.add_middleware(
        RequestSizeLimitMiddleware,
        max_bytes=cfg.MAX_REQUEST_SIZE_BYTES,
        file_max_bytes=cfg.MAX_FILE_UPLOAD_SIZE_BYTES,
    )
    app.add_middleware(IpRateLimitMiddleware, limiter=ip_rate_limiter, metrics=metrics)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Correlation-ID",
            "Idempotency-Key",
        ],
        expose_headers=["X-Correlation-ID", "X-Request-ID", "Retry-After"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CorrelationAndAuditMiddleware,
        logger=logger,
        metrics=metrics,
    )

    app.include_router(health_router)
    app.include_router(proxy_router)
    app.include_router(ws_router)
    return app
