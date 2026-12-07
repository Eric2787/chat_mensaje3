"""Endpoints REST de historial de conversaciones y mensajes descifrados."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    ServiceContainer,
    get_container,
    get_current_user,
    get_history_service,
    get_request_trace_context,
)
from app.application.queries import (
    GetConversationDetailQuery,
    GetConversationMessagesQuery,
    ListUserConversationsQuery,
)
from app.application.services.history_service import HistoryApplicationService
from app.domain.entities import Conversation
from app.schemas.history import (
    ConversationHistoryListResponse,
    ConversationHistoryResponse,
    DecryptedMessageResponse,
    HistoryMessagesPageResponse,
    ParticipantResponse,
)
from app.security.jwt_auth import AuthenticatedUser

router = APIRouter(prefix="/api/v1/history", tags=["History"])


def _to_conversation_response(entity: Conversation) -> ConversationHistoryResponse:
    """Transforma entidad Conversation a esquema HTTP."""
    return ConversationHistoryResponse(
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


@router.get("/conversations", response_model=ConversationHistoryListResponse)
async def list_history_conversations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: HistoryApplicationService = Depends(get_history_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> ConversationHistoryListResponse:
    """Lista las conversaciones en las que participa el usuario autenticado."""
    correlation_id, source_ip = trace
    items = await service.list_conversations(
        ListUserConversationsQuery(
            user_id=current_user.user_id,
            limit=limit,
            offset=offset,
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
    )
    responses = [_to_conversation_response(item) for item in items]
    return ConversationHistoryListResponse(
        conversations=responses,
        limit=limit,
        offset=offset,
        count=len(responses),
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationHistoryResponse,
)
async def get_history_conversation_detail(
    conversation_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: HistoryApplicationService = Depends(get_history_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> ConversationHistoryResponse:
    """Devuelve el detalle de una conversacion verificando pertenencia anti-IDOR."""
    correlation_id, source_ip = trace
    entity = await service.get_conversation_detail(
        GetConversationDetailQuery(
            conversation_id=conversation_id,
            user_id=current_user.user_id,
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
    )
    return _to_conversation_response(entity)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=HistoryMessagesPageResponse,
)
async def get_history_conversation_messages(
    conversation_id: str,
    from_utc: datetime | None = Query(default=None),
    to_utc: datetime | None = Query(default=None),
    cursor: str | None = Query(default=None, max_length=512),
    limit: int | None = Query(default=None, ge=1, le=500),
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: HistoryApplicationService = Depends(get_history_service),
    container: ServiceContainer = Depends(get_container),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> HistoryMessagesPageResponse:
    """Recupera mensajes historicos paginados por cursor opaco y descifrados."""
    correlation_id, source_ip = trace
    effective_limit = limit or container.settings.default_page_limit
    page = await service.get_conversation_messages(
        GetConversationMessagesQuery(
            conversation_id=conversation_id,
            user_id=current_user.user_id,
            from_utc=from_utc,
            to_utc=to_utc,
            cursor=cursor,
            limit=effective_limit,
            correlation_id=correlation_id,
            source_ip=source_ip,
        )
    )
    return HistoryMessagesPageResponse(
        conversation_id=page.conversation_id,
        messages=[
            DecryptedMessageResponse(
                message_id=m.message_id,
                client_message_id=m.client_message_id,
                conversation_id=m.conversation_id,
                sender_id=m.sender_id,
                content=m.content,
                encryption_key_version=m.encryption_key_version,
                created_at=m.created_at,
                server_received_at=m.server_received_at,
                status=m.status,
                correlation_id=m.correlation_id,
            )
            for m in page.messages
        ],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
        count=len(page.messages),
        retention_cutoff_utc=page.retention_cutoff_utc,
    )
