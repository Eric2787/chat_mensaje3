"""Cliente WebSocket WSS en segundo plano con reconexion backoff + full jitter."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import inspect
import json
import logging
import queue
import ssl
import threading
import uuid
from typing import Any

import websockets
from websockets.exceptions import WebSocketException

from app.logging_config import log_event
from app.models.schemas import UIEvent
from app.network.backoff import compute_full_jitter_delay
from app.security.token_store import SecureTokenStore


class GatewayWebSocketClient:
    """Mantiene conexion WS/WSS persistente en un hilo daemon sin bloquear Tkinter."""

    def __init__(
        self,
        *,
        ws_url: str,
        token_store: SecureTokenStore,
        event_queue: queue.Queue[UIEvent],
        ssl_context: ssl.SSLContext,
        logger: logging.Logger,
        reconnect_base_seconds: float = 0.5,
        reconnect_max_seconds: float = 30.0,
        heartbeat_seconds: float = 20.0,
    ) -> None:
        """Inicializa parametros de conexion, TLS y reconexion."""
        self._ws_url = ws_url
        self._token_store = token_store
        self._event_queue = event_queue
        self._ssl_context = ssl_context
        self._logger = logger
        self._reconnect_base = reconnect_base_seconds
        self._reconnect_max = reconnect_max_seconds
        self._heartbeat = heartbeat_seconds

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._outbound_queue: asyncio.Queue[str] | None = None

    def update_endpoint(self, ws_url: str, ssl_context: ssl.SSLContext) -> None:
        """Actualiza URL WSS y contexto SSL para futuras conexiones."""
        self._ws_url = ws_url
        self._ssl_context = ssl_context

    def start(self) -> None:
        """Inicia el hilo daemon de WebSocket si no esta activo."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_thread,
            name="gateway-ws-worker",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Detiene limpiamente el bucle WebSocket y espera su cierre breve."""
        self._stop_event.set()
        if self._loop is not None and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._cancel_pending_tasks)
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._emit_status("Disconnected")

    def send_frame(self, payload: dict[str, Any]) -> bool:
        """Encola un frame JSON saliente hacia el Gateway de forma thread-safe."""
        if self._loop is None or not self._loop.is_running() or self._outbound_queue is None:
            return False
        serialized = json.dumps(payload, ensure_ascii=False)
        self._loop.call_soon_threadsafe(self._outbound_queue.put_nowait, serialized)
        return True

    def _cancel_pending_tasks(self) -> None:
        """Cancela tareas pendientes dentro del loop asyncio."""
        if self._loop is None:
            return
        for task in asyncio.all_tasks(self._loop):
            task.cancel()

    def _run_thread(self) -> None:
        """Punto de entrada del hilo daemon con su propio event loop asyncio."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._outbound_queue = asyncio.Queue()
        try:
            self._loop.run_until_complete(self._connection_loop())
        except asyncio.CancelledError:
            self._emit_status("Disconnected")
        finally:
            self._loop.close()
            self._loop = None
            self._outbound_queue = None

    async def _connection_loop(self) -> None:
        """Conecta y reconecta con backoff exponencial + full jitter mientras siga activo."""
        attempt = 0
        while not self._stop_event.is_set():
            actor_headers = self._token_store.get_actor_headers()
            token = self._token_store.get_access_token()
            if not actor_headers and not token:
                self._emit_status("Disconnected")
                await asyncio.sleep(0.5)
                continue

            self._emit_status("Connecting" if attempt == 0 else "Reconnecting")
            headers: dict[str, str] = {"X-Correlation-ID": str(uuid.uuid4())}
            headers.update(actor_headers)
            if token and not actor_headers:
                headers["Authorization"] = f"Bearer {token}"
            params = inspect.signature(websockets.connect).parameters
            headers_kwarg = "additional_headers" if "additional_headers" in params else "extra_headers"
            connect_kwargs: dict[str, Any] = {
                headers_kwarg: headers,
                "ping_interval": self._heartbeat,
                "open_timeout": 8.0,
            }
            if self._ws_url.startswith("wss://"):
                connect_kwargs["ssl"] = self._ssl_context

            try:
                async with websockets.connect(self._ws_url, **connect_kwargs) as ws:
                    attempt = 0
                    self._emit_status("Connected")
                    log_event(
                        self._logger,
                        logging.INFO,
                        "gui_ws_connected",
                        "Conexion WebSocket establecida con Gateway",
                        method="WS",
                        path="/ws/chat",
                        status_code=101,
                        result="ok",
                    )
                    await self._pump_frames(ws)
            except asyncio.CancelledError:
                break
            except (OSError, TimeoutError, WebSocketException) as exc:
                if self._stop_event.is_set():
                    break
                delay = compute_full_jitter_delay(
                    attempt,
                    base_seconds=self._reconnect_base,
                    max_seconds=self._reconnect_max,
                )
                attempt += 1
                self._emit_status(f"Reconnecting ({delay:.1f}s)")
                log_event(
                    self._logger,
                    logging.WARNING,
                    "gui_ws_reconnect_scheduled",
                    f"Desconexion WS ({type(exc).__name__}); reintento en {delay:.2f}s",
                    method="WS",
                    path="/ws/chat",
                    result="retry",
                    extra_fields={"attempt": attempt, "delay_seconds": round(delay, 3)},
                )
                await asyncio.sleep(delay)

    async def _pump_frames(self, ws: Any) -> None:
        """Envia y recibe frames en paralelo sobre la conexion activa."""
        assert self._outbound_queue is not None

        async def receiver() -> None:
            async for raw in ws:
                self._handle_incoming_frame(raw)

        async def sender() -> None:
            assert self._outbound_queue is not None
            while not self._stop_event.is_set():
                data = await self._outbound_queue.get()
                await ws.send(data)

        recv_task = asyncio.create_task(receiver())
        send_task = asyncio.create_task(sender())
        done, pending = await asyncio.wait(
            [recv_task, send_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
        for task in done:
            exc = task.exception()
            if exc is not None:
                raise exc

    def _handle_incoming_frame(self, raw: str | bytes) -> None:
        """Parsea frames JSON entrantes y los publica en la cola segura de UI."""
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return
        if not isinstance(payload, dict):
            return
        event_type = str(payload.get("type") or payload.get("event") or "ws.event")
        if event_type == "ping":
            self.send_frame({"type": "pong", "timestamp_utc": datetime.now(UTC).isoformat()})
            return
        if event_type in {"pong", "connected"}:
            return
        self._event_queue.put(UIEvent(event_type=event_type, payload=payload))

    def _emit_status(self, status_text: str) -> None:
        """Publica el estado de conexion WebSocket hacia la interfaz."""
        self._event_queue.put(
            UIEvent(event_type="ws.status", payload={"status": status_text})
        )
