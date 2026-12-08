"""Estructuras tipadas de sesion, mensajeria, errores normalizados y cola UI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class GatewayApiError(Exception):
    """Error devuelto por GATEWAY_SERVICE_P1 en formato normalizado."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        correlation_id: str = "-",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa la excepcion conservando codigo canonico y correlation_id."""
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.correlation_id = correlation_id
        self.details = details or []

    def format_for_user(self) -> str:
        """Devuelve un texto legible para mostrar al usuario en la GUI."""
        detail_parts: list[str] = []
        for item in self.details[:2]:
            if isinstance(item, dict):
                field = item.get("field")
                if not field and isinstance(item.get("loc"), list):
                    field = ".".join(str(part) for part in item["loc"] if part != "body")
                msg = item.get("message") or item.get("msg")
                if field and msg:
                    detail_parts.append(f"{field}: {msg}")
                elif msg:
                    detail_parts.append(str(msg))
            elif item:
                detail_parts.append(str(item))
        detail_suffix = f" ({'; '.join(detail_parts)})" if detail_parts else ""
        return f"[{self.code}] {self.message}{detail_suffix} (ID: {self.correlation_id})"


@dataclass(frozen=True, slots=True)
class AuthSession:
    """Representa la sesion activa del usuario autenticado (sin contraseña)."""

    user_id: str
    username: str
    role: str
    display_name: str = ""


@dataclass(frozen=True, slots=True)
class ContactItem:
    """Contacto o usuario encontrado en busquedas o lista de bloqueados."""

    user_id: str
    username: str
    display_name: str = ""
    status: str = "active"


@dataclass(frozen=True, slots=True)
class ConversationItem:
    """Resumen de conversacion 1:1 o grupo."""

    conversation_id: str
    title: str
    participants: list[str] = field(default_factory=list)
    unread_count: int = 0


@dataclass(slots=True)
class ChatMessage:
    """Mensaje de chat con estado de entrega y lectura."""

    message_id: str
    conversation_id: str
    sender_id: str
    sender_name: str
    body: str
    created_at_utc: str
    delivery_status: str = "SENT"


@dataclass(frozen=True, slots=True)
class FileAttachmentItem:
    """Metadatos de archivo adjunto cifrado en una conversacion."""

    file_id: str
    conversation_id: str
    sender_id: str
    original_filename: str
    content_type: str
    size_bytes: int
    sha256_plaintext: str
    created_at_utc: str


@dataclass(frozen=True, slots=True)
class UIEvent:
    """Evento thread-safe emitido desde hilos de red hacia la cola de Tkinter."""

    event_type: str
    payload: dict[str, Any] = field(default_factory=dict)
