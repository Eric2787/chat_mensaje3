"""Cliente HTTP/HTTPS exclusivo hacia GATEWAY_SERVICE_P1 con TLS estricto."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import mimetypes
import ssl
import uuid
from pathlib import Path
from typing import Any

import httpx

from app.logging_config import log_event
from app.models.schemas import (
    AuthSession,
    ChatMessage,
    ContactItem,
    ConversationItem,
    FileAttachmentItem,
    GatewayApiError,
)
from app.security.tls_context import build_strict_tls_context
from app.security.token_store import SecureTokenStore


class GatewayHttpClient:
    """Encapsula todas las llamadas REST hacia el API Gateway (nunca servicios internos)."""

    def __init__(
        self,
        *,
        base_url: str,
        token_store: SecureTokenStore,
        logger: logging.Logger,
        timeout_seconds: float = 10.0,
        ssl_context: ssl.SSLContext | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        """Inicializa el cliente HTTP con SSLContext estricto y almacen de tokens."""
        self._base_url = base_url.rstrip("/")
        self._token_store = token_store
        self._logger = logger
        self._ssl_context = ssl_context or build_strict_tls_context(None)
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            base_url=self._base_url,
            timeout=httpx.Timeout(timeout=timeout_seconds),
            verify=self._ssl_context,
            follow_redirects=False,
        )

    def reconfigure(
        self,
        *,
        base_url: str,
        ssl_context: ssl.SSLContext,
        timeout_seconds: float,
    ) -> None:
        """Actualiza URL del Gateway y contexto TLS tras cambio de configuracion."""
        if self._owns_client:
            self._client.close()
        self._base_url = base_url.rstrip("/")
        self._ssl_context = ssl_context
        self._owns_client = True
        self._client = httpx.Client(
            base_url=self._base_url,
            timeout=httpx.Timeout(timeout=timeout_seconds),
            verify=self._ssl_context,
            follow_redirects=False,
        )

    def close(self) -> None:
        """Cierra conexiones HTTP salientes."""
        if self._owns_client:
            self._client.close()

    def register(
        self,
        *,
        username: str,
        email: str,
        password: str,
        display_name: str,
    ) -> dict[str, Any]:
        """Registra una nueva cuenta en /api/v1/auth/register."""
        return self._request(
            "POST",
            "/api/v1/auth/register",
            json_body={
                "username": username,
                "email": email,
                "password": password,
                "display_name": display_name,
            },
            authenticated=False,
        )

    def login(self, *, username: str, password: str) -> AuthSession:
        """Autentica en /api/v1/auth/login y guarda sesion activa sin persistir contraseña."""
        data = self._request(
            "POST",
            "/api/v1/auth/login",
            json_body={"username": username, "password": password},
            authenticated=False,
        )
        user_info = data.get("user") if isinstance(data.get("user"), dict) else {}
        resolved_username = str(user_info.get("username") or data.get("username") or username)
        resolved_user_id = str(
            user_info.get("user_id") or data.get("user_id") or ""
        ).strip()
        resolved_role = str(user_info.get("role") or data.get("role") or "USER").strip() or "USER"
        resolved_session_id = str(
            data.get("session_id") or user_info.get("session_id") or "direct-session"
        ).strip() or "direct-session"
        access_token = str(data.get("access_token") or "").strip()
        refresh_token = str(data.get("refresh_token") or "").strip()

        if not resolved_user_id and not access_token:
            raise GatewayApiError(
                status_code=502,
                code="INVALID_AUTH_RESPONSE",
                message="El Gateway no devolvio una identidad de sesion valida.",
            )

        effective_user_id = resolved_user_id or resolved_username
        self._token_store.save_session(
            user_id=effective_user_id,
            username=resolved_username,
            role=resolved_role,
            session_id=resolved_session_id,
        )
        if access_token:
            self._token_store.save_tokens(
                username=resolved_username,
                access_token=access_token,
                refresh_token=refresh_token,
            )
        return AuthSession(
            user_id=effective_user_id,
            username=resolved_username,
            role=resolved_role,
            display_name=str(user_info.get("display_name") or resolved_username),
        )

    def refresh_session(self) -> bool:
        """Renueva el access_token usando /api/v1/auth/refresh."""
        refresh_token = self._token_store.get_refresh_token()
        if not refresh_token:
            return False
        try:
            data = self._request(
                "POST",
                "/api/v1/auth/refresh",
                json_body={"refresh_token": refresh_token},
                authenticated=False,
                allow_refresh_retry=False,
            )
        except GatewayApiError:
            self._token_store.clear()
            return False

        new_access = str(data.get("access_token", ""))
        new_refresh = str(data.get("refresh_token") or refresh_token)
        if not new_access:
            return False
        user_info = data.get("user") if isinstance(data.get("user"), dict) else {}
        self._token_store.save_tokens(
            username=str(user_info.get("username") or "session"),
            access_token=new_access,
            refresh_token=new_refresh,
        )
        return True

    def logout(self, *, all_sessions: bool = False) -> None:
        """Cierra sesion en /api/v1/auth/logout o /logout-all y limpia tokens locales."""
        endpoint = "/api/v1/auth/logout-all" if all_sessions else "/api/v1/auth/logout"
        refresh_token = self._token_store.get_refresh_token()
        try:
            self._request(
                "POST",
                endpoint,
                json_body={"refresh_token": refresh_token} if refresh_token else {},
                authenticated=True,
                allow_refresh_retry=False,
            )
        finally:
            self._token_store.clear()

    def change_password(self, *, current_password: str, new_password: str) -> None:
        """Solicita cambio de contraseña autenticado al Gateway."""
        self._request(
            "POST",
            "/api/v1/auth/change-password",
            json_body={
                "current_password": current_password,
                "new_password": new_password,
            },
            authenticated=True,
        )

    def search_users(self, query: str) -> list[ContactItem]:
        """Busca usuarios en /api/v1/users/search."""
        data = self._request(
            "GET",
            "/api/v1/users/search",
            params={"q": query},
            authenticated=True,
        )
        raw_items = data.get("users") or data.get("items") or []
        return [self._parse_contact(item) for item in raw_items if isinstance(item, dict)]

    def list_contacts(self) -> list[ContactItem]:
        """Lista contactos en /api/v1/contacts."""
        data = self._request("GET", "/api/v1/contacts", authenticated=True)
        raw_items = data.get("contacts") or data.get("items") or []
        return [self._parse_contact(item) for item in raw_items if isinstance(item, dict)]

    def add_contact(self, target_user_id: str) -> None:
        """Agrega un contacto mediante POST /api/v1/contacts/{id}."""
        self._request(
            "POST",
            f"/api/v1/contacts/{target_user_id}",
            json_body={},
            authenticated=True,
        )

    def remove_contact(self, target_user_id: str) -> None:
        """Elimina un contacto mediante DELETE /api/v1/contacts/{id}."""
        self._request("DELETE", f"/api/v1/contacts/{target_user_id}", authenticated=True)

    def list_blocked_users(self) -> list[ContactItem]:
        """Lista usuarios bloqueados en /api/v1/blocked-users."""
        data = self._request("GET", "/api/v1/blocked-users", authenticated=True)
        raw_items = data.get("blocked_users") or data.get("items") or []
        return [self._parse_contact(item) for item in raw_items if isinstance(item, dict)]

    def block_user(self, target_user_id: str) -> None:
        """Bloquea un usuario en /api/v1/blocked-users/{id}."""
        self._request(
            "POST",
            f"/api/v1/blocked-users/{target_user_id}",
            json_body={},
            authenticated=True,
        )

    def unblock_user(self, target_user_id: str) -> None:
        """Desbloquea un usuario en /api/v1/blocked-users/{id}."""
        self._request("DELETE", f"/api/v1/blocked-users/{target_user_id}", authenticated=True)

    def list_conversations(self) -> list[ConversationItem]:
        """Obtiene conversaciones activas en /api/v1/conversations."""
        data = self._request("GET", "/api/v1/conversations", authenticated=True)
        raw_items = data.get("conversations") or data.get("items") or []
        result: list[ConversationItem] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            result.append(
                ConversationItem(
                    conversation_id=str(item.get("conversation_id") or item.get("id") or ""),
                    title=str(item.get("title") or item.get("name") or "Chat"),
                    participants=[
                        str(p.get("user_id", "")) if isinstance(p, dict) else str(p)
                        for p in item.get("participants", [])
                    ],
                    unread_count=int(item.get("unread_count", 0)),
                )
            )
        return result

    def create_conversation(
        self,
        *,
        participant_ids: list[str],
        title: str = "",
    ) -> ConversationItem:
        """Crea o recupera una conversacion en /api/v1/conversations."""
        data = self._request(
            "POST",
            "/api/v1/conversations",
            json_body={"participant_ids": participant_ids, "title": title},
            authenticated=True,
        )
        conv = data.get("conversation") if isinstance(data.get("conversation"), dict) else data
        return ConversationItem(
            conversation_id=str(conv.get("conversation_id") or conv.get("id") or ""),
            title=str(conv.get("title") or title or "Chat"),
            participants=[
                str(p.get("user_id", "")) if isinstance(p, dict) else str(p)
                for p in conv.get("participants", participant_ids)
            ],
            unread_count=int(conv.get("unread_count", 0)),
        )

    def get_messages(self, conversation_id: str, limit: int = 50) -> list[ChatMessage]:
        """Consulta mensajes de una conversacion via /api/v1/history/conversations/{id}."""
        data = self._request(
            "GET",
            f"/api/v1/history/conversations/{conversation_id}/messages",
            params={"limit": limit},
            authenticated=True,
        )
        raw_items = data.get("messages") or data.get("items") or []
        return [self._parse_message(item) for item in raw_items if isinstance(item, dict)]

    def send_message(self, *, conversation_id: str, body: str) -> ChatMessage:
        """Envia un mensaje con Idempotency-Key hacia /api/v1/messages."""
        idempotency_key = str(uuid.uuid4())
        data = self._request(
            "POST",
            "/api/v1/messages",
            json_body={
                "conversation_id": conversation_id,
                "client_message_id": idempotency_key,
                "content": body,
            },
            extra_headers={"Idempotency-Key": idempotency_key},
            authenticated=True,
        )
        msg = data.get("message") if isinstance(data.get("message"), dict) else data
        parsed = self._parse_message(msg)
        if not parsed.body:
            parsed.body = body
        return parsed

    def acknowledge_delivery(self, message_id: str, status: str) -> None:
        """Envia confirmacion de entrega o lectura al Gateway."""
        action = "read" if status.upper() == "READ" else "delivered"
        self._request(
            "POST",
            f"/api/v1/messages/{message_id}/{action}",
            json_body={},
            authenticated=True,
        )

    def upload_file(self, *, conversation_id: str, file_path: Path) -> FileAttachmentItem:
        """Lee un archivo local y lo envia cifrable a /api/v1/files con idempotencia."""
        raw_bytes = file_path.read_bytes()
        guessed_mime, _ = mimetypes.guess_type(file_path.name)
        content_type = guessed_mime or "application/octet-stream"
        client_file_id = str(uuid.uuid4())
        data = self._request(
            "POST",
            "/api/v1/files",
            json_body={
                "conversation_id": conversation_id,
                "client_file_id": client_file_id,
                "filename": file_path.name,
                "content_type": content_type,
                "content_b64": base64.b64encode(raw_bytes).decode("ascii"),
            },
            extra_headers={"Idempotency-Key": client_file_id},
            authenticated=True,
        )
        file_obj = data.get("file") if isinstance(data.get("file"), dict) else data
        return self._parse_file(file_obj)

    def list_conversation_files(
        self, conversation_id: str, limit: int = 50
    ) -> list[FileAttachmentItem]:
        """Lista archivos compartidos en una conversacion via /api/v1/files/conversations/{id}."""
        data = self._request(
            "GET",
            f"/api/v1/files/conversations/{conversation_id}",
            params={"limit": limit},
            authenticated=True,
        )
        raw_items = data.get("files") or data.get("items") or []
        return [self._parse_file(item) for item in raw_items if isinstance(item, dict)]

    def download_file(self, *, file_id: str, destination_path: Path) -> Path:
        """Descarga un archivo descifrado desde /api/v1/files/{id}/download verificando SHA-256."""
        correlation_id = str(uuid.uuid4())
        actor_headers = self._token_store.get_actor_headers()
        token = self._token_store.get_access_token()
        if not actor_headers and not token:
            raise GatewayApiError(
                status_code=401,
                code="SESSION_REQUIRED",
                message="Debe iniciar sesion primero.",
                correlation_id=correlation_id,
            )
        path = f"/api/v1/files/{file_id}/download"
        url = path if self._owns_client else f"{self._base_url}{path}"
        headers: dict[str, str] = {"X-Correlation-ID": correlation_id}
        headers.update(actor_headers)
        if token and not actor_headers:
            headers["Authorization"] = f"Bearer {token}"
        try:
            response = self._client.request(method="GET", url=url, headers=headers)
        except httpx.HTTPError as exc:
            raise GatewayApiError(
                status_code=503,
                code="GATEWAY_UNREACHABLE",
                message="No fue posible conectar con el API Gateway.",
                correlation_id=correlation_id,
            ) from exc

        if response.status_code >= 400:
            raise self._parse_error_response(response, correlation_id)

        expected_sha256 = (response.headers.get("X-File-SHA256") or "").strip().lower()
        if expected_sha256:
            actual_sha256 = hashlib.sha256(response.content).hexdigest()
            if not hmac.compare_digest(actual_sha256, expected_sha256):
                raise GatewayApiError(
                    status_code=502,
                    code="FILE_INTEGRITY_MISMATCH",
                    message="El archivo descargado fallo la verificacion SHA-256.",
                    correlation_id=correlation_id,
                )

        destination_path.write_bytes(response.content)
        return destination_path

    def delete_file(self, file_id: str) -> None:
        """Solicita borrado logico de un archivo en /api/v1/files/{id}."""
        self._request("DELETE", f"/api/v1/files/{file_id}", authenticated=True)

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
        authenticated: bool = True,
        allow_refresh_retry: bool = True,
    ) -> dict[str, Any]:
        """Ejecuta una llamada HTTP al Gateway y normaliza errores."""
        correlation_id = str(uuid.uuid4())
        headers: dict[str, str] = {"X-Correlation-ID": correlation_id}
        if extra_headers:
            headers.update(extra_headers)
        if authenticated:
            actor_headers = self._token_store.get_actor_headers()
            token = self._token_store.get_access_token()
            if not actor_headers and not token:
                raise GatewayApiError(
                    status_code=401,
                    code="SESSION_REQUIRED",
                    message="Debe iniciar sesion primero.",
                    correlation_id=correlation_id,
                )
            headers.update(actor_headers)
            if token and not actor_headers:
                headers["Authorization"] = f"Bearer {token}"

        url = path if self._owns_client else f"{self._base_url}{path}"
        try:
            response = self._client.request(
                method=method,
                url=url,
                json=json_body,
                params=params,
                headers=headers,
            )
        except httpx.HTTPError as exc:
            log_event(
                self._logger,
                logging.WARNING,
                "gui_http_transport_error",
                f"Error de red hacia Gateway: {type(exc).__name__}",
                method=method,
                path=path,
                status_code=0,
                result="error",
                correlation_id=correlation_id,
            )
            raise GatewayApiError(
                status_code=503,
                code="GATEWAY_UNREACHABLE",
                message="No fue posible conectar con el API Gateway.",
                correlation_id=correlation_id,
            ) from exc

        if response.status_code >= 400:
            raise self._parse_error_response(response, correlation_id)

        if not response.content:
            return {}
        try:
            parsed = response.json()
            return parsed if isinstance(parsed, dict) else {"data": parsed}
        except ValueError:
            return {}

    @staticmethod
    def _parse_error_response(
        response: httpx.Response,
        fallback_cid: str,
    ) -> GatewayApiError:
        """Extrae el contrato normalizado {"error": ...} de respuestas de error."""
        try:
            data = response.json()
        except ValueError:
            data = {}

        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            err = data["error"]
            return GatewayApiError(
                status_code=response.status_code,
                code=str(err.get("code", f"HTTP_{response.status_code}")),
                message=str(err.get("message", "Error en la peticion.")),
                correlation_id=str(err.get("correlation_id", fallback_cid)),
                details=err.get("details", []) if isinstance(err.get("details"), list) else [],
            )

        if isinstance(data, dict) and "detail" in data:
            detail_val = data["detail"]
            if isinstance(detail_val, list):
                return GatewayApiError(
                    status_code=response.status_code,
                    code=f"HTTP_{response.status_code}",
                    message="Error de validacion en la solicitud.",
                    correlation_id=response.headers.get("X-Correlation-ID", fallback_cid),
                    details=[d if isinstance(d, dict) else {"message": str(d)} for d in detail_val],
                )
            return GatewayApiError(
                status_code=response.status_code,
                code=f"HTTP_{response.status_code}",
                message=str(detail_val),
                correlation_id=response.headers.get("X-Correlation-ID", fallback_cid),
            )

        return GatewayApiError(
            status_code=response.status_code,
            code=f"HTTP_{response.status_code}",
            message="El servidor devolvio una respuesta de error inesperada.",
            correlation_id=response.headers.get("X-Correlation-ID", fallback_cid),
        )

    @staticmethod
    def _parse_contact(item: dict[str, Any]) -> ContactItem:
        """Convierte un diccionario JSON en ContactItem."""
        uid = str(
            item.get("user_id")
            or item.get("contact_user_id")
            or item.get("blocked_user_id")
            or item.get("id")
            or ""
        )
        uname = str(item.get("username") or item.get("contact_username") or uid)
        display_name = str(
            item.get("display_name")
            or item.get("contact_display_name")
            or item.get("alias_name")
            or uname
        )
        return ContactItem(
            user_id=uid,
            username=uname,
            display_name=display_name,
            status=str(item.get("status") or "active"),
        )

    @staticmethod
    def _parse_message(item: dict[str, Any]) -> ChatMessage:
        """Convierte un diccionario JSON en ChatMessage."""
        return ChatMessage(
            message_id=str(item.get("message_id") or item.get("id") or ""),
            conversation_id=str(item.get("conversation_id") or ""),
            sender_id=str(item.get("sender_id") or ""),
            sender_name=str(item.get("sender_username") or item.get("sender_id") or ""),
            body=str(item.get("body") or item.get("content") or ""),
            created_at_utc=str(item.get("created_at_utc") or item.get("created_at") or ""),
            delivery_status=str(item.get("delivery_status") or item.get("status") or "SENT"),
        )

    @staticmethod
    def _parse_file(item: dict[str, Any]) -> FileAttachmentItem:
        """Convierte un diccionario JSON en FileAttachmentItem."""
        return FileAttachmentItem(
            file_id=str(item.get("file_id") or item.get("id") or ""),
            conversation_id=str(item.get("conversation_id") or ""),
            sender_id=str(item.get("sender_id") or ""),
            original_filename=str(item.get("original_filename") or "archivo"),
            content_type=str(item.get("content_type") or "application/octet-stream"),
            size_bytes=int(item.get("size_bytes") or 0),
            sha256_plaintext=str(item.get("sha256_plaintext") or ""),
            created_at_utc=str(item.get("created_at_utc") or ""),
        )
