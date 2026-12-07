"""Registro ligero y seguro de metricas Prometheus en formato exposition."""

from __future__ import annotations

import threading
from collections import defaultdict


class MetricsRegistry:
    """Registro thread-safe de contadores e histogramas Prometheus."""

    def __init__(self) -> None:
        """Inicializa estructuras internas de metricas."""
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)
        self._help: dict[str, str] = {}

    def register_counter(self, name: str, help_text: str) -> None:
        """Registra descripcion HELP para un contador."""
        with self._lock:
            self._help[name] = help_text

    def inc(self, name: str, labels: dict[str, str] | None = None, amount: float = 1.0) -> None:
        """Incrementa un contador etiquetado."""
        label_tuple = tuple(sorted((labels or {}).items()))
        with self._lock:
            self._counters[(name, label_tuple)] += amount

    def render_prometheus(self) -> str:
        """Serializa las metricas en formato text/plain version 0.0.4."""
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
    "Total de peticiones HTTP procesadas por DATABASE_SERVICE_P1",
)
metrics_registry.register_counter(
    "db_operations_total",
    "Total de operaciones de dominio ejecutadas por DATABASE_SERVICE_P1",
)
metrics_registry.register_counter(
    "db_errors_total",
    "Total de errores de base de datos o dominio en DATABASE_SERVICE_P1",
)
metrics_registry.register_counter(
    "service_auth_failures_total",
    "Total de fallos de autenticacion servicio-a-servicio",
)
