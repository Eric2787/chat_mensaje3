"""Motor de evaluacion de reglas de alerta de MONITORING_SERVICE_P1."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from app.logging_config import log_event
from app.services.prometheus_parser import ParsedServiceMetrics
from app.settings import Settings

AlertSeverity = Literal["CRITICAL", "HIGH", "MEDIUM"]


@dataclass(slots=True)
class ServiceHealthSnapshot:
    """Estado observado de un microservicio en un ciclo de sondeo."""

    service_name: str
    base_url: str
    live: bool
    ready: bool
    latency_ms: float
    consecutive_failures: int
    last_checked_utc: str
    error_detail: str | None = None
    metrics: ParsedServiceMetrics | None = None
    previous_metrics: ParsedServiceMetrics | None = None


@dataclass(slots=True)
class AlertRecord:
    """Registro de alerta activa o resuelta."""

    alert_id: str
    rule: str
    service_name: str
    severity: AlertSeverity
    message: str
    status: Literal["ACTIVE", "RESOLVED"]
    triggered_at_utc: str
    last_seen_at_utc: str
    resolved_at_utc: str | None = None
    details: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        """Serializa la alerta para respuestas JSON de la API."""
        return {
            "alert_id": self.alert_id,
            "rule": self.rule,
            "service_name": self.service_name,
            "severity": self.severity,
            "message": self.message,
            "status": self.status,
            "triggered_at_utc": self.triggered_at_utc,
            "last_seen_at_utc": self.last_seen_at_utc,
            "resolved_at_utc": self.resolved_at_utc,
            "details": self.details,
        }


class AlertEngine:
    """Evalua reglas operativas y de seguridad sobre instantaneas de servicios."""

    def __init__(self, settings: Settings, logger: logging.Logger) -> None:
        """Inicializa umbrales de alertas desde Settings."""
        self._settings = settings
        self._logger = logger
        self._alerts: dict[str, AlertRecord] = {}

    def evaluate(self, snapshots: dict[str, ServiceHealthSnapshot]) -> list[AlertRecord]:
        """Evalua todas las reglas sobre los servicios y actualiza alertas activas/resueltas."""
        now_utc = datetime.now(UTC).isoformat()
        triggered_keys: set[str] = set()

        for service_name, snap in snapshots.items():
            # Regla 1: Servicio caido o no listo por N sondeos consecutivos
            if snap.consecutive_failures >= self._settings.CONSECUTIVE_FAILURES_ALERT_THRESHOLD:
                key = f"SERVICE_DOWN:{service_name}"
                triggered_keys.add(key)
                self._upsert_alert(
                    key=key,
                    rule="SERVICE_DOWN",
                    service_name=service_name,
                    severity="CRITICAL",
                    message=(
                        f"El servicio {service_name} lleva {snap.consecutive_failures} "
                        "sondeos fallidos consecutivos."
                    ),
                    now_utc=now_utc,
                    details={
                        "live": snap.live,
                        "ready": snap.ready,
                        "consecutive_failures": snap.consecutive_failures,
                        "error_detail": snap.error_detail,
                    },
                )

            if snap.metrics is None:
                continue

            # Regla 2: Tasa de error HTTP 5xx elevada
            prev = snap.previous_metrics
            delta_total = (
                snap.metrics.total_http_requests - prev.total_http_requests
                if prev is not None
                and snap.metrics.total_http_requests >= prev.total_http_requests
                else snap.metrics.total_http_requests
            )
            delta_5xx = (
                snap.metrics.total_http_5xx - prev.total_http_5xx
                if prev is not None and snap.metrics.total_http_5xx >= prev.total_http_5xx
                else snap.metrics.total_http_5xx
            )
            if delta_total > 0:
                error_rate = delta_5xx / delta_total
                if error_rate > self._settings.ERROR_RATE_THRESHOLD:
                    key = f"HIGH_ERROR_RATE:{service_name}"
                    triggered_keys.add(key)
                    self._upsert_alert(
                        key=key,
                        rule="HIGH_ERROR_RATE",
                        service_name=service_name,
                        severity="HIGH",
                        message=(
                            f"Tasa de errores 5xx elevada en {service_name}: "
                            f"{error_rate:.2%}"
                        ),
                        now_utc=now_utc,
                        details={
                            "error_rate": round(error_rate, 4),
                            "threshold": self._settings.ERROR_RATE_THRESHOLD,
                            "delta_5xx": delta_5xx,
                            "delta_total": delta_total,
                        },
                    )

            # Regla 3: Circuit Breaker abierto
            if (
                self._settings.CIRCUIT_BREAKER_OPEN_ALERT_ENABLED
                and snap.metrics.open_circuit_breakers
            ):
                key = f"CIRCUIT_BREAKER_OPEN:{service_name}"
                triggered_keys.add(key)
                self._upsert_alert(
                    key=key,
                    rule="CIRCUIT_BREAKER_OPEN",
                    service_name=service_name,
                    severity="HIGH",
                    message=(
                        f"Circuit breaker abierto en {service_name}: "
                        f"{', '.join(snap.metrics.open_circuit_breakers)}"
                    ),
                    now_utc=now_utc,
                    details={"open_backends": snap.metrics.open_circuit_breakers},
                )

            # Regla 4: Pool de Oracle degradado
            if (
                self._settings.ORACLE_POOL_DEGRADED_ALERT_ENABLED
                and snap.metrics.oracle_pool_degraded
            ):
                key = f"ORACLE_POOL_DEGRADED:{service_name}"
                triggered_keys.add(key)
                self._upsert_alert(
                    key=key,
                    rule="ORACLE_POOL_DEGRADED",
                    service_name=service_name,
                    severity="CRITICAL",
                    message=f"Pool de Oracle Database degradado en {service_name}.",
                    now_utc=now_utc,
                    details={"oracle_pool_degraded": True},
                )

            # Regla 5: Fallos de cifrado/descifrado
            delta_enc_fail = (
                snap.metrics.encryption_failures_total - prev.encryption_failures_total
                if prev is not None
                and snap.metrics.encryption_failures_total >= prev.encryption_failures_total
                else snap.metrics.encryption_failures_total
            )
            if delta_enc_fail >= self._settings.ENCRYPTION_FAILURES_THRESHOLD:
                key = f"ENCRYPTION_FAILURES:{service_name}"
                triggered_keys.add(key)
                self._upsert_alert(
                    key=key,
                    rule="ENCRYPTION_FAILURES",
                    service_name=service_name,
                    severity="CRITICAL",
                    message=(
                        f"Se detectaron {int(delta_enc_fail)} fallos de cifrado en {service_name}."
                    ),
                    now_utc=now_utc,
                    details={"delta_encryption_failures": delta_enc_fail},
                )

            # Regla 6: Rechazos de auditoria
            delta_audit_rej = (
                snap.metrics.audit_rejections_total - prev.audit_rejections_total
                if prev is not None
                and snap.metrics.audit_rejections_total >= prev.audit_rejections_total
                else snap.metrics.audit_rejections_total
            )
            if delta_audit_rej >= self._settings.AUDIT_REJECTIONS_THRESHOLD:
                key = f"AUDIT_REJECTIONS:{service_name}"
                triggered_keys.add(key)
                self._upsert_alert(
                    key=key,
                    rule="AUDIT_REJECTIONS",
                    service_name=service_name,
                    severity="HIGH",
                    message=(
                        f"Se detectaron {int(delta_audit_rej)} rechazos de auditoria "
                        f"en {service_name}."
                    ),
                    now_utc=now_utc,
                    details={"delta_audit_rejections": delta_audit_rej},
                )

        # Resolver alertas activas que ya no disparan
        for key, alert in self._alerts.items():
            if alert.status == "ACTIVE" and key not in triggered_keys:
                alert.status = "RESOLVED"
                alert.resolved_at_utc = now_utc
                log_event(
                    self._logger,
                    logging.INFO,
                    "monitoring_alert_resolved",
                    f"Alerta resuelta: {alert.rule} en {alert.service_name}",
                    result="resolved",
                    extra_fields={"alert_id": alert.alert_id, "rule": alert.rule},
                )

        return [a for a in self._alerts.values() if a.status == "ACTIVE"]

    def _upsert_alert(
        self,
        *,
        key: str,
        rule: str,
        service_name: str,
        severity: AlertSeverity,
        message: str,
        now_utc: str,
        details: dict[str, object],
    ) -> None:
        """Crea o actualiza una alerta activa y emite log estructurado si es nueva."""
        existing = self._alerts.get(key)
        if existing is None or existing.status == "RESOLVED":
            record = AlertRecord(
                alert_id=key,
                rule=rule,
                service_name=service_name,
                severity=severity,
                message=message,
                status="ACTIVE",
                triggered_at_utc=now_utc,
                last_seen_at_utc=now_utc,
                details=details,
            )
            self._alerts[key] = record
            log_event(
                self._logger,
                logging.WARNING if severity != "CRITICAL" else logging.ERROR,
                "monitoring_alert_triggered",
                message,
                result="alert",
                extra_fields={
                    "alert_id": key,
                    "rule": rule,
                    "severity": severity,
                    "target_service": service_name,
                },
            )
        else:
            existing.last_seen_at_utc = now_utc
            existing.message = message
            existing.details = details

    def list_alerts(self, *, include_resolved: bool = False) -> list[dict[str, object]]:
        """Devuelve la lista serializada de alertas activas o historicas."""
        records = [
            alert.to_dict()
            for alert in self._alerts.values()
            if include_resolved or alert.status == "ACTIVE"
        ]
        records.sort(key=lambda item: str(item["last_seen_at_utc"]), reverse=True)
        return records
