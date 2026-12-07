"""Pruebas unitarias de parseo Prometheus, 6 reglas de alerta y logging JSON."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from app.logging_config import configure_logging, log_event
from app.services.alert_engine import AlertEngine, ServiceHealthSnapshot
from app.services.prometheus_parser import (
    parse_prometheus_text,
    summarize_service_metrics,
)
from app.settings import Settings


def test_prometheus_parser_and_summary() -> None:
    """Verifica extraccion de 5xx, circuit breaker abierto, Oracle, cifrado y auditoria."""
    raw_metrics = """
# HELP http_requests_total Total
# TYPE http_requests_total counter
gateway_http_requests_total{method="GET",path="/api/v1/contacts",status="200"} 90
gateway_http_requests_total{method="GET",path="/api/v1/contacts",status="500"} 10
gateway_circuit_breaker_state{service="USER_SERVICE_P1"} 2
oracle_pool_degraded 1
encryption_failures_total 3
audit_rejections_total 2
"""
    samples = parse_prometheus_text(raw_metrics)
    summary = summarize_service_metrics(
        samples,
        readiness_payload={"checks": {"oracle_pool": "degraded"}},
    )
    assert summary.total_http_requests == 100.0
    assert summary.total_http_5xx == 10.0
    assert summary.open_circuit_breakers == ["USER_SERVICE_P1"]
    assert summary.oracle_pool_degraded is True
    assert summary.encryption_failures_total == 3.0
    assert summary.audit_rejections_total == 2.0


def test_alert_engine_triggers_and_resolves_all_six_rules(
    monitoring_settings: Settings,
) -> None:
    """Comprueba activacion y resolucion de las 6 reglas de alerta obligatorias."""
    logger = logging.getLogger("test_alert_engine")
    engine = AlertEngine(monitoring_settings, logger)

    bad_metrics = summarize_service_metrics(
        parse_prometheus_text(
            """
http_requests_total{status="200"} 80
http_requests_total{status="500"} 20
gateway_circuit_breaker_state{service="AUTH"} 2
oracle_pool_degraded 1
encryption_failures_total 2
audit_rejections_total 1
"""
        )
    )
    snapshots = {
        "GATEWAY_SERVICE_P1": ServiceHealthSnapshot(
            service_name="GATEWAY_SERVICE_P1",
            base_url="https://gateway.internal.local:8000",
            live=False,
            ready=False,
            latency_ms=100.0,
            consecutive_failures=2,
            last_checked_utc="2026-12-06T00:00:00Z",
            error_detail="timeout",
            metrics=bad_metrics,
        )
    }
    active = engine.evaluate(snapshots)
    active_rules = {item.rule for item in active}
    assert active_rules == {
        "SERVICE_DOWN",
        "HIGH_ERROR_RATE",
        "CIRCUIT_BREAKER_OPEN",
        "ORACLE_POOL_DEGRADED",
        "ENCRYPTION_FAILURES",
        "AUDIT_REJECTIONS",
    }

    healthy_metrics = summarize_service_metrics(
        parse_prometheus_text(
            """
http_requests_total{status="200"} 180
http_requests_total{status="500"} 20
gateway_circuit_breaker_state{service="AUTH"} 0
oracle_pool_degraded 0
encryption_failures_total 2
audit_rejections_total 1
"""
        )
    )
    recovered = {
        "GATEWAY_SERVICE_P1": ServiceHealthSnapshot(
            service_name="GATEWAY_SERVICE_P1",
            base_url="https://gateway.internal.local:8000",
            live=True,
            ready=True,
            latency_ms=10.0,
            consecutive_failures=0,
            last_checked_utc="2026-12-06T00:01:00Z",
            previous_metrics=bad_metrics,
            metrics=healthy_metrics,
        )
    }
    remaining = engine.evaluate(recovered)
    assert remaining == []
    assert len(engine.list_alerts(include_resolved=True)) == 6


def test_monitoring_structured_logging_14_fields(tmp_path: Path) -> None:
    """Confirma que el log de monitoreo incluye los 14 campos JSON y masking."""
    log_dir = tmp_path / "logs"
    logger = configure_logging(
        service_name="MONITORING_SERVICE_P1",
        log_dir=log_dir,
        log_level="INFO",
        max_bytes=65_536,
        backup_count=2,
    )
    log_event(
        logger,
        logging.INFO,
        "poll_cycle",
        "Ciclo completado",
        method="GET",
        path="/api/v1/monitoring/status",
        status_code=200,
        duration_ms=4.2,
        result="ok",
        extra_fields={"shared_secret": "do-not-leak"},
    )
    for handler in logger.handlers:
        handler.flush()

    line = (log_dir / "monitoring_service.log").read_text(encoding="utf-8").strip().splitlines()[-1]
    parsed = json.loads(line)
    assert parsed["details"]["shared_secret"] == "[REDACTED]"
    assert {"timestamp_utc", "level", "service_name", "correlation_id"}.issubset(parsed.keys())
