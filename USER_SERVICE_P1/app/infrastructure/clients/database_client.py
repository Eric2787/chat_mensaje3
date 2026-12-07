"""Cliente HTTPX resiliente hacia DATABASE_SERVICE_P1."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from app.domain.exceptions.user_exceptions import ExternalServiceUnavailableError
from app.infrastructure.clients.circuit_breaker import CircuitBreaker

IDEMPOTENT_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "PUT", "DELETE"})


def build_httpx_tls_kwargs(
    *,
    ca_cert_path: str | None,
    client_cert_path: str | None,
    client_key_path: str | None,
) -> dict[str, Any]:
    """Construye opciones TLS/mTLS seguras para httpx.AsyncClient."""
    kwargs: dict[str, Any] = {"verify": ca_cert_path if ca_cert_path else True}
    if client_cert_path and client_key_path:
        kwargs["cert"] = (client_cert_path, client_key_path)
    return kwargs


class DatabaseHttpClient:
    """Cliente HTTPX con TLS/mTLS, X-Service-Token, timeouts, reintentos y circuit breaker."""

    def __init__(
        self,
        *,
        base_url: str,
        service_token: str,
        timeout_seconds: float = 5.0,
        max_retries: int = 2,
        ca_cert_path: str | None = None,
        client_cert_path: str | None = None,
        client_key_path: str | None = None,
        circuit_breaker: CircuitBreaker | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._service_token = service_token
        self._max_retries = max_retries
        self._circuit_breaker = circuit_breaker or CircuitBreaker(name="DATABASE_SERVICE_P1")
        self._owns_client = client is None
        tls_kwargs = build_httpx_tls_kwargs(
            ca_cert_path=ca_cert_path,
            client_cert_path=client_cert_path,
            client_key_path=client_key_path,
        )
        self._client = client or httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(timeout_seconds),
            **tls_kwargs,
        )

    async def close(self) -> None:
        """Cierra el cliente HTTPX si pertenece a esta instancia."""
        if self._owns_client:
            await self._client.aclose()

    async def request(
        self,
        method: str,
        path: str,
        *,
        correlation_id: str,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        """Ejecuta una llamada HTTP aplicando reintentos solo en metodos idempotentes."""
        await self._circuit_breaker.before_call()

        upper_method = method.upper()
        allow_retry = upper_method in IDEMPOTENT_METHODS
        attempts = (self._max_retries + 1) if allow_retry else 1
        headers = {
            "X-Source-Service": "USER_SERVICE_P1",
            "X-Correlation-ID": correlation_id,
            "Accept": "application/json",
        }
        if self._service_token:
            headers["X-Service-Token"] = self._service_token

        last_exc: Exception | None = None
        for attempt in range(attempts):
            try:
                response = await self._client.request(
                    method=upper_method,
                    url=path,
                    headers=headers,
                    json=json_body,
                    params=params,
                )
                if response.status_code >= 500:
                    await self._circuit_breaker.record_failure()
                    if attempt < attempts - 1:
                        await asyncio.sleep(0.1 * (2**attempt))
                        continue
                    raise ExternalServiceUnavailableError(
                        f"DATABASE_SERVICE_P1 respondio con estado {response.status_code}."
                    )
                await self._circuit_breaker.record_success()
                return response
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                await self._circuit_breaker.record_failure()
                if attempt < attempts - 1:
                    await asyncio.sleep(0.1 * (2**attempt))
                    continue
                raise ExternalServiceUnavailableError(
                    "No fue posible comunicarse con DATABASE_SERVICE_P1."
                ) from exc

        raise ExternalServiceUnavailableError(
            "Error inesperado comunicando con DATABASE_SERVICE_P1."
        ) from last_exc
