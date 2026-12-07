"""Relay WebSocket bidireccional autenticado WS /ws/chat -> MESSAGE_SERVICE_P1."""

from __future__ import annotations

import asyncio
import logging
import uuid

import websockets
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from websockets.exceptions import WebSocketException

from app.exceptions import GatewayError
from app.logging_config import log_event
from app.security.jwt_validator import AuthenticatedPrincipal, extract_bearer_token

router = APIRouter(tags=["websocket"])


def _resolve_ws_token(websocket: WebSocket) -> str:
    """Obtiene el JWT RS256 desde Authorization Bearer o subprotocolo bearer."""
    auth_header = websocket.headers.get("authorization")
    if auth_header:
        return extract_bearer_token(auth_header)

    subprotocols = websocket.headers.get("sec-websocket-protocol", "")
    for item in subprotocols.split(","):
        cleaned = item.strip()
        if cleaned.lower().startswith("bearer.") and len(cleaned) > 7:
            return cleaned[7:].strip()

    raise GatewayError(
        status_code=401,
        code="AUTHENTICATION_REQUIRED",
        message="Se requiere token Bearer para abrir WebSocket.",
    )


@router.websocket("/ws/chat")
async def websocket_chat_relay(websocket: WebSocket) -> None:
    """Valida JWT externo, inyecta X-Service-Token y retransmite trafico WS bidireccional."""
    settings = websocket.app.state.settings
    logger = websocket.app.state.logger
    metrics = websocket.app.state.metrics
    validator = websocket.app.state.jwt_validator
    token_minter = websocket.app.state.token_minter
    breakers = websocket.app.state.circuit_breakers
    internal_ssl_context = websocket.app.state.internal_ssl_context

    correlation_id = websocket.headers.get("x-correlation-id") or str(uuid.uuid4())
    source_ip = websocket.client.host if websocket.client else "unknown"

    try:
        raw_token = _resolve_ws_token(websocket)
        principal: AuthenticatedPrincipal = validator.validate_token(raw_token)
    except GatewayError as exc:
        log_event(
            logger,
            logging.WARNING,
            "gateway_ws_auth_rejected",
            f"Conexion WS rechazada: {exc.code}",
            method="WS",
            path="/ws/chat",
            status_code=401,
            result="rejected",
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        await websocket.close(code=1008, reason="Unauthorized")
        return

    breaker = breakers.get("MESSAGE_SERVICE_P1")
    allowed, state = await breaker.allow_request()
    metrics.set_circuit_breaker_state("MESSAGE_SERVICE_P1", int(state))
    if not allowed:
        await websocket.close(code=1013, reason="Service temporarily unavailable")
        return

    await websocket.accept()
    metrics.increment_ws_connections(1)
    log_event(
        logger,
        logging.INFO,
        "gateway_ws_connected",
        "Sesion WebSocket autenticada y aceptada",
        method="WS",
        path="/ws/chat",
        status_code=101,
        result="ok",
        actor_id=principal.actor_id,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )

    service_token = token_minter.mint(
        audience="MESSAGE_SERVICE_P1",
        actor_id=principal.actor_id,
        actor_role=principal.role,
        correlation_id=correlation_id,
    )
    upstream_headers = {
        "X-Service-Token": service_token,
        "X-Correlation-ID": correlation_id,
        "X-Actor-ID": principal.actor_id,
        "X-Actor-Role": principal.role,
        "X-Forwarded-For": source_ip,
    }
    connect_kwargs: dict[str, object] = {
        "additional_headers": upstream_headers,
        "open_timeout": settings.HTTP_TIMEOUT_SECONDS,
        "ping_interval": settings.WS_HEARTBEAT_SECONDS,
        "max_size": settings.WS_MAX_MESSAGE_BYTES,
    }
    if settings.MESSAGE_WS_URL.startswith("wss://"):
        connect_kwargs["ssl"] = internal_ssl_context

    try:
        async with websockets.connect(settings.MESSAGE_WS_URL, **connect_kwargs) as upstream_ws:
            await breaker.record_success()
            metrics.set_circuit_breaker_state("MESSAGE_SERVICE_P1", 0)

            async def client_to_upstream() -> None:
                while True:
                    message = await websocket.receive()
                    msg_type = message.get("type")
                    if msg_type == "websocket.disconnect":
                        break
                    text_data = message.get("text")
                    bytes_data = message.get("bytes")
                    if text_data is not None:
                        if len(text_data.encode("utf-8")) > settings.WS_MAX_MESSAGE_BYTES:
                            await websocket.close(code=1009, reason="Message too big")
                            break
                        await upstream_ws.send(text_data)
                    elif bytes_data is not None:
                        if len(bytes_data) > settings.WS_MAX_MESSAGE_BYTES:
                            await websocket.close(code=1009, reason="Message too big")
                            break
                        await upstream_ws.send(bytes_data)

            async def upstream_to_client() -> None:
                async for payload in upstream_ws:
                    if isinstance(payload, bytes):
                        await websocket.send_bytes(payload)
                    else:
                        await websocket.send_text(str(payload))

            tasks = [
                asyncio.create_task(client_to_upstream()),
                asyncio.create_task(upstream_to_client()),
            ]
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            for task in done:
                exc = task.exception()
                if exc is not None and not isinstance(exc, WebSocketDisconnect):
                    raise exc
    except WebSocketDisconnect:
        log_event(
            logger,
            logging.INFO,
            "gateway_ws_client_disconnected",
            "Cliente WebSocket desconectado",
            method="WS",
            path="/ws/chat",
            status_code=200,
            result="closed",
            actor_id=principal.actor_id,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
    except (OSError, TimeoutError, WebSocketException) as exc:
        new_state = await breaker.record_failure()
        metrics.set_circuit_breaker_state("MESSAGE_SERVICE_P1", int(new_state))
        log_event(
            logger,
            logging.ERROR,
            "gateway_ws_upstream_error",
            f"Error de relay WebSocket hacia backend: {type(exc).__name__}",
            method="WS",
            path="/ws/chat",
            status_code=502,
            result="error",
            actor_id=principal.actor_id,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        await websocket.close(code=1011, reason="Upstream relay error")
    finally:
        metrics.increment_ws_connections(-1)
