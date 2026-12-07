"""Metricas Prometheus en memoria seguras para concurrencia en GATEWAY_SERVICE_P1."""

from __future__ import annotations

import threading
from collections import defaultdict


class GatewayMetricsRegistry:
    """Registro de contadores, histograma simplificado y gauges para /metrics."""

    def __init__(self) -> None:
        """Inicializa contadores protegidos con lock."""
        self._lock = threading.Lock()
        self._http_requests: dict[tuple[str, str, int], int] = defaultdict(int)
        self._duration_sum: dict[tuple[str, str], float] = defaultdict(float)
        self._duration_count: dict[tuple[str, str], int] = defaultdict(int)
        self._rate_limit_rejections: dict[str, int] = defaultdict(int)
        self._backend_retries: dict[str, int] = defaultdict(int)
        self._circuit_breaker_states: dict[str, int] = {}
        self._ws_active_connections: int = 0

    def record_http_request(
        self,
        method: str,
        path_group: str,
        status_code: int,
        duration_seconds: float,
    ) -> None:
        """Registra una peticion HTTP completada y su duracion."""
        with self._lock:
            self._http_requests[(method, path_group, status_code)] += 1
            self._duration_sum[(method, path_group)] += max(0.0, duration_seconds)
            self._duration_count[(method, path_group)] += 1

    def record_rate_limit_rejection(self, scope: str) -> None:
        """Incrementa rechazos por rate limit (ip o actor)."""
        with self._lock:
            self._rate_limit_rejections[scope] += 1

    def record_backend_retry(self, service_name: str) -> None:
        """Incrementa reintentos idempotentes hacia un backend."""
        with self._lock:
            self._backend_retries[service_name] += 1

    def set_circuit_breaker_state(self, service_name: str, state_code: int) -> None:
        """Actualiza el estado del circuit breaker (0=CLOSED, 1=HALF_OPEN, 2=OPEN)."""
        with self._lock:
            self._circuit_breaker_states[service_name] = state_code

    def increment_ws_connections(self, delta: int) -> None:
        """Actualiza el numero de conexiones WebSocket activas."""
        with self._lock:
            self._ws_active_connections = max(0, self._ws_active_connections + delta)

    def render_prometheus(self) -> str:
        """Renderiza las metricas en formato de exposicion de texto Prometheus."""
        lines: list[str] = []
        with self._lock:
            lines.append("# HELP gateway_http_requests_total Total de peticiones HTTP en Gateway")
            lines.append("# TYPE gateway_http_requests_total counter")
            for (method, path_group, status_code), count in sorted(self._http_requests.items()):
                lines.append(
                    f'gateway_http_requests_total{{method="{method}",'
                    f'path="{path_group}",status="{status_code}"}} {count}'
                )

            lines.append(
                "# HELP gateway_http_request_duration_seconds_sum Duracion acumulada HTTP"
            )
            lines.append("# TYPE gateway_http_request_duration_seconds_sum counter")
            for (method, path_group), total_sec in sorted(self._duration_sum.items()):
                lines.append(
                    f'gateway_http_request_duration_seconds_sum{{method="{method}",'
                    f'path="{path_group}"}} {total_sec:.6f}'
                )

            lines.append(
                "# HELP gateway_http_request_duration_seconds_count Conteo de duraciones HTTP"
            )
            lines.append("# TYPE gateway_http_request_duration_seconds_count counter")
            for (method, path_group), count in sorted(self._duration_count.items()):
                lines.append(
                    f'gateway_http_request_duration_seconds_count{{method="{method}",'
                    f'path="{path_group}"}} {count}'
                )

            lines.append(
                "# HELP gateway_rate_limit_rejections_total Rechazos por limite de tasa"
            )
            lines.append("# TYPE gateway_rate_limit_rejections_total counter")
            for scope, count in sorted(self._rate_limit_rejections.items()):
                lines.append(f'gateway_rate_limit_rejections_total{{scope="{scope}"}} {count}')

            lines.append("# HELP gateway_backend_retries_total Reintentos idempotentes a backends")
            lines.append("# TYPE gateway_backend_retries_total counter")
            for service_name, count in sorted(self._backend_retries.items()):
                lines.append(f'gateway_backend_retries_total{{service="{service_name}"}} {count}')

            lines.append(
                "# HELP gateway_circuit_breaker_state Estado circuit breaker "
                "(0=closed,1=half_open,2=open)"
            )
            lines.append("# TYPE gateway_circuit_breaker_state gauge")
            for service_name, state_code in sorted(self._circuit_breaker_states.items()):
                lines.append(
                    f'gateway_circuit_breaker_state{{service="{service_name}"}} {state_code}'
                )

            lines.append(
                "# HELP gateway_ws_active_connections Conexiones WebSocket activas en Gateway"
            )
            lines.append("# TYPE gateway_ws_active_connections gauge")
            lines.append(f"gateway_ws_active_connections {self._ws_active_connections}")

        return "\n".join(lines) + "\n"
