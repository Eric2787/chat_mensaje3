"""Fabrica FastAPI y ciclo de vida del poller de MONITORING_SERVICE_P1."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.logging_config import configure_logging
from app.metrics import MonitoringMetricsRegistry
from app.middleware import MonitoringMiddleware, register_exception_handlers
from app.routers.health import router as health_router
from app.routers.monitoring import router as monitoring_router
from app.services.alert_engine import AlertEngine
from app.services.poller import (
    MonitoringStateStore,
    ServicePoller,
    build_monitoring_ssl_context,
)
from app.settings import Settings, get_settings


def create_app(
    settings: Settings | None = None,
    *,
    http_client: httpx.AsyncClient | None = None,
    start_background_poller: bool = True,
) -> FastAPI:
    """Construye la aplicacion FastAPI de monitoreo y su sondeador asincrono."""
    cfg = settings or get_settings()
    logger = configure_logging(
        service_name=cfg.SERVICE_NAME,
        log_dir=cfg.LOG_DIR,
        log_level=cfg.LOG_LEVEL,
        max_bytes=cfg.LOG_MAX_BYTES,
        backup_count=cfg.LOG_BACKUP_COUNT,
    )
    metrics = MonitoringMetricsRegistry()
    alert_engine = AlertEngine(settings=cfg, logger=logger)
    state_store = MonitoringStateStore(settings=cfg, alert_engine=alert_engine)
    ssl_context = build_monitoring_ssl_context(cfg.TLS_CA_FILE)

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(
        timeout=httpx.Timeout(timeout=cfg.POLL_TIMEOUT_SECONDS),
        verify=ssl_context,
        follow_redirects=False,
    )
    poller = ServicePoller(
        settings=cfg,
        http_client=client,
        state_store=state_store,
        metrics_registry=metrics,
        logger=logger,
    )

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        """Inicia y detiene limpiamente la tarea de sondeo y el cliente HTTP."""
        stop_event = asyncio.Event()
        poller_task: asyncio.Task[None] | None = None
        if start_background_poller:
            poller_task = asyncio.create_task(poller.run_forever(stop_event))
        app_instance.state.poller_task = poller_task
        try:
            yield
        finally:
            stop_event.set()
            if poller_task is not None:
                poller_task.cancel()
                with suppress(asyncio.CancelledError):
                    await poller_task
            if owns_client:
                await client.aclose()

    app = FastAPI(
        title="MONITORING_SERVICE_P1",
        version="1.0.0",
        docs_url=None if cfg.ENVIRONMENT == "production" else "/docs",
        redoc_url=None,
        openapi_url=None if cfg.ENVIRONMENT == "production" else "/openapi.json",
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.logger = logger
    app.state.metrics = metrics
    app.state.alert_engine = alert_engine
    app.state.state_store = state_store
    app.state.poller = poller
    app.state.poller_task = None

    register_exception_handlers(app, logger)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.CORS_ALLOWED_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "OPTIONS"],
        allow_headers=["X-Correlation-ID"],
    )
    app.add_middleware(MonitoringMiddleware, logger=logger, metrics=metrics)

    app.include_router(health_router)
    app.include_router(monitoring_router)
    return app
