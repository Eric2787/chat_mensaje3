"""Rate limiting por ventana deslizante por IP origen y por actor autenticado."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.exceptions import GatewayError, build_error_response
from app.logging_config import CORRELATION_ID_CTX
from app.metrics import GatewayMetricsRegistry


class SlidingWindowRateLimiter:
    """Limitador de tasa en memoria con ventana deslizante y limpieza automatica."""

    def __init__(self, *, window_seconds: int, max_requests: int) -> None:
        """Inicializa la ventana en segundos y el maximo de peticiones."""
        self._window_seconds = float(window_seconds)
        self._max_requests = max_requests
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check_and_record(self, key: str) -> tuple[bool, int]:
        """Evalua si la clave puede ejecutar una peticion; retorna (permitido, retry_after)."""
        now = time.monotonic()
        cutoff = now - self._window_seconds
        async with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self._max_requests:
                oldest = bucket[0]
                retry_after = max(1, int(self._window_seconds - (now - oldest)) + 1)
                return False, retry_after

            bucket.append(now)
            if len(self._events) > 10_000:
                self._prune_empty(cutoff)
            return True, 0

    def _prune_empty(self, cutoff: float) -> None:
        """Elimina claves inactivas para evitar crecimiento ilimitado de memoria."""
        stale_keys = [
            key
            for key, queue in self._events.items()
            if not queue or queue[-1] <= cutoff
        ]
        for key in stale_keys:
            del self._events[key]


class IpRateLimitMiddleware(BaseHTTPMiddleware):
    """Aplica rate limiting por direccion IP en rutas de API externas."""

    _EXEMPT_PATHS: frozenset[str] = frozenset({"/health/live", "/health/ready", "/metrics"})

    def __init__(
        self,
        app,  # type: ignore[no-untyped-def]
        *,
        limiter: SlidingWindowRateLimiter,
        metrics: GatewayMetricsRegistry,
    ) -> None:
        """Configura el limitador por IP y el registro de metricas."""
        super().__init__(app)
        self._limiter = limiter
        self._metrics = metrics

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Rechaza con HTTP 429 si la IP supera el limite en la ventana activa."""
        if request.url.path in self._EXEMPT_PATHS:
            return await call_next(request)

        source_ip = getattr(request.state, "source_ip", "unknown")
        allowed, retry_after = await self._limiter.check_and_record(f"ip:{source_ip}")
        if not allowed:
            self._metrics.record_rate_limit_rejection("ip")
            correlation_id = getattr(request.state, "correlation_id", CORRELATION_ID_CTX.get())
            return build_error_response(
                status_code=429,
                code="RATE_LIMIT_EXCEEDED",
                message="Demasiadas peticiones desde esta direccion IP.",
                correlation_id=correlation_id,
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)


async def enforce_actor_rate_limit(
    *,
    actor_id: str,
    limiter: SlidingWindowRateLimiter,
    metrics: GatewayMetricsRegistry,
) -> None:
    """Verifica el limite por actor autenticado y lanza GatewayError 429 si excede."""
    allowed, retry_after = await limiter.check_and_record(f"actor:{actor_id}")
    if not allowed:
        metrics.record_rate_limit_rejection("actor")
        raise GatewayError(
            status_code=429,
            code="ACTOR_RATE_LIMIT_EXCEEDED",
            message="Demasiadas peticiones para este usuario.",
            headers={"Retry-After": str(retry_after)},
        )
