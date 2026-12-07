"""Endpoint WebSocket /ws/chat con autenticacion JWT, heartbeat y reconexion."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.dependencies import ServiceContainer
from app.application.commands import SendMessageCommand, UpdateDeliveryStatusCommand
from app.domain.exceptions import ServiceBaseError
from app.domain.value_objects import DeliveryReceiptStatus
from app.infrastructure.logging.logger import log_structured_event
from app.security.jwt_auth import AuthenticatedUser
from app.utils.correlation import sanitize_trace_id
from app.utils.time_utils import format_utc_iso, parse_utc_iso, utc_now

router = APIRouter(tags=["WebSocket"])


def _extract_ws_client_ip(websocket: WebSocket) -> str:
    """Obtiene IP de origen del cliente WebSocket."""
    if websocket.client and websocket.client.host:
        return websocket.client.host
    return "0.0.0.0"


async def _authenticate_websocket(
    websocket: WebSocket,
    container: ServiceContainer,
    correlation_id: str,
) -> AuthenticatedUser:
    """Autentica WebSocket via JWT (si esta activo), cabeceras del Gateway o frame 'auth'."""
    auth_header = websocket.headers.get("authorization")
    if auth_header and container.jwt_verifier is not None:
        return container.jwt_verifier.verify_bearer_header(auth_header)

    header_actor = (
        websocket.headers.get("x-actor-id")
        or websocket.query_params.get("user_id")
        or ""
    ).strip()
    if header_actor:
        role_val = (websocket.headers.get("x-actor-role") or "USER").strip().upper() or "USER"
        return AuthenticatedUser(user_id=header_actor, roles=(role_val,), permissions=())

    first_frame = await asyncio.wait_for(websocket.receive_json(), timeout=10.0)
    if not isinstance(first_frame, dict) or first_frame.get("type") != "auth":
        raise ServiceBaseError(
            code="WS_AUTH_REQUIRED",
            message="Se requiere cabecera X-Actor-ID o mensaje inicial de tipo 'auth' con user_id.",
            status_code=401,
        )
    token = str(first_frame.get("token", "")).strip()
    if token and container.jwt_verifier is not None:
        user = container.jwt_verifier.verify_token(token)
    else:
        user_id = str(first_frame.get("user_id", "")).strip()
        if not user_id:
            raise ServiceBaseError(
                code="WS_AUTH_REQUIRED",
                message="user_id requerido en el mensaje inicial 'auth'.",
                status_code=401,
            )
        role_val = str(first_frame.get("role", "USER")).strip().upper() or "USER"
        user = AuthenticatedUser(user_id=user_id, roles=(role_val,), permissions=())

    log_structured_event(
        level=logging.INFO,
        event_name="ws_first_frame_authenticated",
        result="SUCCESS",
        actor_id=user.user_id,
        correlation_id=correlation_id,
        source_ip=_extract_ws_client_ip(websocket),
    )
    return user


async def _heartbeat_loop(
    websocket: WebSocket,
    interval_seconds: float,
) -> None:
    """Envia pings periodicos JSON para mantener viva la conexion y detectar caidas."""
    while True:
        await asyncio.sleep(interval_seconds)
        await websocket.send_json(
            {
                "type": "ping",
                "timestamp_utc": format_utc_iso(utc_now()),
            }
        )


async def _handle_ws_command(
    *,
    frame: dict[str, Any],
    user: AuthenticatedUser,
    connection_id: str,
    websocket: WebSocket,
    container: ServiceContainer,
    correlation_id: str,
    source_ip: str,
) -> None:
    """Despacha comandos soportados en la sesion WebSocket autenticada."""
    msg_type = str(frame.get("type", "")).strip().lower()

    if msg_type == "pong" or msg_type == "ping":
        await container.ws_manager.touch_heartbeat(user.user_id, connection_id)
        if msg_type == "ping":
            await container.ws_manager.send_personal_ack(websocket, "pong", {})
        return

    if msg_type == "subscribe":
        conversation_id = str(frame.get("conversation_id", "")).strip()
        await container.message_service.authorize_conversation_access(
            conversation_id=conversation_id,
            user_id=user.user_id,
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
        await container.ws_manager.subscribe_conversation(
            user.user_id, connection_id, conversation_id
        )
        await container.ws_manager.send_personal_ack(
            websocket,
            "subscribed",
            {"conversation_id": conversation_id},
        )
        return

    if msg_type == "reconnect":
        raw_convs = frame.get("conversation_ids", [])
        subscribed: list[str] = []
        if isinstance(raw_convs, list):
            for raw_cid in raw_convs[:50]:
                cid = str(raw_cid).strip()
                if not cid:
                    continue
                await container.message_service.authorize_conversation_access(
                    conversation_id=cid,
                    user_id=user.user_id,
                    correlation_id=correlation_id,
                    source_ip=source_ip,
                )
                await container.ws_manager.subscribe_conversation(
                    user.user_id, connection_id, cid
                )
                subscribed.append(cid)
        await container.ws_manager.send_personal_ack(
            websocket,
            "reconnected",
            {
                "subscribed_conversations": subscribed,
                "last_received_at": frame.get("last_received_at"),
                "server_time_utc": format_utc_iso(utc_now()),
            },
        )
        return

    if msg_type == "send_message":
        created_at_raw = frame.get("created_at")
        parsed_created_at = parse_utc_iso(str(created_at_raw)) if created_at_raw else None
        persisted, is_duplicate = await container.message_service.send_message(
            SendMessageCommand(
                sender_id=user.user_id,
                conversation_id=str(frame.get("conversation_id", "")),
                client_message_id=str(frame.get("client_message_id", "")),
                plaintext_content=str(frame.get("content", "")),
                created_at=parsed_created_at,
                correlation_id=correlation_id,
                source_ip=source_ip,
                transport="ws",
            )
        )
        await container.ws_manager.send_personal_ack(
            websocket,
            "message.ack",
            {
                "message_id": persisted.message_id,
                "client_message_id": persisted.client_message_id,
                "conversation_id": persisted.conversation_id,
                "sender_id": persisted.sender_id,
                "encrypted_payload": persisted.encrypted_payload,
                "encryption_key_version": persisted.encryption_key_version,
                "created_at": format_utc_iso(persisted.created_at),
                "server_received_at": format_utc_iso(persisted.server_received_at),
                "status": persisted.status.value,
                "correlation_id": persisted.correlation_id,
                "idempotent_replay": is_duplicate,
            },
        )
        return

    if msg_type in ("ack_delivered", "ack_read"):
        target_status = (
            DeliveryReceiptStatus.DELIVERED
            if msg_type == "ack_delivered"
            else DeliveryReceiptStatus.READ
        )
        receipt = await container.message_service.update_delivery_status(
            UpdateDeliveryStatusCommand(
                message_id=str(frame.get("message_id", "")),
                recipient_user_id=user.user_id,
                status=target_status,
                correlation_id=correlation_id,
                source_ip=source_ip,
                transport="ws",
            )
        )
        await container.ws_manager.send_personal_ack(
            websocket,
            "receipt.ack",
            {
                "message_id": receipt.message_id,
                "recipient_user_id": receipt.recipient_user_id,
                "status": receipt.status.value,
            },
        )
        return

    await websocket.send_json(
        {
            "error": {
                "code": "UNSUPPORTED_WS_EVENT",
                "message": "Tipo de evento WebSocket no soportado.",
                "correlation_id": correlation_id,
                "details": [],
            }
        }
    )


@router.websocket("/ws/chat")
async def websocket_chat_endpoint(websocket: WebSocket) -> None:
    """Canal WebSocket en tiempo real para mensajeria cifrada y confirmaciones."""
    container: ServiceContainer = websocket.app.state.container
    correlation_id = sanitize_trace_id(websocket.headers.get("x-correlation-id"))
    source_ip = _extract_ws_client_ip(websocket)
    connection_id = str(uuid.uuid4())

    await websocket.accept()

    user: AuthenticatedUser | None = None
    heartbeat_task: asyncio.Task[None] | None = None
    try:
        user = await _authenticate_websocket(websocket, container, correlation_id)
        await container.ws_manager.register(
            connection_id=connection_id,
            user_id=user.user_id,
            websocket=websocket,
            source_ip=source_ip,
        )
        await container.ws_manager.send_personal_ack(
            websocket,
            "connected",
            {
                "connection_id": connection_id,
                "user_id": user.user_id,
                "heartbeat_interval_seconds": container.settings.ws_heartbeat_interval_seconds,
            },
        )

        heartbeat_task = asyncio.create_task(
            _heartbeat_loop(websocket, container.settings.ws_heartbeat_interval_seconds)
        )

        idle_timeout = container.settings.ws_idle_timeout_seconds
        while True:
            raw_frame = await asyncio.wait_for(websocket.receive_json(), timeout=idle_timeout)
            frame_correlation_id = correlation_id
            if isinstance(raw_frame, dict):
                frame_correlation_id = sanitize_trace_id(
                    raw_frame.get("correlation_id") or correlation_id
                )
            try:
                if not isinstance(raw_frame, dict):
                    raise ServiceBaseError(
                        code="INVALID_WS_FRAME",
                        message="La trama WebSocket debe ser un objeto JSON.",
                        status_code=400,
                    )
                await _handle_ws_command(
                    frame=raw_frame,
                    user=user,
                    connection_id=connection_id,
                    websocket=websocket,
                    container=container,
                    correlation_id=frame_correlation_id,
                    source_ip=source_ip,
                )
            except ServiceBaseError as exc:
                await websocket.send_json(
                    {
                        "error": {
                            "code": exc.code,
                            "message": exc.message,
                            "correlation_id": frame_correlation_id,
                            "details": exc.details,
                        }
                    }
                )

    except TimeoutError:
        log_structured_event(
            level=logging.INFO,
            event_name="ws_idle_timeout",
            result="CLOSED",
            actor_id=user.user_id if user else "anonymous",
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
        with contextlib.suppress(Exception):
            await websocket.close(code=4008, reason="Idle timeout")
    except ServiceBaseError as exc:
        log_structured_event(
            level=logging.WARNING,
            event_name="ws_auth_or_limit_rejected",
            result="DENIED",
            actor_id=user.user_id if user else "anonymous",
            correlation_id=correlation_id,
            source_ip=source_ip,
            details={"code": exc.code},
        )
        with contextlib.suppress(Exception):
            await websocket.send_json(
                {
                    "error": {
                        "code": exc.code,
                        "message": exc.message,
                        "correlation_id": correlation_id,
                        "details": exc.details,
                    }
                }
            )
            await websocket.close(code=4401 if exc.status_code == 401 else 4403)
    except WebSocketDisconnect:
        log_structured_event(
            level=logging.INFO,
            event_name="ws_client_disconnected",
            result="CLOSED",
            actor_id=user.user_id if user else "anonymous",
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
    except Exception:
        log_structured_event(
            level=logging.ERROR,
            event_name="ws_unexpected_error",
            result="ERROR",
            actor_id=user.user_id if user else "anonymous",
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
        with contextlib.suppress(Exception):
            await websocket.close(code=1011, reason="Internal server error")
    finally:
        if heartbeat_task is not None:
            heartbeat_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat_task
        if user is not None:
            await container.ws_manager.unregister(user.user_id, connection_id)
