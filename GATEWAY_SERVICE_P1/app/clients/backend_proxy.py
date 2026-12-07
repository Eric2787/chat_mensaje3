"""Proxy HTTP asincrono con TLS estricto, Circuit Breaker, reintentos y X-Service-Token."""

from __future__ import annotations

import asyncio
import json
import logging
import ssl
from pathlib import Path
from typing import Any

import certifi
import httpx
from fastapi import Request, Response

from app.clients.resilience import (
    RETRYABLE_STATUS_CODES,
    CircuitBreakerRegistry,
    compute_backoff_with_jitter,
    is_idempotent_request,
)
from app.exceptions import GatewayError, sanitize_external_message
from app.logging_config import log_event
from app.metrics import GatewayMetricsRegistry
from app.security.service_token import ServiceTokenMinter

_HOP_BY_HOP_HEADERS: frozenset[str] = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "host",
        "content-length",
        "x-service-token",
        "x-actor-id",
        "x-actor-role",
    }
)


def build_internal_ssl_context(ca_file: Path | None) -> ssl.SSLContext:
    """Crea contexto TLS estricto para llamadas internas; nunca desactiva verificacion."""
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    if ca_file is not None:
        if not ca_file.exists():
            raise RuntimeError(f"No existe el archivo CA interno: {ca_file}")
        context.load_verify_locations(cafile=str(ca_file))
    else:
        context.load_verify_locations(cafile=certifi.where())
    return context


class BackendProxyClient:
    """Cliente proxy resiliente hacia microservicios internos del sistema."""

    def __init__(
        self,
        *,
        http_client: httpx.AsyncClient,
        service_urls: dict[str, str],
        token_minter: ServiceTokenMinter,
        circuit_breakers: CircuitBreakerRegistry,
        metrics: GatewayMetricsRegistry,
        logger: logging.Logger,
        retry_max_attempts: int,
        retry_base_delay: float,
        retry_max_delay: float,
    ) -> None:
        """Inicializa dependencias de red, seguridad y resiliencia del proxy."""
        self._client = http_client
        self._service_urls = {k: v.rstrip("/") for k, v in service_urls.items()}
        self._token_minter = token_minter
        self._breakers = circuit_breakers
        self._metrics = metrics
        self._logger = logger
        self._retry_max_attempts = retry_max_attempts
        self._retry_base_delay = retry_base_delay
        self._retry_max_delay = retry_max_delay

        for svc_name in self._service_urls:
            self._breakers.get(svc_name)
            self._metrics.set_circuit_breaker_state(svc_name, 0)

    def get_ws_target_url(self, service_url: str) -> str:
        """Devuelve la URL WebSocket configurada."""
        return service_url.rstrip("/")

    async def forward_request(
        self,
        *,
        request: Request,
        target_service: str,
        target_path: str,
        actor_id: str,
        actor_role: str,
    ) -> Response:
        """Reenvia una peticion HTTP con circuit breaker, reintentos idempotentes y token interno."""
        base_url = self._service_urls.get(target_service)
        if base_url is None:
            raise GatewayError(
                status_code=500,
                code="UNKNOWN_BACKEND_SERVICE",
                message="Servicio de destino no configurado.",
            )

        breaker = self._breakers.get(target_service)
        allowed, state = await breaker.allow_request()
        self._metrics.set_circuit_breaker_state(target_service, int(state))
        if not allowed:
            raise GatewayError(
                status_code=503,
                code="CIRCUIT_BREAKER_OPEN",
                message=f"El servicio {target_service} se encuentra temporalmente aislado.",
            )

        correlation_id = getattr(request.state, "correlation_id", "-")
        source_ip = getattr(request.state, "source_ip", "unknown")
        body = await request.body()

        outbound_headers = self._build_outbound_headers(
            request_headers=dict(request.headers),
            target_service=target_service,
            actor_id=actor_id,
            actor_role=actor_role,
            correlation_id=correlation_id,
            source_ip=source_ip,
        )

        clean_path = target_path if target_path.startswith("/") else f"/{target_path}"
        target_url = f"{base_url}{clean_path}"
        query_params = list(request.query_params.multi_items())

        idempotent = is_idempotent_request(request.method, dict(request.headers))
        max_attempts = self._retry_max_attempts if idempotent else 1

        last_exc: Exception | None = None
        last_response: httpx.Response | None = None

        for attempt in range(max_attempts):
            if attempt > 0:
                self._metrics.record_backend_retry(target_service)
                delay = compute_backoff_with_jitter(
                    attempt - 1,
                    base_delay_seconds=self._retry_base_delay,
                    max_delay_seconds=self._retry_max_delay,
                )
                await asyncio.sleep(delay)

            try:
                upstream_response = await self._client.request(
                    method=request.method,
                    url=target_url,
                    params=query_params,
                    content=body if body else None,
                    headers=outbound_headers,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                log_event(
                    self._logger,
                    logging.WARNING,
                    "gateway_backend_transport_error",
                    f"Fallo de transporte hacia {target_service}: {type(exc).__name__}",
                    method=request.method,
                    path=request.url.path,
                    status_code=504 if isinstance(exc, httpx.TimeoutException) else 502,
                    result="retry" if attempt + 1 < max_attempts else "error",
                    correlation_id=correlation_id,
                    extra_fields={"target_service": target_service, "attempt": attempt + 1},
                )
                continue

            if upstream_response.status_code in RETRYABLE_STATUS_CODES:
                last_response = upstream_response
                if attempt + 1 < max_attempts:
                    continue
                break

            if upstream_response.status_code >= 500:
                new_state = await breaker.record_failure()
                self._metrics.set_circuit_breaker_state(target_service, int(new_state))
            else:
                new_state = await breaker.record_success()
                self._metrics.set_circuit_breaker_state(target_service, int(new_state))

            return self._convert_upstream_response(upstream_response, correlation_id)

        new_state = await breaker.record_failure()
        self._metrics.set_circuit_breaker_state(target_service, int(new_state))

        if last_response is not None:
            return self._convert_upstream_response(last_response, correlation_id)

        if isinstance(last_exc, httpx.TimeoutException):
            raise GatewayError(
                status_code=504,
                code="BACKEND_TIMEOUT",
                message=f"Tiempo de espera agotado al consultar {target_service}.",
            )
        raise GatewayError(
            status_code=502,
            code="BACKEND_UNAVAILABLE",
            message=f"No fue posible comunicarse con {target_service}.",
        )

    def _build_outbound_headers(
        self,
        *,
        request_headers: dict[str, str],
        target_service: str,
        actor_id: str,
        actor_role: str,
        correlation_id: str,
        source_ip: str,
    ) -> dict[str, str]:
        """Filtra cabeceras inseguras e inyecta X-Service-Token y trazabilidad."""
        headers: dict[str, str] = {}
        for key, value in request_headers.items():
            if key.lower() not in _HOP_BY_HOP_HEADERS:
                headers[key] = value

        headers["X-Correlation-ID"] = correlation_id
        headers["X-Forwarded-For"] = source_ip
        headers["X-Actor-ID"] = actor_id
        headers["X-Actor-Role"] = actor_role
        headers["X-Service-Token"] = self._token_minter.mint(
            audience=target_service,
            actor_id=actor_id,
            actor_role=actor_role,
            correlation_id=correlation_id,
        )
        return headers

    @staticmethod
    def _convert_upstream_response(
        upstream: httpx.Response,
        correlation_id: str,
    ) -> Response:
        """Normaliza errores de backend o reenvia respuestas validas sin filtrar IPs."""
        safe_headers = {
            k: v
            for k, v in upstream.headers.items()
            if k.lower() not in _HOP_BY_HOP_HEADERS and k.lower() != "server"
        }
        safe_headers["X-Correlation-ID"] = correlation_id

        content_type = upstream.headers.get("content-type", "")
        if upstream.status_code >= 400:
            normalized = _try_normalize_error_body(
                raw_bytes=upstream.content,
                content_type=content_type,
                status_code=upstream.status_code,
                correlation_id=correlation_id,
            )
            return Response(
                content=json.dumps(normalized, ensure_ascii=False),
                status_code=upstream.status_code,
                media_type="application/json",
                headers=safe_headers,
            )

        return Response(
            content=upstream.content,
            status_code=upstream.status_code,
            media_type=content_type.split(";")[0] if content_type else None,
            headers=safe_headers,
        )


def _try_normalize_error_body(
    *,
    raw_bytes: bytes,
    content_type: str,
    status_code: int,
    correlation_id: str,
) -> dict[str, Any]:
    """Garantiza formato normalizado {"error": ...} incluso si el backend devolvio texto plano."""
    if "application/json" in content_type.lower() and raw_bytes:
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                err = parsed["error"]
                return {
                    "error": {
                        "code": str(err.get("code", f"HTTP_{status_code}")),
                        "message": sanitize_external_message(
                            str(err.get("message", "Error en servicio interno."))
                        ),
                        "correlation_id": str(err.get("correlation_id", correlation_id)),
                        "details": err.get("details", [])
                        if isinstance(err.get("details"), list)
                        else [],
                    }
                }
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {
                "error": {
                    "code": f"UPSTREAM_{status_code}",
                    "message": "El servicio interno devolvio una respuesta invalida.",
                    "correlation_id": correlation_id,
                    "details": [],
                }
            }

    return {
        "error": {
            "code": f"UPSTREAM_{status_code}",
            "message": "La solicitud no pudo completarse en el servicio interno.",
            "correlation_id": correlation_id,
            "details": [],
        }
    }
