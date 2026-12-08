"""Controlador principal del cliente GUI con ejecucion asincrona no bloqueante."""

from __future__ import annotations

import logging
import queue
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from app.models.schemas import AuthSession, GatewayApiError, UIEvent
from app.network.gateway_http import GatewayHttpClient
from app.network.gateway_ws import GatewayWebSocketClient
from app.security.tls_context import build_strict_tls_context
from app.security.token_store import SecureTokenStore
from app.settings import Settings


class AppController:
    """Coordina acciones de usuario en worker threads y publica resultados via queue.Queue."""

    def __init__(
        self,
        *,
        settings: Settings,
        logger: logging.Logger,
        token_store: SecureTokenStore | None = None,
        http_client: GatewayHttpClient | None = None,
        ws_client: GatewayWebSocketClient | None = None,
    ) -> None:
        """Inicializa almacen de tokens, clientes HTTP/WSS, cola UI y pool de hilos."""
        self.settings = settings
        self.logger = logger
        self.event_queue: queue.Queue[UIEvent] = queue.Queue()
        self.token_store = token_store or SecureTokenStore(settings.KEYRING_SERVICE_NAME)
        self.session: AuthSession | None = None

        ssl_ctx = build_strict_tls_context(settings.TLS_CA_FILE)
        self.http_client = http_client or GatewayHttpClient(
            base_url=settings.GATEWAY_BASE_URL,
            token_store=self.token_store,
            logger=logger,
            timeout_seconds=settings.HTTP_TIMEOUT_SECONDS,
            ssl_context=ssl_ctx,
        )
        ws_url = settings.GATEWAY_WS_URL or ""
        self.ws_client = ws_client or GatewayWebSocketClient(
            ws_url=ws_url,
            token_store=self.token_store,
            event_queue=self.event_queue,
            ssl_context=ssl_ctx,
            logger=logger,
            reconnect_base_seconds=settings.WS_RECONNECT_BASE_SECONDS,
            reconnect_max_seconds=settings.WS_RECONNECT_MAX_SECONDS,
            heartbeat_seconds=settings.WS_HEARTBEAT_SECONDS,
        )
        self._executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="gui-net")

    def shutdown(self) -> None:
        """Cierra WebSocket, pool de hilos y cliente HTTP al salir."""
        self.ws_client.stop()
        self._executor.shutdown(wait=False, cancel_futures=True)
        self.http_client.close()

    def update_gateway_config(
        self,
        *,
        gateway_base_url: str,
        tls_ca_file: Path | None,
        allow_insecure_local_http: bool,
    ) -> None:
        """Valida y aplica nueva configuracion de Gateway y certificado CA."""
        updated = Settings(
            SERVICE_NAME=self.settings.SERVICE_NAME,
            ENVIRONMENT=self.settings.ENVIRONMENT,
            GATEWAY_BASE_URL=gateway_base_url,
            GATEWAY_WS_URL=None,
            ALLOW_INSECURE_LOCAL_HTTP=allow_insecure_local_http,
            TLS_CA_FILE=tls_ca_file,
            HTTP_TIMEOUT_SECONDS=self.settings.HTTP_TIMEOUT_SECONDS,
            WS_RECONNECT_BASE_SECONDS=self.settings.WS_RECONNECT_BASE_SECONDS,
            WS_RECONNECT_MAX_SECONDS=self.settings.WS_RECONNECT_MAX_SECONDS,
            WS_HEARTBEAT_SECONDS=self.settings.WS_HEARTBEAT_SECONDS,
            POLL_FALLBACK_SECONDS=self.settings.POLL_FALLBACK_SECONDS,
            KEYRING_SERVICE_NAME=self.settings.KEYRING_SERVICE_NAME,
            LOG_LEVEL=self.settings.LOG_LEVEL,
            LOG_DIR=self.settings.LOG_DIR,
            LOG_MAX_BYTES=self.settings.LOG_MAX_BYTES,
            LOG_BACKUP_COUNT=self.settings.LOG_BACKUP_COUNT,
            HEADLESS_MODE=self.settings.HEADLESS_MODE,
        )
        ssl_ctx = build_strict_tls_context(updated.TLS_CA_FILE)
        self.settings = updated
        self.http_client.reconfigure(
            base_url=updated.GATEWAY_BASE_URL,
            ssl_context=ssl_ctx,
            timeout_seconds=updated.HTTP_TIMEOUT_SECONDS,
        )
        self.ws_client.update_endpoint(updated.GATEWAY_WS_URL or "", ssl_ctx)
        self.event_queue.put(
            UIEvent(
                event_type="config.updated",
                payload={"gateway_url": updated.GATEWAY_BASE_URL},
            )
        )

    def submit_register(
        self,
        *,
        username: str,
        email: str,
        password: str,
        display_name: str,
    ) -> None:
        """Ejecuta registro en segundo plano."""

        def task() -> dict[str, Any]:
            result = self.http_client.register(
                username=username,
                email=email,
                password=password,
                display_name=display_name,
            )
            return {"username": username, "result": result}

        self._run_bg(task, "auth.registered")

    def submit_login(self, *, username: str, password: str) -> None:
        """Ejecuta login en segundo plano y activa el cliente WebSocket."""

        def task() -> dict[str, Any]:
            session = self.http_client.login(username=username, password=password)
            self.session = session
            self.ws_client.start()
            return {"session": session}

        self._run_bg(task, "auth.logged_in")

    def submit_logout(self, *, all_sessions: bool = False) -> None:
        """Cierra sesion en segundo plano y detiene WebSocket."""

        def task() -> dict[str, Any]:
            self.ws_client.stop()
            self.http_client.logout(all_sessions=all_sessions)
            self.session = None
            return {"all_sessions": all_sessions}

        self._run_bg(task, "auth.logged_out")

    def submit_change_password(
        self,
        *,
        current_password: str,
        new_password: str,
    ) -> None:
        """Cambia contraseña del usuario autenticado en segundo plano."""

        def task() -> dict[str, Any]:
            self.http_client.change_password(
                current_password=current_password,
                new_password=new_password,
            )
            return {"changed": True}

        self._run_bg(task, "auth.password_changed")

    def submit_refresh_contacts(self) -> None:
        """Carga contactos y usuarios bloqueados en segundo plano."""

        def task() -> dict[str, Any]:
            contacts = self.http_client.list_contacts()
            blocked = self.http_client.list_blocked_users()
            return {"contacts": contacts, "blocked": blocked}

        self._run_bg(task, "contacts.loaded")

    def submit_search_users(self, query: str) -> None:
        """Busca usuarios por nombre o identificador en segundo plano."""

        def task() -> dict[str, Any]:
            users = self.http_client.search_users(query)
            return {"users": users}

        self._run_bg(task, "users.searched")

    def submit_add_contact(self, user_id: str) -> None:
        """Agrega un contacto y recarga la lista."""

        def task() -> dict[str, Any]:
            self.http_client.add_contact(user_id)
            contacts = self.http_client.list_contacts()
            blocked = self.http_client.list_blocked_users()
            return {"contacts": contacts, "blocked": blocked}

        self._run_bg(task, "contacts.loaded")

    def submit_remove_contact(self, user_id: str) -> None:
        """Elimina un contacto y recarga la lista."""

        def task() -> dict[str, Any]:
            self.http_client.remove_contact(user_id)
            contacts = self.http_client.list_contacts()
            blocked = self.http_client.list_blocked_users()
            return {"contacts": contacts, "blocked": blocked}

        self._run_bg(task, "contacts.loaded")

    def submit_block_user(self, user_id: str) -> None:
        """Bloquea un usuario y recarga listas."""

        def task() -> dict[str, Any]:
            self.http_client.block_user(user_id)
            contacts = self.http_client.list_contacts()
            blocked = self.http_client.list_blocked_users()
            return {"contacts": contacts, "blocked": blocked}

        self._run_bg(task, "contacts.loaded")

    def submit_unblock_user(self, user_id: str) -> None:
        """Desbloquea un usuario y recarga listas."""

        def task() -> dict[str, Any]:
            self.http_client.unblock_user(user_id)
            contacts = self.http_client.list_contacts()
            blocked = self.http_client.list_blocked_users()
            return {"contacts": contacts, "blocked": blocked}

        self._run_bg(task, "contacts.loaded")

    def submit_load_conversations(self) -> None:
        """Carga la lista de conversaciones del usuario."""

        def task() -> dict[str, Any]:
            conversations = self.http_client.list_conversations()
            return {"conversations": conversations}

        self._run_bg(task, "conversations.loaded")

    def submit_create_conversation(self, *, participant_id: str, title: str = "") -> None:
        """Crea una conversacion nueva y recarga la lista."""

        def task() -> dict[str, Any]:
            created = self.http_client.create_conversation(
                participant_ids=[participant_id],
                title=title,
            )
            conversations = self.http_client.list_conversations()
            return {"created": created, "conversations": conversations}

        self._run_bg(task, "conversations.created")

    def submit_load_messages(self, conversation_id: str) -> None:
        """Carga el historial reciente de una conversacion."""

        def task() -> dict[str, Any]:
            messages = self.http_client.get_messages(conversation_id)
            return {"conversation_id": conversation_id, "messages": messages}

        self._run_bg(task, "messages.loaded")

    def submit_send_message(self, *, conversation_id: str, body: str) -> None:
        """Envia mensaje por HTTP (y notifica en UI); WS sincroniza en tiempo real."""

        def task() -> dict[str, Any]:
            msg = self.http_client.send_message(
                conversation_id=conversation_id,
                body=body,
            )
            return {"message": msg}

        self._run_bg(task, "message.sent")

    def submit_acknowledge(self, *, message_id: str, status: str) -> None:
        """Confirma entrega o lectura de un mensaje recibido."""

        def task() -> dict[str, Any]:
            self.http_client.acknowledge_delivery(message_id, status)
            return {"message_id": message_id, "status": status}

        self._run_bg(task, "message.acked")

    def submit_upload_file(self, *, conversation_id: str, file_path: Path) -> None:
        """Sube y cifra un archivo adjunto en la conversacion activa."""

        def task() -> dict[str, Any]:
            uploaded = self.http_client.upload_file(
                conversation_id=conversation_id,
                file_path=file_path,
            )
            return {"file": uploaded}

        self._run_bg(task, "file.uploaded")

    def submit_load_files(self, conversation_id: str) -> None:
        """Lista archivos adjuntos de una conversacion."""

        def task() -> dict[str, Any]:
            files = self.http_client.list_conversation_files(conversation_id)
            return {"conversation_id": conversation_id, "files": files}

        self._run_bg(task, "files.loaded")

    def submit_download_file(self, *, file_id: str, destination_path: Path) -> None:
        """Descarga un archivo descifrado en segundo plano."""

        def task() -> dict[str, Any]:
            saved = self.http_client.download_file(
                file_id=file_id,
                destination_path=destination_path,
            )
            return {"file_id": file_id, "path": str(saved)}

        self._run_bg(task, "file.downloaded")

    def _run_bg(
        self,
        fn: Callable[[], dict[str, Any]],
        success_event: str,
    ) -> None:
        """Ejecuta fn en ThreadPoolExecutor y publica resultado o error en event_queue."""

        def wrapper() -> None:
            try:
                payload = fn()
                self.event_queue.put(UIEvent(event_type=success_event, payload=payload))
            except GatewayApiError as exc:
                self.event_queue.put(
                    UIEvent(
                        event_type="api.error",
                        payload={
                            "code": exc.code,
                            "message": exc.message,
                            "correlation_id": exc.correlation_id,
                            "formatted": exc.format_for_user(),
                        },
                    )
                )
            except Exception as exc:
                self.event_queue.put(
                    UIEvent(
                        event_type="api.error",
                        payload={
                            "code": "CLIENT_INTERNAL_ERROR",
                            "message": f"Error inesperado en cliente: {type(exc).__name__}",
                            "correlation_id": "-",
                            "formatted": f"[CLIENT_INTERNAL_ERROR] {type(exc).__name__}",
                        },
                    )
                )

        self._executor.submit(wrapper)
