"""Circuit Breaker por backend y backoff exponencial con jitter para reintentos."""

from __future__ import annotations

import asyncio
import secrets
import time
from enum import IntEnum

_SECURE_RANDOM = secrets.SystemRandom()

IDEMPOTENT_METHODS: frozenset[str] = frozenset({"GET", "HEAD", "OPTIONS", "PUT", "DELETE"})
RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({502, 503, 504})


class CircuitState(IntEnum):
    """Estados canonicos del Circuit Breaker mapeados a metricas Prometheus."""

    CLOSED = 0
    HALF_OPEN = 1
    OPEN = 2


class CircuitBreaker:
    """Maquina de estados CLOSED/OPEN/HALF_OPEN por servicio backend."""

    def __init__(
        self,
        *,
        service_name: str,
        failure_threshold: int,
        recovery_timeout_seconds: float,
        half_open_max_calls: int,
    ) -> None:
        """Inicializa umbrales de apertura, recuperacion y pruebas half-open."""
        self.service_name = service_name
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout_seconds
        self._half_open_max_calls = half_open_max_calls
        self._state = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._opened_at = 0.0
        self._half_open_inflight = 0
        self._half_open_successes = 0
        self._lock = asyncio.Lock()

    async def current_state(self) -> CircuitState:
        """Devuelve el estado actual evaluando expiracion del periodo OPEN."""
        async with self._lock:
            self._maybe_transition_to_half_open(time.monotonic())
            return self._state

    async def allow_request(self) -> tuple[bool, CircuitState]:
        """Determina si una llamada puede ejecutarse bajo el estado actual."""
        now = time.monotonic()
        async with self._lock:
            self._maybe_transition_to_half_open(now)
            if self._state == CircuitState.CLOSED:
                return True, self._state
            if self._state == CircuitState.OPEN:
                return False, self._state
            if self._half_open_inflight < self._half_open_max_calls:
                self._half_open_inflight += 1
                return True, self._state
            return False, self._state

    async def record_success(self) -> CircuitState:
        """Registra una llamada exitosa y cierra el circuito si supera half-open."""
        async with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                self._half_open_inflight = max(0, self._half_open_inflight - 1)
                self._half_open_successes += 1
                if self._half_open_successes >= self._half_open_max_calls:
                    self._state = CircuitState.CLOSED
                    self._consecutive_failures = 0
                    self._half_open_successes = 0
            else:
                self._consecutive_failures = 0
                self._state = CircuitState.CLOSED
            return self._state

    async def record_failure(self) -> CircuitState:
        """Registra un fallo transitorio de backend y abre el circuito si corresponde."""
        now = time.monotonic()
        async with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                self._half_open_inflight = max(0, self._half_open_inflight - 1)
                self._trip_open(now)
                return self._state

            self._consecutive_failures += 1
            if self._consecutive_failures >= self._failure_threshold:
                self._trip_open(now)
            return self._state

    def _maybe_transition_to_half_open(self, now: float) -> None:
        """Pasa de OPEN a HALF_OPEN cuando concluye el tiempo de enfriamiento."""
        if self._state == CircuitState.OPEN and (now - self._opened_at) >= self._recovery_timeout:
            self._state = CircuitState.HALF_OPEN
            self._half_open_inflight = 0
            self._half_open_successes = 0

    def _trip_open(self, now: float) -> None:
        """Abre el circuito inmediatamente."""
        self._state = CircuitState.OPEN
        self._opened_at = now
        self._half_open_inflight = 0
        self._half_open_successes = 0


class CircuitBreakerRegistry:
    """Registro centralizado de Circuit Breakers por nombre de microservicio."""

    def __init__(
        self,
        *,
        failure_threshold: int,
        recovery_timeout_seconds: float,
        half_open_max_calls: int,
    ) -> None:
        """Configura parametros comunes para todos los backends registrados."""
        self._failure_threshold = failure_threshold
        self._recovery_timeout_seconds = recovery_timeout_seconds
        self._half_open_max_calls = half_open_max_calls
        self._breakers: dict[str, CircuitBreaker] = {}

    def get(self, service_name: str) -> CircuitBreaker:
        """Obtiene o crea el CircuitBreaker asociado a un servicio backend."""
        breaker = self._breakers.get(service_name)
        if breaker is None:
            breaker = CircuitBreaker(
                service_name=service_name,
                failure_threshold=self._failure_threshold,
                recovery_timeout_seconds=self._recovery_timeout_seconds,
                half_open_max_calls=self._half_open_max_calls,
            )
            self._breakers[service_name] = breaker
        return breaker

    async def snapshot(self) -> dict[str, str]:
        """Devuelve un mapa legible del estado actual de todos los breakers."""
        result: dict[str, str] = {}
        for name, breaker in sorted(self._breakers.items()):
            state = await breaker.current_state()
            result[name] = state.name
        return result


def is_idempotent_request(method: str, headers: dict[str, str]) -> bool:
    """Determina si una peticion es segura para reintentar ante fallo transitorio."""
    if method.upper() in IDEMPOTENT_METHODS:
        return True
    return any(key.lower() == "idempotency-key" and value.strip() for key, value in headers.items())


def compute_backoff_with_jitter(
    attempt: int,
    *,
    base_delay_seconds: float,
    max_delay_seconds: float,
) -> float:
    """Calcula espera con full jitter criptografico para evitar tormentas de reintentos."""
    exponential_cap = min(max_delay_seconds, base_delay_seconds * (2**attempt))
    return _SECURE_RANDOM.uniform(0.0, exponential_cap)
