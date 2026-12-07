"""Circuit breaker asincrono para resiliencia entre microservicios."""

from __future__ import annotations

import asyncio
import time
from enum import StrEnum

from app.domain.exceptions.user_exceptions import ExternalServiceUnavailableError


class CircuitState(StrEnum):
    """Estados posibles del circuit breaker."""

    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitBreaker:
    """Controla apertura y recuperacion ante fallos consecutivos de red o 5xx."""

    def __init__(
        self,
        *,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout_seconds: float = 30.0,
    ) -> None:
        self._name = name
        self._failure_threshold = failure_threshold
        self._recovery_timeout_seconds = recovery_timeout_seconds
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._opened_at: float | None = None
        self._lock = asyncio.Lock()

    @property
    def state(self) -> CircuitState:
        """Retorna el estado actual del circuito."""
        return self._state

    async def before_call(self) -> None:
        """Verifica si el circuito permite ejecutar la llamada."""
        async with self._lock:
            if self._state == CircuitState.OPEN:
                assert self._opened_at is not None
                if (time.monotonic() - self._opened_at) >= self._recovery_timeout_seconds:
                    self._state = CircuitState.HALF_OPEN
                    return
                raise ExternalServiceUnavailableError(
                    f"Circuito abierto para {self._name}; servicio temporalmente no disponible."
                )

    async def record_success(self) -> None:
        """Cierra el circuito tras una respuesta exitosa."""
        async with self._lock:
            self._failure_count = 0
            self._opened_at = None
            self._state = CircuitState.CLOSED

    async def record_failure(self) -> None:
        """Incrementa contador de fallos y abre el circuito al alcanzar el umbral."""
        async with self._lock:
            self._failure_count += 1
            if self._state == CircuitState.HALF_OPEN or self._failure_count >= self._failure_threshold:
                self._state = CircuitState.OPEN
                self._opened_at = time.monotonic()
