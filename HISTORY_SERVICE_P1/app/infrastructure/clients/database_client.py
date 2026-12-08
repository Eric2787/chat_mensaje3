"""Cliente HTTP hacia DATABASE_SERVICE_P1 para consultas de historial."""

from __future__ import annotations

from typing import Any

import httpx

from app.infrastructure.clients.base_http import BaseInternalHttpClient
from settings import Settings


class DatabaseServiceClient(BaseInternalHttpClient):
    """Consulta conversaciones y mensajes historicos via DATABASE_SERVICE_P1."""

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

    async def list_conversations(
        self,
        user_id: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> dict[str, Any]:
        """Obtiene conversaciones en las que participa el usuario."""
        _, data = await self.request_json(
            "GET",
            f"/internal/v1/db/conversations/for-user/{user_id}",
            correlation_id=correlation_id,
            max_retries=1,
        )
        if "items" in data and isinstance(data["items"], list):
            data["items"] = data["items"][offset : offset + limit]
        return data

    async def get_conversation(
        self,
        conversation_id: str,
        correlation_id: str,
    ) -> dict[str, Any] | None:
        """Obtiene detalles y lista de participantes activos de una conversacion."""
        status_code, data = await self.request_json(
            "GET",
            f"/internal/v1/db/conversations/{conversation_id}",
            correlation_id=correlation_id,
            max_retries=1,
        )
        if status_code == 404 or not data.get("conversation_id"):
            return None
        return data

    async def query_messages(
        self,
        *,
        conversation_id: str,
        from_utc: str | None,
        to_utc: str | None,
        cursor_created_at: str | None,
        cursor_message_id: str | None,
        limit: int,
        correlation_id: str,
    ) -> dict[str, Any]:
        """Consulta pagina de mensajes cifrados ordenados por (created_at, message_id)."""
        params: dict[str, Any] = {"limit": limit}
        if from_utc is not None:
            params["from_utc"] = from_utc
        if to_utc is not None:
            params["to_utc"] = to_utc
        if cursor_created_at is not None and cursor_message_id is not None:
            params["cursor_created_at"] = cursor_created_at
            params["cursor_message_id"] = cursor_message_id

        _, data = await self.request_json(
            "GET",
            f"/internal/v1/db/history/conversations/{conversation_id}/messages",
            params={"limit": limit, "offset": 0},
            correlation_id=correlation_id,
            max_retries=1,
        )
        return data
