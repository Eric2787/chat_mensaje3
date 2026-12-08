"""Cliente base HTTPX con TLS/mTLS, X-Service-Token, timeouts y Circuit Breaker."""

from __future__ import annotations

import asyncio
import logging
import ssl
from typing import TYPE_CHECKING, Any

from app.domain.exceptions import ServiceBaseError, UpstreamServiceUnavailableError
from app.infrastructure.clients.circuit_breaker import AsyncCircuitBreaker
from app.infrastructure.logging.logger import log_structured_event
from app.utils.correlation import get_correlation_id, get_request_id
from settings import Settings

if TYPE_CHECKING:
    import httpx


def build_tls_context(settings: Settings) -> ssl.SSLContext | bool:
    """Construye contexto TLS/mTLS estricto sin desactivar nunca la verificacion."""
    if not settings.tls_enabled:
        return True

    if settings.tls_ca_cert_path is not None:
        context = ssl.create_default_context(
            purpose=ssl.Purpose.SERVER_AUTH,
            cafile=str(settings.tls_ca_cert_path),
        )
    else:
        context = ssl.create_default_context(purpose=ssl.Purpose.SERVER_AUTH)

    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED

    if settings.tls_client_cert_path is not None and settings.tls_client_key_path is not None:
        context.load_cert_chain(
            certfile=str(settings.tls_client_cert_path),
            keyfile=str(settings.tls_client_key_path),
        )
    return context


class BaseInternalHttpClient:
    """Base comun para clientes asincronos hacia servicios internos."""

    def __init__(
        self,
        service_name: str,
        base_url: str,
        settings: Settings,
        transport: Any | None = None,
        timeout: Any | None = None,
    ) -> None:
        """Configura AsyncClient HTTPX, timeouts y disyuntor de fallos."""
        import httpx

        self._httpx = httpx
        self._target_service_name = service_name
        self._base_url = base_url.rstrip("/")
        self._source_service_name = settings.service_name
        self._service_token = settings.service_auth_token.get_secret_value()
        self._circuit_breaker = AsyncCircuitBreaker(
            service_name=service_name,
            failure_threshold=settings.circuit_breaker_failure_threshold,
            recovery_seconds=settings.circuit_breaker_recovery_seconds,
            half_open_max_calls=settings.circuit_breaker_half_open_max_calls,
        )

        effective_timeout = timeout or httpx.Timeout(
            connect=settings.http_connect_timeout_seconds,
            read=settings.http_read_timeout_seconds,
            write=settings.http_write_timeout_seconds,
            pool=settings.http_pool_timeout_seconds,
        )

        client_kwargs: dict[str, Any] = {
            "base_url": self._base_url,
            "timeout": effective_timeout,
            "verify": build_tls_context(settings),
        }
        if transport is not None:
            client_kwargs["transport"] = transport

        self._client: httpx.AsyncClient = httpx.AsyncClient(**client_kwargs)

    async def close(self) -> None:
        """Cierra ordenadamente el pool de conexiones HTTPX."""
        await self._client.aclose()

    def _build_headers(self, correlation_id: str | None) -> dict[str, str]:
        """Genera cabeceras internas de trazabilidad y autenticacion opcional."""
        headers = {
            "X-Source-Service": self._source_service_name,
            "X-Correlation-ID": correlation_id or get_correlation_id(),
            "X-Request-ID": get_request_id(),
            "Accept": "application/json",
        }
        if self._service_token:
            headers["X-Service-Token"] = self._service_token
        return headers

    async def request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        correlation_id: str | None = None,
        max_retries: int = 1,
    ) -> tuple[int, dict[str, Any]]:
        """Ejecuta una peticion HTTPX con disyuntor, reintento acotado y mapeo de errores."""
        attempts = max(1, max_retries + 1)
        last_error: Exception | None = None

        for attempt in range(attempts):
            await self._circuit_breaker.before_call()
            try:
                response = await self._client.request(
                    method=method,
                    url=path,
                    json=json_body,
                    params=params,
                    headers=self._build_headers(correlation_id),
                )
            except (self._httpx.TimeoutException, self._httpx.TransportError) as exc:
                last_error = exc
                log_structured_event(
                    level=logging.ERROR,
                    event_name="upstream_http_transport_error",
                    result="ERROR",
                    method=method,
                    path=path,
                    status_code=503,
                    correlation_id=correlation_id or get_correlation_id(),
                    details={
                        "target_service": self._target_service_name,
                        "base_url": self._base_url,
                        "attempt": attempt + 1,
                        "exception_type": type(exc).__name__,
                        "error_detail": str(exc)[:200],
                    },
                )
                await self._circuit_breaker.record_failure()
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.1 * (2**attempt))
                    continue
                raise UpstreamServiceUnavailableError(
                    service_name=self._target_service_name,
                    message=f"Error de comunicacion con {self._target_service_name}.",
                    code="UPSTREAM_CONNECTION_ERROR",
                    status_code=503,
                ) from exc

            if response.status_code >= 500:
                err_payload = self._safe_parse_json(response)
                err_obj = err_payload.get("error") if isinstance(err_payload.get("error"), dict) else {}
                upstream_code = str(err_obj.get("code") or "")
                upstream_msg = str(
                    err_obj.get("message") or response.content.decode("utf-8", errors="replace")
                )[:250]
                log_structured_event(
                    level=logging.ERROR,
                    event_name="upstream_http_5xx",
                    result="ERROR",
                    method=method,
                    path=path,
                    status_code=response.status_code,
                    correlation_id=correlation_id or get_correlation_id(),
                    details={
                        "target_service": self._target_service_name,
                        "base_url": self._base_url,
                        "attempt": attempt + 1,
                        "upstream_code": upstream_code,
                        "upstream_detail": upstream_msg,
                    },
                )
                await self._circuit_breaker.record_failure()
                if attempt + 1 < attempts and response.status_code in (502, 503, 504):
                    await asyncio.sleep(0.1 * (2**attempt))
                    continue
                raise UpstreamServiceUnavailableError(
                    service_name=self._target_service_name,
                    message=f"{self._target_service_name} respondio con error interno.",
                    code="UPSTREAM_HTTP_ERROR",
                    status_code=502,
                )

            await self._circuit_breaker.record_success()
            data = self._safe_parse_json(response)
            if response.status_code >= 400 and response.status_code != 404:
                self._raise_mapped_client_error(response.status_code, data)
            return response.status_code, data

        raise UpstreamServiceUnavailableError(
            service_name=self._target_service_name,
            message=f"No fue posible contactar {self._target_service_name}.",
        ) from last_error

    @staticmethod
    def _safe_parse_json(response: Any) -> dict[str, Any]:
        """Parsea respuesta JSON sin fallar ante cuerpos vacios."""
        if not response.content:
            return {}
        try:
            parsed = response.json()
            return parsed if isinstance(parsed, dict) else {"items": parsed}
        except ValueError:
            return {}

    def _raise_mapped_client_error(self, status_code: int, payload: dict[str, Any]) -> None:
        """Propaga errores 4xx normalizados recibidos desde dependencias internas."""
        err = payload.get("error") if isinstance(payload.get("error"), dict) else {}
        code = str(err.get("code", "UPSTREAM_CLIENT_ERROR"))
        message = str(err.get("message", f"Error {status_code} en {self._target_service_name}."))
        details = err.get("details") if isinstance(err.get("details"), list) else []
        raise ServiceBaseError(
            code=code,
            message=message,
            status_code=status_code,
            details=details,
        )

    async def check_ready(self, correlation_id: str | None = None) -> bool:
        """Verifica la disponibilidad del endpoint /health/ready del servicio destino."""
        try:
            response = await self._client.get(
                "/health/ready",
                headers=self._build_headers(correlation_id),
            )
            if response.status_code != 200:
                log_structured_event(
                    level=logging.WARNING,
                    event_name="upstream_ready_check_failed",
                    result="ERROR",
                    method="GET",
                    path="/health/ready",
                    status_code=response.status_code,
                    correlation_id=correlation_id or get_correlation_id(),
                    details={
                        "target_service": self._target_service_name,
                        "base_url": self._base_url,
                        "upstream_status": response.status_code,
                    },
                )
            return response.status_code == 200
        except self._httpx.HTTPError as exc:
            log_structured_event(
                level=logging.WARNING,
                event_name="upstream_ready_check_failed",
                result="ERROR",
                method="GET",
                path="/health/ready",
                status_code=503,
                correlation_id=correlation_id or get_correlation_id(),
                details={
                    "target_service": self._target_service_name,
                    "base_url": self._base_url,
                    "exception_type": type(exc).__name__,
                    "error_detail": str(exc)[:200],
                },
            )
            return False
