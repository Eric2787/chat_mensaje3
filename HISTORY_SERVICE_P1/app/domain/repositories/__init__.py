"""Contratos abstractos de repositorio de historial."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from app.domain.entities import Conversation, EncryptedHistoryMessage
from app.domain.value_objects import CursorPosition


class HistoryRepository(ABC):
    """Contrato de lectura historica delegada a DATABASE_SERVICE_P1."""

    @abstractmethod
    async def list_user_conversations(
        self,
        user_id: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> list[Conversation]:
        """Lista conversaciones en las que participa el usuario."""
        raise NotImplementedError("Subclasses must implement list_user_conversations.")

    @abstractmethod
    async def get_conversation(
        self,
        conversation_id: str,
        correlation_id: str,
    ) -> Conversation | None:
        """Obtiene metadatos y participantes de una conversacion."""
        raise NotImplementedError("Subclasses must implement get_conversation.")

    @abstractmethod
    async def query_conversation_messages(
        self,
        *,
        conversation_id: str,
        from_utc: datetime | None,
        to_utc: datetime | None,
        cursor: CursorPosition | None,
        limit: int,
        correlation_id: str,
    ) -> list[EncryptedHistoryMessage]:
        """Consulta mensajes cifrados paginados por cursor (created_at, message_id)."""
        raise NotImplementedError("Subclasses must implement query_conversation_messages.")
