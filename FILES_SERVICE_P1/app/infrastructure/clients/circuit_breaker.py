"""Implementacion de Circuit Breaker asincrono para dependencias HTTP internas."""

from __future__ import annotations

import asyncio
import time
from enum import StrEnum

from app.domain.exceptions import UpstreamServiceUnavailableError


class CircuitState(StrEnum):
    """Estados posibles del Circuit Breaker."""

    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class AsyncCircuitBreaker:
    """Protege llamadas HTTPX ante fallos repetidos en microservicios dependientes."""

    def __init__(
        self,
        service_name: str,
        failure_threshold: int,
        recovery_seconds: float,
        half_open_max_calls: int,
    ) -> None:
        """Inicializa umbrales y estado del disyuntor."""
        self._service_name = service_name
        self._failure_threshold = failure_threshold
        self._recovery_seconds = recovery_seconds
        self._half_open_max_calls = half_open_max_calls

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._opened_at_monotonic = 0.0
        self._half_open_in_flight = 0
        self._lock = asyncio.Lock()

    @property
    def state(self) -> CircuitState:
        """Devuelve el estado actual del disyuntor."""
        return self._state

    async def before_call(self) -> None:
        """Verifica si la llamada puede ejecutarse o debe rechazarse por circuito abierto."""
        async with self._lock:
            now = time.monotonic()
            if self._state == CircuitState.OPEN:
                if (now - self._opened_at_monotonic) >= self._recovery_seconds:
                    self._state = CircuitState.HALF_OPEN
                    self._half_open_in_flight = 0
                else:
                    raise UpstreamServiceUnavailableError(
                        service_name=self._service_name,
                        message=f"Circuito abierto para {self._service_name}.",
                        code="CIRCUIT_BREAKER_OPEN",
                    )

            if self._state == CircuitState.HALF_OPEN:
                if self._half_open_in_flight >= self._half_open_max_calls:
                    raise UpstreamServiceUnavailableError(
                        service_name=self._service_name,
                        message=f"Circuito semiabierto saturado para {self._service_name}.",
                        code="CIRCUIT_BREAKER_HALF_OPEN_LIMIT",
                    )
                self._half_open_in_flight += 1

    async def record_success(self) -> None:
        """Registra exito y cierra el circuito si estaba semiabierto."""
        async with self._lock:
            self._failure_count = 0
            if self._state == CircuitState.HALF_OPEN:
                self._half_open_in_flight = max(0, self._half_open_in_flight - 1)
                self._state = CircuitState.CLOSED
            elif self._state == CircuitState.OPEN:
                self._state = CircuitState.CLOSED

    async def record_failure(self) -> None:
        """Registra un fallo transitorio y abre el circuito al alcanzar el umbral."""
        async with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                self._half_open_in_flight = max(0, self._half_open_in_flight - 1)
                self._state = CircuitState.OPEN
                self._opened_at_monotonic = time.monotonic()
                return

            self._failure_count += 1
            if self._failure_count >= self._failure_threshold:
                self._state = CircuitState.OPEN
                self._opened_at_monotonic = time.monotonic()
