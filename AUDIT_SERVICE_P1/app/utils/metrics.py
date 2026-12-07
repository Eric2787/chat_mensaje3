"""Registro de metricas Prometheus para AUDIT_SERVICE_P1."""

from __future__ import annotations

import threading
from collections import defaultdict


class MetricsRegistry:
    """Registro thread-safe de contadores Prometheus."""

    def __init__(self) -> None:
        """Inicializa estructura de contadores."""
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)
        self._help: dict[str, str] = {}

    def register_counter(self, name: str, help_text: str) -> None:
        """Registra texto HELP de una metrica."""
        with self._lock:
            self._help[name] = help_text

    def inc(self, name: str, labels: dict[str, str] | None = None, amount: float = 1.0) -> None:
        """Incrementa un contador etiquetado."""
        label_tuple = tuple(sorted((labels or {}).items()))
        with self._lock:
            self._counters[(name, label_tuple)] += amount

    def render_prometheus(self) -> str:
        """Serializa metricas en formato text/plain version 0.0.4."""
        with self._lock:
            lines: list[str] = []
            by_name: dict[str, list[tuple[tuple[tuple[str, str], ...], float]]] = defaultdict(list)
            for (name, labels), value in sorted(self._counters.items()):
                by_name[name].append((labels, value))
            for name, entries in sorted(by_name.items()):
                help_text = self._help.get(name, f"Metric {name}")
                lines.append(f"# HELP {name} {help_text}")
                lines.append(f"# TYPE {name} counter")
                for labels, value in entries:
                    if labels:
                        formatted = ",".join(
                            f'{k}="{v.replace(chr(34), "")}"' for k, v in labels
                        )
                        lines.append(f"{name}{{{formatted}}} {value}")
                    else:
                        lines.append(f"{name} {value}")
            return "\n".join(lines) + ("\n" if lines else "")


metrics_registry = MetricsRegistry()
metrics_registry.register_counter(
    "http_requests_total",
    "Total de peticiones HTTP procesadas por AUDIT_SERVICE_P1",
)
metrics_registry.register_counter(
    "audit_events_total",
    "Total de eventos de auditoria aceptados y encadenados",
)
metrics_registry.register_counter(
    "audit_events_rejected_total",
    "Total de eventos de auditoria rechazados por politica de datos sensibles o validacion",
)
metrics_registry.register_counter(
    "audit_integrity_checks_total",
    "Total de verificaciones de integridad de la cadena HMAC",
)
metrics_registry.register_counter(
    "audit_integrity_failures_total",
    "Total de fallos de integridad detectados en la cadena HMAC",
)
metrics_registry.register_counter(
    "service_auth_failures_total",
    "Total de fallos de autenticacion servicio-a-servicio",
)
