"""Cliente HTTP hacia DATABASE_SERVICE_P1."""

from __future__ import annotations

from typing import Any

import httpx

from app.infrastructure.clients.base_http import BaseInternalHttpClient
from settings import Settings


class DatabaseServiceClient(BaseInternalHttpClient):
    """Cliente especializado para operaciones de persistencia via DATABASE_SERVICE_P1."""

    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Inicializa cliente contra DATABASE_SERVICE_URL."""
        super().__init__(
            service_name="DATABASE_SERVICE_P1",
            base_url=str(settings.database_service_url),
            settings=settings,
            transport=transport,
        )

    async def create_conversation(
        self,
        payload: dict[str, Any],
        correlation_id: str,
    ) -> dict[str, Any]:
        """Solicita la creacion de una conversacion en DATABASE_SERVICE_P1."""
        _, data = await self.request_json(
            "POST",
            "/internal/v1/db/conversations",
            json_body=payload,
            correlation_id=correlation_id,
            max_retries=0,
        )
        return data

    async def list_conversations(
        self,
        user_id: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> dict[str, Any]:
        """Lista conversaciones en las que el usuario es participante activo."""
        _, data = await self.request_json(
            "GET",
            "/internal/v1/db/conversations",
            params={"user_id": user_id, "limit": limit, "offset": offset},
            correlation_id=correlation_id,
            max_retries=1,
        )
        return data

    async def get_conversation(
        self,
        conversation_id: str,
        correlation_id: str,
    ) -> dict[str, Any] | None:
        """Obtiene metadatos y participantes de una conversacion."""
        status_code, data = await self.request_json(
            "GET",
            f"/internal/v1/db/conversations/{conversation_id}",
            correlation_id=correlation_id,
            max_retries=1,
        )
        if status_code == 404:
            return None
        return data

    async def check_user_block(
        self,
        sender_id: str,
        recipient_id: str,
        correlation_id: str,
    ) -> bool:
        """Consulta si existe bloqueo activo en cualquiera de las direcciones."""
        _, data = await self.request_json(
            "GET",
            "/internal/v1/db/blocks/check",
            params={"user_a": sender_id, "user_b": recipient_id},
            correlation_id=correlation_id,
            max_retries=1,
        )
        return bool(data.get("is_blocked", False))

    async def get_message_by_idempotency(
        self,
        conversation_id: str,
        sender_id: str,
        client_message_id: str,
        correlation_id: str,
    ) -> dict[str, Any] | None:
        """Busca mensaje existente por clave unica de idempotencia."""
        status_code, data = await self.request_json(
            "GET",
            "/internal/v1/db/messages/idempotency",
            params={
                "conversation_id": conversation_id,
                "sender_id": sender_id,
                "client_message_id": client_message_id,
            },
            correlation_id=correlation_id,
            max_retries=1,
        )
        if status_code == 404 or not data.get("message_id"):
            return None
        return data

    async def create_message(
        self,
        payload: dict[str, Any],
        correlation_id: str,
    ) -> tuple[int, dict[str, Any]]:
        """Persiste un mensaje cifrado en DATABASE_SERVICE_P1."""
        return await self.request_json(
            "POST",
            "/internal/v1/db/messages",
            json_body=payload,
            correlation_id=correlation_id,
            max_retries=0,
        )

    async def get_message(
        self,
        message_id: str,
        correlation_id: str,
    ) -> dict[str, Any] | None:
        """Obtiene un mensaje persistido por su message_id."""
        status_code, data = await self.request_json(
            "GET",
            f"/internal/v1/db/messages/{message_id}",
            correlation_id=correlation_id,
            max_retries=1,
        )
        if status_code == 404 or not data.get("message_id"):
            return None
        return data

    async def update_delivery_status(
        self,
        message_id: str,
        payload: dict[str, Any],
        correlation_id: str,
    ) -> dict[str, Any]:
        """Registra estado DELIVERED o READ para un destinatario."""
        _, data = await self.request_json(
            "POST",
            f"/internal/v1/db/messages/{message_id}/delivery-status",
            json_body=payload,
            correlation_id=correlation_id,
            max_retries=1,
        )
        return data
