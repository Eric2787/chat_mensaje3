"""Sondeador asincrono de salud y metricas con TLS estricto y timeouts explicitos."""

from __future__ import annotations

import asyncio
import logging
import ssl
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import certifi
import httpx

from app.logging_config import log_event
from app.metrics import MonitoringMetricsRegistry
from app.services.alert_engine import AlertEngine, ServiceHealthSnapshot
from app.services.prometheus_parser import parse_prometheus_text, summarize_service_metrics
from app.settings import Settings


def build_monitoring_ssl_context(ca_file: Path | None) -> ssl.SSLContext:
    """Construye contexto SSL estricto para sondeos con verificacion TLS obligatoria."""
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    if ca_file is not None:
        if not ca_file.exists():
            raise RuntimeError(f"No existe el archivo CA configurado: {ca_file}")
        context.load_verify_locations(cafile=str(ca_file))
    else:
        context.load_verify_locations(cafile=certifi.where())
    return context


class MonitoringStateStore:
    """Almacen concurrente del estado de servicios y alertas."""

    def __init__(self, settings: Settings, alert_engine: AlertEngine) -> None:
        """Inicializa el estado con todos los objetivos configurados."""
        self._lock = asyncio.Lock()
        self._alert_engine = alert_engine
        self._last_poll_utc: str | None = None
        self._snapshots: dict[str, ServiceHealthSnapshot] = {
            name: ServiceHealthSnapshot(
                service_name=name,
                base_url=str(url).rstrip("/"),
                live=False,
                ready=False,
                latency_ms=0.0,
                consecutive_failures=0,
                last_checked_utc="",
                error_detail="Pendiente de primer sondeo",
            )
            for name, url in settings.SERVICE_TARGETS.items()
        }

    async def update_snapshot(self, updated: ServiceHealthSnapshot) -> None:
        """Actualiza el snapshot de un servicio preservando su medicion previa."""
        async with self._lock:
            existing = self._snapshots.get(updated.service_name)
            if existing is not None and existing.metrics is not None:
                updated.previous_metrics = existing.metrics
            self._snapshots[updated.service_name] = updated

    async def finalize_cycle(self) -> tuple[dict[str, bool], list[str], int]:
        """Evalua alertas tras completar un ciclo de sondeo."""
        async with self._lock:
            self._last_poll_utc = datetime.now(UTC).isoformat()
            active_alerts = self._alert_engine.evaluate(self._snapshots)
            up_map = {
                name: (snap.live and snap.ready)
                for name, snap in self._snapshots.items()
            }
            failed = [
                name
                for name, snap in self._snapshots.items()
                if not (snap.live and snap.ready)
            ]
            return up_map, failed, len(active_alerts)

    async def get_consecutive_failures(self, service_name: str) -> int:
        """Devuelve el contador previo de fallos consecutivos de un servicio."""
        async with self._lock:
            snap = self._snapshots.get(service_name)
            return snap.consecutive_failures if snap is not None else 0

    async def get_status_summary(self) -> dict[str, Any]:
        """Retorna el resumen global del cluster monitoreado."""
        async with self._lock:
            total = len(self._snapshots)
            up_count = sum(1 for s in self._snapshots.values() if s.live and s.ready)
            down_count = sum(1 for s in self._snapshots.values() if not s.live)
            degraded_count = total - up_count - down_count
            active_alerts = self._alert_engine.list_alerts(include_resolved=False)

            has_critical = any(a["severity"] == "CRITICAL" for a in active_alerts)
            if has_critical or down_count > 0:
                overall = "CRITICAL"
            elif degraded_count > 0 or active_alerts:
                overall = "DEGRADED"
            elif self._last_poll_utc is None:
                overall = "INITIALIZING"
            else:
                overall = "HEALTHY"

            return {
                "overall_status": overall,
                "services_total": total,
                "services_up": up_count,
                "services_degraded": degraded_count,
                "services_down": down_count,
                "active_alerts_count": len(active_alerts),
                "last_poll_utc": self._last_poll_utc,
            }

    async def list_services(self) -> list[dict[str, Any]]:
        """Retorna el detalle actual de cada servicio monitoreado."""
        async with self._lock:
            items: list[dict[str, Any]] = []
            for name in sorted(self._snapshots):
                snap = self._snapshots[name]
                items.append(
                    {
                        "service_name": snap.service_name,
                        "base_url": snap.base_url,
                        "live": snap.live,
                        "ready": snap.ready,
                        "latency_ms": round(snap.latency_ms, 2),
                        "consecutive_failures": snap.consecutive_failures,
                        "last_checked_utc": snap.last_checked_utc,
                        "error_detail": snap.error_detail,
                        "metrics_summary": (
                            {
                                "total_http_requests": snap.metrics.total_http_requests,
                                "total_http_5xx": snap.metrics.total_http_5xx,
                                "open_circuit_breakers": snap.metrics.open_circuit_breakers,
                                "oracle_pool_degraded": snap.metrics.oracle_pool_degraded,
                                "encryption_failures_total": (
                                    snap.metrics.encryption_failures_total
                                ),
                                "audit_rejections_total": snap.metrics.audit_rejections_total,
                                "raw_samples_count": snap.metrics.raw_samples_count,
                            }
                            if snap.metrics is not None
                            else None
                        ),
                    }
                )
            return items

    async def list_alerts(self, *, include_resolved: bool = False) -> list[dict[str, Any]]:
        """Retorna alertas activas o historicas."""
        async with self._lock:
            return self._alert_engine.list_alerts(include_resolved=include_resolved)


class ServicePoller:
    """Ejecuta ciclos de sondeo sobre /health/live, /health/ready y /metrics."""

    def __init__(
        self,
        *,
        settings: Settings,
        http_client: httpx.AsyncClient,
        state_store: MonitoringStateStore,
        metrics_registry: MonitoringMetricsRegistry,
        logger: logging.Logger,
    ) -> None:
        """Inicializa el sondeador con cliente HTTPX y almacen de estado."""
        self._settings = settings
        self._client = http_client
        self._store = state_store
        self._metrics = metrics_registry
        self._logger = logger

    async def poll_once(self) -> None:
        """Sondea en paralelo todos los servicios configurados y evalua alertas."""
        tasks = [
            self._poll_service(name, str(url).rstrip("/"))
            for name, url in self._settings.SERVICE_TARGETS.items()
        ]
        snapshots = await asyncio.gather(*tasks)
        for snap in snapshots:
            await self._store.update_snapshot(snap)

        up_map, failed_services, active_alerts_count = await self._store.finalize_cycle()
        self._metrics.record_poll_cycle(
            service_up_map=up_map,
            failed_services=failed_services,
            active_alerts_count=active_alerts_count,
        )

    async def _poll_service(self, service_name: str, base_url: str) -> ServiceHealthSnapshot:
        """Sondea /health/live, /health/ready y /metrics de un microservicio individual."""
        prev_failures = await self._store.get_consecutive_failures(service_name)
        started = time.perf_counter()
        live_ok = False
        ready_ok = False
        readiness_payload: dict[str, object] | None = None
        parsed_metrics = None
        errors: list[str] = []

        try:
            live_resp = await self._client.get(f"{base_url}/health/live")
            live_ok = live_resp.status_code == 200
            if not live_ok:
                errors.append(f"/health/live HTTP {live_resp.status_code}")
        except httpx.HTTPError as exc:
            errors.append(f"/health/live error: {type(exc).__name__}")

        try:
            ready_resp = await self._client.get(f"{base_url}/health/ready")
            ready_ok = ready_resp.status_code == 200
            if not ready_ok:
                errors.append(f"/health/ready HTTP {ready_resp.status_code}")
            if "application/json" in ready_resp.headers.get("content-type", "").lower():
                parsed_json = ready_resp.json()
                if isinstance(parsed_json, dict):
                    readiness_payload = parsed_json
        except (httpx.HTTPError, ValueError) as exc:
            errors.append(f"/health/ready error: {type(exc).__name__}")

        try:
            metrics_resp = await self._client.get(f"{base_url}/metrics")
            if metrics_resp.status_code == 200:
                samples = parse_prometheus_text(metrics_resp.text)
                parsed_metrics = summarize_service_metrics(samples, readiness_payload)
            else:
                errors.append(f"/metrics HTTP {metrics_resp.status_code}")
        except httpx.HTTPError as exc:
            errors.append(f"/metrics error: {type(exc).__name__}")

        elapsed_ms = (time.perf_counter() - started) * 1000.0
        healthy = live_ok and ready_ok
        consecutive_failures = 0 if healthy else prev_failures + 1
        error_detail = "; ".join(errors) if errors else None

        if not healthy:
            log_event(
                self._logger,
                logging.WARNING,
                "monitoring_service_poll_degraded",
                f"Sondeo con incidencias en {service_name}: {error_detail}",
                duration_ms=elapsed_ms,
                result="degraded",
                extra_fields={
                    "target_service": service_name,
                    "consecutive_failures": consecutive_failures,
                },
            )

        return ServiceHealthSnapshot(
            service_name=service_name,
            base_url=base_url,
            live=live_ok,
            ready=ready_ok,
            latency_ms=elapsed_ms,
            consecutive_failures=consecutive_failures,
            last_checked_utc=datetime.now(UTC).isoformat(),
            error_detail=error_detail,
            metrics=parsed_metrics,
        )

    async def run_forever(self, stop_event: asyncio.Event) -> None:
        """Bucle de sondeo periodico controlado por evento de parada."""
        while not stop_event.is_set():
            await self.poll_once()
            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=self._settings.POLL_INTERVAL_SECONDS,
                )
            except TimeoutError:
                continue
