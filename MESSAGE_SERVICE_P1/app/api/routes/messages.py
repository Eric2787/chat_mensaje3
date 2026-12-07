"""Endpoints REST para envio de mensajes y confirmaciones de entrega/lectura."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import (
    get_current_user,
    get_message_service,
    get_request_trace_context,
)
from app.application.commands import SendMessageCommand, UpdateDeliveryStatusCommand
from app.application.services.message_service import MessageApplicationService
from app.domain.entities import ChatMessage, MessageDeliveryReceipt
from app.domain.value_objects import DeliveryReceiptStatus
from app.schemas.messages import (
    DeliveryAckRequest,
    DeliveryAckResponse,
    MessageObject,
    SendMessageRequest,
    SendMessageResponse,
)
from app.security.jwt_auth import AuthenticatedUser

router = APIRouter(prefix="/api/v1/messages", tags=["Messages"])


def _to_message_object(msg: ChatMessage) -> MessageObject:
    """Mapea entidad ChatMessage al esquema con los 10 campos obligatorios."""
    return MessageObject(
        message_id=msg.message_id,
        client_message_id=msg.client_message_id,
        conversation_id=msg.conversation_id,
        sender_id=msg.sender_id,
        encrypted_payload=msg.encrypted_payload,
        encryption_key_version=msg.encryption_key_version,
        created_at=msg.created_at,
        server_received_at=msg.server_received_at,
        status=msg.status,
        correlation_id=msg.correlation_id,
    )


def _to_delivery_ack_response(receipt: MessageDeliveryReceipt) -> DeliveryAckResponse:
    """Mapea recibo de entrega/lectura a esquema HTTP."""
    return DeliveryAckResponse(
        message_id=receipt.message_id,
        recipient_user_id=receipt.recipient_user_id,
        status=receipt.status,
        delivered_at_utc=receipt.delivered_at_utc,
        read_at_utc=receipt.read_at_utc,
        updated_at_utc=receipt.updated_at_utc,
    )


@router.post(
    "",
    response_model=SendMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_message(
    body: SendMessageRequest,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: MessageApplicationService = Depends(get_message_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> SendMessageResponse:
    """Envia un mensaje cifrado e idempotente dentro de una conversacion autorizada."""
    correlation_id, source_ip = trace
    persisted, is_duplicate = await service.send_message(
        SendMessageCommand(
            sender_id=current_user.user_id,
            conversation_id=body.conversation_id,
            client_message_id=body.client_message_id,
            plaintext_content=body.content,
            created_at=body.created_at,
            correlation_id=correlation_id,
            source_ip=source_ip,
            transport="http",
        )
    )
    if is_duplicate:
        response.status_code = status.HTTP_200_OK
    return SendMessageResponse(
        message=_to_message_object(persisted),
        idempotent_replay=is_duplicate,
    )


@router.post(
    "/{message_id}/delivered",
    response_model=DeliveryAckResponse,
    status_code=status.HTTP_200_OK,
)
async def mark_message_delivered(
    message_id: str,
    body: DeliveryAckRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: MessageApplicationService = Depends(get_message_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> DeliveryAckResponse:
    """Registra confirmacion de entrega de mensaje para el destinatario autenticado."""
    correlation_id, source_ip = trace
    _ = body
    receipt = await service.update_delivery_status(
        UpdateDeliveryStatusCommand(
            message_id=message_id,
            recipient_user_id=current_user.user_id,
            status=DeliveryReceiptStatus.DELIVERED,
            correlation_id=correlation_id,
            source_ip=source_ip,
            transport="http",
        )
    )
    return _to_delivery_ack_response(receipt)


@router.post(
    "/{message_id}/read",
    response_model=DeliveryAckResponse,
    status_code=status.HTTP_200_OK,
)
async def mark_message_read(
    message_id: str,
    body: DeliveryAckRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: MessageApplicationService = Depends(get_message_service),
    trace: tuple[str, str] = Depends(get_request_trace_context),
) -> DeliveryAckResponse:
    """Registra confirmacion de lectura de mensaje para el destinatario autenticado."""
    correlation_id, source_ip = trace
    _ = body
    receipt = await service.update_delivery_status(
        UpdateDeliveryStatusCommand(
            message_id=message_id,
            recipient_user_id=current_user.user_id,
            status=DeliveryReceiptStatus.READ,
            correlation_id=correlation_id,
            source_ip=source_ip,
            transport="http",
        )
    )
    return _to_delivery_ack_response(receipt)
