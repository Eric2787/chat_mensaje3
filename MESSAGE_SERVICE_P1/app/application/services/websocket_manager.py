"""Gestor de conexiones WebSocket con soporte de heartbeat, reconexion y difusion."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket

from app.domain.exceptions import RateLimitExceededError
from app.infrastructure.logging.logger import log_structured_event
from app.utils.metrics import ACTIVE_WEBSOCKETS
from app.utils.time_utils import format_utc_iso, utc_now


@dataclass(slots=True)
class WebSocketSession:
    """Representa una sesion WebSocket autenticada de un usuario."""

    connection_id: str
    user_id: str
    websocket: WebSocket
    source_ip: str
    subscribed_conversations: set[str] = field(default_factory=set)
    last_pong_monotonic: float = field(default_factory=time.monotonic)


class WebSocketConnectionManager:
    """Administra conexiones activas, limites por usuario y difusion por conversacion."""

    def __init__(self, max_connections_per_user: int) -> None:
        """Inicializa registro de sesiones protegido por lock asincrono."""
        self._max_connections_per_user = max_connections_per_user
        self._sessions_by_user: dict[str, dict[str, WebSocketSession]] = {}
        self._lock = asyncio.Lock()

    async def register(
        self,
        *,
        connection_id: str,
        user_id: str,
        websocket: WebSocket,
        source_ip: str,
        initial_conversations: set[str] | None = None,
    ) -> WebSocketSession:
        """Registra una sesion autenticada respetando el limite por usuario."""
        async with self._lock:
            user_sessions = self._sessions_by_user.setdefault(user_id, {})
            if len(user_sessions) >= self._max_connections_per_user:
                raise RateLimitExceededError(
                    message="Maximo de conexiones WebSocket simultaneas alcanzado para el usuario.",
                    code="WS_CONNECTION_LIMIT_EXCEEDED",
                )

            session = WebSocketSession(
                connection_id=connection_id,
                user_id=user_id,
                websocket=websocket,
                source_ip=source_ip,
                subscribed_conversations=set(initial_conversations or set()),
            )
            user_sessions[connection_id] = session
            ACTIVE_WEBSOCKETS.set(self._total_connections_unlocked())
            return session

    async def unregister(self, user_id: str, connection_id: str) -> None:
        """Elimina una sesion WebSocket y actualiza la metrica active_websockets."""
        async with self._lock:
            user_sessions = self._sessions_by_user.get(user_id)
            if user_sessions is not None:
                user_sessions.pop(connection_id, None)
                if not user_sessions:
                    self._sessions_by_user.pop(user_id, None)
            ACTIVE_WEBSOCKETS.set(self._total_connections_unlocked())

    async def subscribe_conversation(
        self,
        user_id: str,
        connection_id: str,
        conversation_id: str,
    ) -> None:
        """Suscribe una sesion activa a eventos de una conversacion autorizada."""
        async with self._lock:
            session = self._sessions_by_user.get(user_id, {}).get(connection_id)
            if session is not None:
                session.subscribed_conversations.add(conversation_id)

    async def touch_heartbeat(self, user_id: str, connection_id: str) -> None:
        """Actualiza la marca temporal del ultimo latido recibido."""
        async with self._lock:
            session = self._sessions_by_user.get(user_id, {}).get(connection_id)
            if session is not None:
                session.last_pong_monotonic = time.monotonic()

    async def broadcast_to_participants(
        self,
        *,
        participant_user_ids: list[str],
        conversation_id: str,
        event_payload: dict[str, Any],
        correlation_id: str,
    ) -> int:
        """Difunde un evento JSON a las sesiones activas de los participantes."""
        async with self._lock:
            targets: list[WebSocketSession] = []
            for uid in set(participant_user_ids):
                for session in self._sessions_by_user.get(uid, {}).values():
                    if (
                        not session.subscribed_conversations
                        or conversation_id in session.subscribed_conversations
                    ):
                        targets.append(session)

        delivered_count = 0
        for session in targets:
            try:
                await session.websocket.send_json(event_payload)
                delivered_count += 1
            except Exception:
                log_structured_event(
                    level=logging.WARNING,
                    event_name="ws_broadcast_send_failed",
                    result="WARNING",
                    actor_id=session.user_id,
                    correlation_id=correlation_id,
                    source_ip=session.source_ip,
                    details={"connection_id": session.connection_id},
                )
        return delivered_count

    async def send_personal_ack(
        self,
        websocket: WebSocket,
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        """Envia un evento de control o confirmacion por WebSocket."""
        await websocket.send_json(
            {
                "type": event_type,
                "timestamp_utc": format_utc_iso(utc_now()),
                "payload": payload,
            }
        )

    def _total_connections_unlocked(self) -> int:
        """Calcula el numero total de sesiones activas (debe llamarse con lock)."""
        return sum(len(sessions) for sessions in self._sessions_by_user.values())
