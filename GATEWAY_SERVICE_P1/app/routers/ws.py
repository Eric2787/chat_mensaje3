"""Relay WebSocket bidireccional autenticado WS /ws/chat -> MESSAGE_SERVICE_P1."""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import logging
import uuid

import websockets
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from websockets.exceptions import ConnectionClosed, ConnectionClosedOK, WebSocketException

from app.exceptions import GatewayError
from app.logging_config import log_event
from app.security.jwt_validator import AuthenticatedPrincipal

router = APIRouter(tags=["websocket"])


def _headers_kwarg_name() -> str:
    """Devuelve 'additional_headers' o 'extra_headers' segun version de websockets."""
    params = inspect.signature(websockets.connect).parameters
    return "additional_headers" if "additional_headers" in params else "extra_headers"


def _resolve_ws_principal(websocket: WebSocket) -> AuthenticatedPrincipal:
    """Obtiene identidad de actor y rol desde cabeceras o query params sin tokens."""
    actor_id = (
        websocket.headers.get("x-actor-id")
        or websocket.query_params.get("user_id")
        or ""
    ).strip()
    if not actor_id or len(actor_id) > 64:
        raise GatewayError(
            status_code=401,
            code="AUTHENTICATION_REQUIRED",
            message="Se requiere cabecera X-Actor-ID o parametro user_id para abrir WebSocket.",
        )

    role = (
        websocket.headers.get("x-actor-role")
        or websocket.query_params.get("role")
        or "USER"
    ).strip().upper() or "USER"
    session_id = (websocket.headers.get("x-session-id") or "ws-session").strip()
    return AuthenticatedPrincipal(
        actor_id=actor_id,
        role=role,
        jti=session_id,
        claims={"sub": actor_id, "role": role},
    )


@router.websocket("/ws/chat")
async def websocket_chat_relay(websocket: WebSocket) -> None:
    """Valida identidad de actor, aplica circuit breaker y retransmite WS bidireccional."""
    settings = websocket.app.state.settings
    logger = websocket.app.state.logger
    metrics = websocket.app.state.metrics
    breakers = websocket.app.state.circuit_breakers
    internal_ssl_context = websocket.app.state.internal_ssl_context

    correlation_id = websocket.headers.get("x-correlation-id") or str(uuid.uuid4())
    source_ip = websocket.client.host if websocket.client else "unknown"

    try:
        principal = _resolve_ws_principal(websocket)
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
        "Sesion WebSocket aceptada",
        method="WS",
        path="/ws/chat",
        status_code=101,
        result="ok",
        actor_id=principal.actor_id,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )

    upstream_headers = {
        "X-Correlation-ID": correlation_id,
        "X-Actor-ID": principal.actor_id,
        "X-Actor-Role": principal.role,
        "X-Forwarded-For": source_ip,
    }
    connect_kwargs: dict[str, object] = {
        _headers_kwarg_name(): upstream_headers,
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
            await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                exc = task.exception()
                if exc is not None and not isinstance(exc, (WebSocketDisconnect, ConnectionClosedOK)):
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
    except ConnectionClosed as exc:
        close_code = exc.rcvd.code if exc.rcvd else 1006
        close_reason = (exc.rcvd.reason if exc.rcvd else "") or ""
        if isinstance(exc, ConnectionClosedOK) or close_code in {1000, 1001, 4008, 4401, 4403}:
            log_event(
                logger,
                logging.INFO,
                "gateway_ws_upstream_closed",
                f"Backend WebSocket cerro sesion (code={close_code})",
                method="WS",
                path="/ws/chat",
                status_code=200,
                result="closed",
                actor_id=principal.actor_id,
                source_ip=source_ip,
                correlation_id=correlation_id,
                extra_fields={"close_code": close_code, "close_reason": close_reason[:120]},
            )
            with contextlib.suppress(Exception):
                await websocket.close(
                    code=1000 if close_code in {1000, 1001} else close_code,
                    reason=close_reason[:120] or "Upstream closed",
                )
        else:
            new_state = await breaker.record_failure()
            metrics.set_circuit_breaker_state("MESSAGE_SERVICE_P1", int(new_state))
            log_event(
                logger,
                logging.ERROR,
                "gateway_ws_upstream_error",
                f"Error de relay WebSocket hacia backend: {type(exc).__name__} (code={close_code})",
                method="WS",
                path="/ws/chat",
                status_code=502,
                result="error",
                actor_id=principal.actor_id,
                source_ip=source_ip,
                correlation_id=correlation_id,
                extra_fields={
                    "close_code": close_code,
                    "close_reason": close_reason[:120],
                    "target_url": settings.MESSAGE_WS_URL,
                },
            )
            with contextlib.suppress(Exception):
                await websocket.close(code=1011, reason="Upstream relay error")
    except (OSError, TimeoutError, WebSocketException) as exc:
        new_state = await breaker.record_failure()
        metrics.set_circuit_breaker_state("MESSAGE_SERVICE_P1", int(new_state))
        log_event(
            logger,
            logging.ERROR,
            "gateway_ws_upstream_error",
            f"Error de relay WebSocket hacia backend: {type(exc).__name__}: {str(exc)[:160]}",
            method="WS",
            path="/ws/chat",
            status_code=502,
            result="error",
            actor_id=principal.actor_id,
            source_ip=source_ip,
            correlation_id=correlation_id,
            extra_fields={"error_detail": str(exc)[:200], "target_url": settings.MESSAGE_WS_URL},
        )
        with contextlib.suppress(Exception):
            await websocket.close(code=1011, reason="Upstream relay error")
    finally:
        metrics.increment_ws_connections(-1)
