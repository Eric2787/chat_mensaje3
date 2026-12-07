"""Cliente HTTP hacia DATABASE_SERVICE_P1 para conversaciones y archivos."""

from __future__ import annotations

from typing import Any

from app.infrastructure.clients.base_http import BaseInternalHttpClient
from settings import Settings


class DatabaseServiceClient(BaseInternalHttpClient):
    """Cliente especializado para operaciones de archivos via DATABASE_SERVICE_P1."""

    def __init__(
        self,
        settings: Settings,
        transport: Any | None = None,
    ) -> None:
        """Inicializa cliente contra DATABASE_SERVICE_URL."""
        super().__init__(
            service_name="DATABASE_SERVICE_P1",
            base_url=str(settings.database_service_url),
            settings=settings,
            transport=transport,
        )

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
        """Consulta si existe bloqueo bidireccional entre dos usuarios."""
        _, data = await self.request_json(
            "GET",
            "/internal/v1/db/blocks/check",
            params={"user_a": sender_id, "user_b": recipient_id},
            correlation_id=correlation_id,
            max_retries=1,
        )
        return bool(data.get("is_blocked", False))

    async def get_file_by_idempotency(
        self,
        *,
        conversation_id: str,
        sender_id: str,
        client_file_id: str,
        correlation_id: str,
    ) -> dict[str, Any] | None:
        """Busca archivo por clave logica de idempotencia."""
        status_code, data = await self.request_json(
            "GET",
            "/internal/v1/db/files/idempotency",
            params={
                "conversation_id": conversation_id,
                "sender_id": sender_id,
                "client_file_id": client_file_id,
            },
            correlation_id=correlation_id,
            max_retries=1,
        )
        if status_code == 404 or not data.get("file_id"):
            return None
        return data

    async def create_file(
        self,
        payload: dict[str, Any],
        correlation_id: str,
    ) -> tuple[int, dict[str, Any]]:
        """Persiste metadatos de archivo cifrado en DATABASE_SERVICE_P1."""
        return await self.request_json(
            "POST",
            "/internal/v1/db/files",
            json_body=payload,
            correlation_id=correlation_id,
            max_retries=0,
        )

    async def get_file(
        self,
        file_id: str,
        correlation_id: str,
    ) -> dict[str, Any] | None:
        """Obtiene metadatos de archivo activo por FILE_ID."""
        status_code, data = await self.request_json(
            "GET",
            f"/internal/v1/db/files/{file_id}",
            correlation_id=correlation_id,
            max_retries=1,
        )
        if status_code == 404 or not data.get("file_id"):
            return None
        return data

    async def list_conversation_files(
        self,
        *,
        conversation_id: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> list[dict[str, Any]]:
        """Lista archivos activos de una conversacion."""
        _, data = await self.request_json(
            "GET",
            f"/internal/v1/db/conversations/{conversation_id}/files",
            params={"limit": limit, "offset": offset},
            correlation_id=correlation_id,
            max_retries=1,
        )
        raw_items = data.get("items") or data.get("files") or []
        return [item for item in raw_items if isinstance(item, dict)]

    async def delete_file(
        self,
        file_id: str,
        correlation_id: str,
    ) -> dict[str, Any]:
        """Solicita borrado logico de un archivo en DATABASE_SERVICE_P1."""
        _, data = await self.request_json(
            "DELETE",
            f"/internal/v1/db/files/{file_id}",
            correlation_id=correlation_id,
            max_retries=0,
        )
        return data
