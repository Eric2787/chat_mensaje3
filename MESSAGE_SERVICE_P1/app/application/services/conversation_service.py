"""Servicio de aplicacion para gestion de conversaciones."""

from __future__ import annotations

import logging
import uuid

from app.application.commands import CreateConversationCommand
from app.application.queries import ListConversationsQuery
from app.domain.entities import Conversation
from app.domain.exceptions import UserBlockedError, ValidationDomainError
from app.domain.repositories import ConversationRepository
from app.domain.value_objects import ConversationType
from app.infrastructure.clients.audit_client import AuditServiceClient
from app.infrastructure.logging.logger import log_structured_event
from app.security.sanitizer import validate_identifier
from settings import Settings


class ConversationApplicationService:
    """Casos de uso para crear y consultar conversaciones."""

    def __init__(
        self,
        conversation_repo: ConversationRepository,
        audit_client: AuditServiceClient,
        settings: Settings,
    ) -> None:
        """Inicializa dependencias de repositorio, auditoria y configuracion."""
        self._conversation_repo = conversation_repo
        self._audit_client = audit_client
        self._default_retention_days = settings.default_conversation_retention_days

    async def create_conversation(self, command: CreateConversationCommand) -> Conversation:
        """Valida participantes, bloqueos y crea la conversacion via DATABASE_SERVICE_P1."""
        creator = validate_identifier(command.creator_user_id, "creator_user_id")
        sanitized_participants: list[str] = [creator]
        seen: set[str] = {creator}

        for raw_pid in command.participant_ids:
            pid = validate_identifier(raw_pid, "participant_ids")
            if pid not in seen:
                seen.add(pid)
                sanitized_participants.append(pid)

        if command.conversation_type == ConversationType.DIRECT and len(sanitized_participants) != 2:
            raise ValidationDomainError(
                message="Una conversacion DIRECT requiere exactamente 2 participantes distintos.",
                code="INVALID_DIRECT_CONVERSATION",
                status_code=422,
            )

        if command.conversation_type == ConversationType.GROUP and len(sanitized_participants) < 2:
            raise ValidationDomainError(
                message="Una conversacion GROUP requiere al menos 2 participantes.",
                code="INVALID_GROUP_CONVERSATION",
                status_code=422,
            )

        for other_user in sanitized_participants:
            if other_user == creator:
                continue
            blocked = await self._conversation_repo.is_user_blocked(
                sender_id=creator,
                recipient_id=other_user,
                correlation_id=command.correlation_id,
            )
            if blocked:
                await self._audit_client.record_event(
                    actor_id=creator,
                    actor_type="USER",
                    action="CONVERSATION_CREATE",
                    resource_type="CHAT_CONVERSATION",
                    resource_id="pending",
                    source_ip=command.source_ip,
                    result="DENIED",
                    correlation_id=command.correlation_id,
                    metadata={"reason": "USER_BLOCKED"},
                )
                raise UserBlockedError(
                    message="No se puede crear la conversacion porque existe un bloqueo activo."
                )

        conversation_id = str(uuid.uuid4())
        retention_days = command.retention_days or self._default_retention_days
        title = command.title.strip() if command.title else None

        conversation = await self._conversation_repo.create_conversation(
            conversation_id=conversation_id,
            conversation_type=command.conversation_type,
            created_by=creator,
            participant_ids=sanitized_participants,
            title=title,
            retention_days=retention_days,
            correlation_id=command.correlation_id,
        )

        await self._audit_client.record_event(
            actor_id=creator,
            actor_type="USER",
            action="CONVERSATION_CREATE",
            resource_type="CHAT_CONVERSATION",
            resource_id=conversation.conversation_id,
            source_ip=command.source_ip,
            result="SUCCESS",
            correlation_id=command.correlation_id,
            metadata={
                "conversation_type": conversation.conversation_type.value,
                "participant_count": len(sanitized_participants),
            },
        )
        log_structured_event(
            level=logging.INFO,
            event_name="conversation_created",
            result="SUCCESS",
            actor_id=creator,
            correlation_id=command.correlation_id,
            source_ip=command.source_ip,
            details={"conversation_id": conversation.conversation_id},
        )
        return conversation

    async def list_conversations(self, query: ListConversationsQuery) -> list[Conversation]:
        """Lista las conversaciones activas pertenecientes al usuario autenticado."""
        user_id = validate_identifier(query.user_id, "user_id")
        return await self._conversation_repo.list_user_conversations(
            user_id=user_id,
            limit=query.limit,
            offset=query.offset,
            correlation_id=query.correlation_id,
        )
