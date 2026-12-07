"""Rutas de dominio para conversaciones, mensajes e historial."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import get_database_service
from app.application.commands.db_commands import CreateMessageCommand
from app.application.services.database_service import DatabaseApplicationService
from app.schemas.db_schemas import (
    ConversationCreateRequest,
    ConversationResponse,
    MessageCreateRequest,
    MessageDeliveryStatusResponse,
    MessageResponse,
    MessageStatusUpdateRequest,
    ParticipantResponse,
)
from app.security.service_auth import ServiceIdentity, require_service_auth

router = APIRouter(prefix="/internal/v1/db", tags=["conversations_messages"])


@router.post("/conversations", response_model=ConversationResponse, status_code=201)
async def create_conversation(
    payload: ConversationCreateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> ConversationResponse:
    """Crea una conversacion y registra sus participantes."""
    entity = service.create_conversation(
        conversation_id=payload.conversation_id,
        conversation_type=payload.conversation_type,
        title=payload.title,
        created_by=payload.created_by,
        retention_days=payload.retention_days,
        participant_ids=payload.participant_ids,
    )
    return ConversationResponse.model_validate(entity)


@router.get("/conversations/for-user/{user_id}", response_model=list[ConversationResponse])
async def list_conversations_for_user(
    user_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> list[ConversationResponse]:
    """Lista conversaciones activas de un usuario."""
    items = service.list_conversations_for_user(user_id)
    return [ConversationResponse.model_validate(item) for item in items]


@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> ConversationResponse:
    """Obtiene detalle y participantes de una conversacion."""
    entity = service.get_conversation(conversation_id)
    return ConversationResponse.model_validate(entity)


@router.get(
    "/conversations/{conversation_id}/participants/{user_id}",
    response_model=ParticipantResponse,
)
async def get_conversation_participant(
    conversation_id: str,
    user_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> ParticipantResponse:
    """Verifica y retorna la membresia de un participante."""
    entity = service.get_conversation_participant(conversation_id, user_id)
    return ParticipantResponse.model_validate(entity)


@router.post("/messages", response_model=MessageResponse, status_code=201)
async def create_message(
    payload: MessageCreateRequest,
    response: Response,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> MessageResponse:
    """Persiste un mensaje cifrado con idempotencia por (conversation_id, sender_id, client_message_id)."""
    entity = service.create_message(
        CreateMessageCommand(
            message_id=payload.message_id or str(uuid.uuid4()),
            client_message_id=payload.client_message_id,
            conversation_id=payload.conversation_id,
            sender_id=payload.sender_id,
            encrypted_payload=payload.encrypted_payload,
            encryption_key_version=payload.encryption_key_version,
            created_at_utc=payload.created_at_utc,
            correlation_id=payload.correlation_id,
            payload_size_bytes=payload.payload_size_bytes,
        )
    )
    if entity.idempotent_replay:
        response.status_code = 200
    return MessageResponse.model_validate(entity)


@router.get("/messages/{message_id}", response_model=MessageResponse)
async def get_message(
    message_id: str,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> MessageResponse:
    """Obtiene un mensaje cifrado por MESSAGE_ID."""
    entity = service.get_message(message_id)
    return MessageResponse.model_validate(entity)


@router.post("/messages/{message_id}/status", response_model=MessageDeliveryStatusResponse)
async def update_message_status(
    message_id: str,
    payload: MessageStatusUpdateRequest,
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> MessageDeliveryStatusResponse:
    """Actualiza el estado de entrega o lectura de un mensaje."""
    entity = service.update_message_status(
        message_id=message_id,
        recipient_user_id=payload.recipient_user_id,
        status=payload.status,
    )
    return MessageDeliveryStatusResponse.model_validate(entity)


@router.get(
    "/history/conversations/{conversation_id}/messages",
    response_model=list[MessageResponse],
)
async def list_conversation_history(
    conversation_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _identity: ServiceIdentity = Depends(require_service_auth),
    service: DatabaseApplicationService = Depends(get_database_service),
) -> list[MessageResponse]:
    """Obtiene el historial paginado de mensajes cifrados de una conversacion."""
    items = service.list_history(conversation_id, limit=limit, offset=offset)
    return [MessageResponse.model_validate(item) for item in items]
