"""Interfaces abstractas de repositorios del dominio de mensajeria."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain.entities import ChatMessage, Conversation, MessageDeliveryReceipt
from app.domain.value_objects import ConversationType, DeliveryReceiptStatus


class ConversationRepository(ABC):
    """Contrato de persistencia de conversaciones delegada a DATABASE_SERVICE_P1."""

    @abstractmethod
    async def create_conversation(
        self,
        conversation_id: str,
        conversation_type: ConversationType,
        created_by: str,
        participant_ids: list[str],
        title: str | None,
        retention_days: int,
        correlation_id: str,
    ) -> Conversation:
        """Crea una conversacion y registra sus participantes iniciales."""
        raise NotImplementedError("Subclasses must implement create_conversation.")

    @abstractmethod
    async def list_user_conversations(
        self,
        user_id: str,
        limit: int,
        offset: int,
        correlation_id: str,
    ) -> list[Conversation]:
        """Lista las conversaciones activas de un usuario."""
        raise NotImplementedError("Subclasses must implement list_user_conversations.")

    @abstractmethod
    async def get_conversation(
        self,
        conversation_id: str,
        correlation_id: str,
    ) -> Conversation | None:
        """Obtiene una conversacion con sus participantes activos."""
        raise NotImplementedError("Subclasses must implement get_conversation.")

    @abstractmethod
    async def is_user_blocked(
        self,
        sender_id: str,
        recipient_id: str,
        correlation_id: str,
    ) -> bool:
        """Verifica si existe un bloqueo bidireccional entre dos usuarios."""
        raise NotImplementedError("Subclasses must implement is_user_blocked.")


class MessageRepository(ABC):
    """Contrato de persistencia de mensajes delegada a DATABASE_SERVICE_P1."""

    @abstractmethod
    async def find_by_idempotency_key(
        self,
        conversation_id: str,
        sender_id: str,
        client_message_id: str,
        correlation_id: str,
    ) -> ChatMessage | None:
        """Busca un mensaje existente por su clave compuesta de idempotencia."""
        raise NotImplementedError("Subclasses must implement find_by_idempotency_key.")

    @abstractmethod
    async def save_message(
        self,
        message: ChatMessage,
        correlation_id: str,
    ) -> tuple[ChatMessage, bool]:
        """Persiste un mensaje cifrado y devuelve (mensaje, fue_duplicado_idempotente)."""
        raise NotImplementedError("Subclasses must implement save_message.")

    @abstractmethod
    async def get_message(
        self,
        message_id: str,
        correlation_id: str,
    ) -> ChatMessage | None:
        """Recupera un mensaje por su identificador unico."""
        raise NotImplementedError("Subclasses must implement get_message.")

    @abstractmethod
    async def update_delivery_status(
        self,
        message_id: str,
        recipient_user_id: str,
        status: DeliveryReceiptStatus,
        correlation_id: str,
    ) -> MessageDeliveryReceipt:
        """Actualiza el estado de entrega o lectura de un mensaje."""
        raise NotImplementedError("Subclasses must implement update_delivery_status.")
