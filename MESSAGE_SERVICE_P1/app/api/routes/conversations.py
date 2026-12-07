"""Endpoints REST para gestion de conversaciones."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import (
    get_conversation_service,
    get_current_user,
    get_request_trace_context,
)
from app.application.commands import CreateConversationCommand
from app.application.queries import ListConversationsQuery
from app.application.services.conversation_service import ConversationApplicationService
from app.domain.entities import Conversation
from app.schemas.conversations import (
    ConversationListResponse,
    ConversationResponse,
    CreateConversationRequest,
    ParticipantResponse,
)
from app.security.jwt_auth import AuthenticatedUser

router = APIRouter(prefix="/api/v1/conversations", tags=["Conversations"])


def _to_conversation_response(entity: Conversation) -> ConversationResponse:
    """Transforma entidad Conversation en esquema Pydantic de salida."""
    return ConversationResponse(
        conversation_id=entity.conversation_id,
        conversation_type=entity.conversation_type,
        title=entity.title,
        created_by=entity.created_by,
        retention_days=entity.retention_days,
        created_at_utc=entity.created_at_utc,
        updated_at_utc=entity.updated_at_utc,
        participants=[
            ParticipantResponse(
                user_id=p.user_id,
                participant_role=p.participant_role,
                is_active=p.is_active,
                joined_at_utc=p.joined_at_utc,
            )
            for p in entity.participants
        ],
    )


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    body: CreateConversationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: ConversationApplicationService = Depends(get_conversation_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> ConversationResponse:
    """Crea una conversacion directa o grupal validando bloqueos y participantes."""
    correlation_id, source_ip = trace
    created = await service.create_conversation(
        CreateConversationCommand(
            creator_user_id=current_user.user_id,
            conversation_type=body.conversation_type,
            participant_ids=body.participant_ids,
            title=body.title,
            retention_days=body.retention_days,
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
    )
    return _to_conversation_response(created)


@router.get("", response_model=ConversationListResponse)
async def list_conversations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: ConversationApplicationService = Depends(get_conversation_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> ConversationListResponse:
    """Lista las conversaciones activas del usuario autenticado."""
    correlation_id, _ = trace
    items = await service.list_conversations(
        ListConversationsQuery(
            user_id=current_user.user_id,
            limit=limit,
            offset=offset,
            correlation_id=correlation_id,
        )
    )
    responses = [_to_conversation_response(item) for item in items]
    return ConversationListResponse(
        conversations=responses,
        limit=limit,
        offset=offset,
        count=len(responses),
    )
