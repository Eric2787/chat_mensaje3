"""Registro thread-safe de metricas Prometheus para FILES_SERVICE_P1."""

from __future__ import annotations

import threading
from collections import defaultdict


class MetricsRegistry:
    """Registro de contadores y observaciones en formato exposition Prometheus."""

    def __init__(self) -> None:
        """Inicializa estructuras de contadores e histogramas."""
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)
        self._help: dict[str, tuple[str, str]] = {}

    def register(self, name: str, help_text: str, metric_type: str = "counter") -> None:
        """Registra metadatos HELP y TYPE para una metrica."""
        with self._lock:
            self._help[name] = (help_text, metric_type)

    def inc(self, name: str, labels: dict[str, str] | None = None, amount: float = 1.0) -> None:
        """Incrementa un contador etiquetado."""
        label_tuple = tuple(sorted((labels or {}).items()))
        with self._lock:
            self._counters[(name, label_tuple)] += amount

    def render_prometheus(self) -> tuple[bytes, str]:
        """Serializa las metricas en formato text/plain version 0.0.4."""
        with self._lock:
            lines: list[str] = []
            by_name: dict[str, list[tuple[tuple[tuple[str, str], ...], float]]] = defaultdict(list)
            for (name, labels), value in sorted(self._counters.items()):
                by_name[name].append((labels, value))
            for name, entries in sorted(by_name.items()):
                help_text, metric_type = self._help.get(name, (f"Metric {name}", "counter"))
                lines.append(f"# HELP {name} {help_text}")
                lines.append(f"# TYPE {name} {metric_type}")
                for labels, value in entries:
                    if labels:
                        formatted = ",".join(
                            f'{k}="{v.replace(chr(34), "")}"' for k, v in labels
                        )
                        lines.append(f"{name}{{{formatted}}} {value}")
                    else:
                        lines.append(f"{name} {value}")
            body = ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
            return body, "text/plain; version=0.0.4; charset=utf-8"


metrics_registry = MetricsRegistry()
metrics_registry.register(
    "files_uploaded_total",
    "Total de archivos subidos y cifrados por FILES_SERVICE_P1",
)
metrics_registry.register(
    "files_downloaded_total",
    "Total de archivos descifrados y entregados por FILES_SERVICE_P1",
)
metrics_registry.register(
    "files_deleted_total",
    "Total de archivos eliminados por FILES_SERVICE_P1",
)
metrics_registry.register(
    "files_rejected_total",
    "Total de archivos rechazados por validacion, tamano o autorizacion",
)
metrics_registry.register(
    "files_integrity_failures_total",
    "Total de fallos de integridad GCM o SHA-256 al descifrar archivos",
)
metrics_registry.register(
    "files_bytes_transferred_total",
    "Total de bytes en texto plano procesados en subidas y descargas",
)
metrics_registry.register(
    "files_service_http_requests_total",
    "Total de peticiones HTTP recibidas por FILES_SERVICE_P1",
)
metrics_registry.register(
    "files_service_http_duration_ms_sum",
    "Suma acumulada de latencia HTTP en milisegundos",
)
