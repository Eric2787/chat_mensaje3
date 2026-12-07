"""Metricas Prometheus propias de MONITORING_SERVICE_P1."""

from __future__ import annotations

import threading
from collections import defaultdict


class MonitoringMetricsRegistry:
    """Almacena metricas de sondeos, alertas activas y peticiones HTTP propias."""

    def __init__(self) -> None:
        """Inicializa contadores y gauges protegidos por lock."""
        self._lock = threading.Lock()
        self._http_requests: dict[tuple[str, str, int], int] = defaultdict(int)
        self._poll_cycles_total: int = 0
        self._poll_failures: dict[str, int] = defaultdict(int)
        self._service_up: dict[str, int] = {}
        self._active_alerts_count: int = 0

    def record_http_request(self, method: str, path: str, status_code: int) -> None:
        """Registra una peticion HTTP recibida por MONITORING_SERVICE_P1."""
        with self._lock:
            self._http_requests[(method, path, status_code)] += 1

    def record_poll_cycle(
        self,
        *,
        service_up_map: dict[str, bool],
        failed_services: list[str],
        active_alerts_count: int,
    ) -> None:
        """Actualiza metricas tras completar un ciclo de sondeo."""
        with self._lock:
            self._poll_cycles_total += 1
            for service_name, is_up in service_up_map.items():
                self._service_up[service_name] = 1 if is_up else 0
            for failed in failed_services:
                self._poll_failures[failed] += 1
            self._active_alerts_count = active_alerts_count

    def render_prometheus(self) -> str:
        """Genera exposicion en texto Prometheus."""
        lines: list[str] = []
        with self._lock:
            lines.append("# HELP monitoring_http_requests_total Peticiones HTTP en monitoreo")
            lines.append("# TYPE monitoring_http_requests_total counter")
            for (method, path, status), count in sorted(self._http_requests.items()):
                lines.append(
                    f'monitoring_http_requests_total{{method="{method}",'
                    f'path="{path}",status="{status}"}} {count}'
                )

            lines.append("# HELP monitoring_poll_cycles_total Ciclos de sondeo completados")
            lines.append("# TYPE monitoring_poll_cycles_total counter")
            lines.append(f"monitoring_poll_cycles_total {self._poll_cycles_total}")

            lines.append("# HELP monitoring_service_up Estado actual por servicio (1=up, 0=down)")
            lines.append("# TYPE monitoring_service_up gauge")
            for svc, up in sorted(self._service_up.items()):
                lines.append(f'monitoring_service_up{{service="{svc}"}} {up}')

            lines.append("# HELP monitoring_poll_failures_total Fallos de sondeo acumulados")
            lines.append("# TYPE monitoring_poll_failures_total counter")
            for svc, failures in sorted(self._poll_failures.items()):
                lines.append(f'monitoring_poll_failures_total{{service="{svc}"}} {failures}')

            lines.append("# HELP monitoring_active_alerts_count Alertas activas actuales")
            lines.append("# TYPE monitoring_active_alerts_count gauge")
            lines.append(f"monitoring_active_alerts_count {self._active_alerts_count}")
        return "\n".join(lines) + "\n"
