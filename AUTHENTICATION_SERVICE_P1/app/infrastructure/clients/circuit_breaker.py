"""Circuit breaker asincrono para llamadas HTTP entre microservicios."""

from __future__ import annotations

import asyncio
import time
from enum import StrEnum

from app.domain.exceptions.auth_exceptions import ExternalServiceUnavailableError


class CircuitState(StrEnum):
    """Estados posibles del circuit breaker."""

    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitBreaker:
    """Implementacion de circuit breaker con umbral de fallos y recuperacion."""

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
        """Valida si el circuito permite ejecutar una llamada saliente."""
        async with self._lock:
            if self._state == CircuitState.OPEN:
                assert self._opened_at is not None
                elapsed = time.monotonic() - self._opened_at
                if elapsed >= self._recovery_timeout_seconds:
                    self._state = CircuitState.HALF_OPEN
                    return
                raise ExternalServiceUnavailableError(
                    f"Circuito abierto para {self._name}; servicio temporalmente no disponible."
                )

    async def record_success(self) -> None:
        """Restablece el circuito al recibir una respuesta satisfactoria."""
        async with self._lock:
            self._failure_count = 0
            self._opened_at = None
            self._state = CircuitState.CLOSED

    async def record_failure(self) -> None:
        """Registra un fallo transitorio y abre el circuito si alcanza el umbral."""
        async with self._lock:
            self._failure_count += 1
            if self._state == CircuitState.HALF_OPEN or self._failure_count >= self._failure_threshold:
                self._state = CircuitState.OPEN
                self._opened_at = time.monotonic()
