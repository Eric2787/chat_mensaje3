"""Parser ligero de metricas Prometheus en formato de texto plano."""

from __future__ import annotations

import re
from dataclasses import dataclass

_METRIC_LINE_PATTERN = re.compile(
    r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{([^}]*)\})?\s+([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|NaN|[+-]?Inf)"
)
_LABEL_PATTERN = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)="((?:\\.|[^"\\])*)"')


@dataclass(frozen=True, slots=True)
class MetricSample:
    """Representa una muestra individual parseada desde /metrics."""

    name: str
    labels: dict[str, str]
    value: float


@dataclass(frozen=True, slots=True)
class ParsedServiceMetrics:
    """Resumen normalizado de metricas clave extraidas de un servicio."""

    total_http_requests: float
    total_http_5xx: float
    open_circuit_breakers: list[str]
    oracle_pool_degraded: bool
    encryption_failures_total: float
    audit_rejections_total: float
    raw_samples_count: int


def parse_prometheus_text(text: str) -> list[MetricSample]:
    """Parsea lineas Prometheus text/plain ignorando comentarios # HELP y # TYPE."""
    samples: list[MetricSample] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = _METRIC_LINE_PATTERN.match(line)
        if not match:
            continue
        name, raw_labels, raw_value = match.groups()
        try:
            value = float(raw_value)
        except ValueError:
            continue
        labels: dict[str, str] = {}
        if raw_labels:
            for lbl_match in _LABEL_PATTERN.finditer(raw_labels):
                labels[lbl_match.group(1)] = lbl_match.group(2)
        samples.append(MetricSample(name=name, labels=labels, value=value))
    return samples


def summarize_service_metrics(
    samples: list[MetricSample],
    readiness_payload: dict[str, object] | None = None,
) -> ParsedServiceMetrics:
    """Extrae indicadores operativos y de seguridad desde muestras Prometheus y readiness."""
    total_http = 0.0
    total_5xx = 0.0
    open_breakers: list[str] = []
    oracle_degraded = False
    encryption_failures = 0.0
    audit_rejections = 0.0

    for sample in samples:
        name = sample.name.lower()
        if name.endswith("http_requests_total"):
            total_http += sample.value
            status_str = sample.labels.get("status") or sample.labels.get("status_code") or ""
            if status_str.startswith("5"):
                total_5xx += sample.value

        if "circuit_breaker_state" in name and int(sample.value) == 2:
            target = sample.labels.get("service") or sample.labels.get("backend") or "unknown"
            if target not in open_breakers:
                open_breakers.append(target)

        if "oracle_pool_degraded" in name and sample.value >= 1.0:
            oracle_degraded = True

        if (
            "encryption_failures_total" in name
            or "decryption_failures_total" in name
            or "crypto_failures_total" in name
        ):
            encryption_failures += sample.value

        if (
            "audit_rejections_total" in name
            or "audit_append_failures_total" in name
            or "audit_denied_total" in name
        ):
            audit_rejections += sample.value

    if isinstance(readiness_payload, dict):
        checks = readiness_payload.get("checks")
        if isinstance(checks, dict):
            oracle_status = str(checks.get("oracle_pool", "")).lower()
            if oracle_status in {"degraded", "down", "unhealthy", "false"}:
                oracle_degraded = True
            cb_map = checks.get("circuit_breakers")
            if isinstance(cb_map, dict):
                for svc_name, cb_state in cb_map.items():
                    if str(cb_state).upper() == "OPEN" and svc_name not in open_breakers:
                        open_breakers.append(str(svc_name))

    return ParsedServiceMetrics(
        total_http_requests=total_http,
        total_http_5xx=total_5xx,
        open_circuit_breakers=open_breakers,
        oracle_pool_degraded=oracle_degraded,
        encryption_failures_total=encryption_failures,
        audit_rejections_total=audit_rejections,
        raw_samples_count=len(samples),
    )
