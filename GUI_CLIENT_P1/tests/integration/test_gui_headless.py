"""Pruebas headless del controlador, GatewayHttpClient y cola de eventos UI."""

from __future__ import annotations

import logging
import time

import httpx
import pytest

from app.controller.app_controller import AppController
from app.models.schemas import GatewayApiError
from app.network.gateway_http import GatewayHttpClient
from app.security.token_store import SecureTokenStore
from app.settings import Settings


def test_http_client_login_refresh_and_normalized_error(gui_settings: Settings) -> None:
    """Verifica login, auto-refresh tras 401, mensajeria y parsing de error normalizado."""
    token_store = SecureTokenStore("test_gui", prefer_keyring=False)
    state = {"contacts_calls": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(
                200,
                json={
                    "access_token": "acc-1",
                    "refresh_token": "ref-1",
                    "user": {"user_id": "u-1", "username": "alice", "role": "USER"},
                },
            )
        if request.url.path == "/api/v1/auth/refresh":
            return httpx.Response(
                200,
                json={"access_token": "acc-2", "refresh_token": "ref-2"},
            )
        if request.url.path == "/api/v1/contacts":
            state["contacts_calls"] += 1
            if state["contacts_calls"] == 1:
                return httpx.Response(
                    401,
                    json={
                        "error": {
                            "code": "TOKEN_EXPIRED",
                            "message": "expired",
                            "correlation_id": "cid-1",
                            "details": [],
                        }
                    },
                )
            assert request.headers["Authorization"] == "Bearer acc-2"
            return httpx.Response(
                200,
                json={"contacts": [{"user_id": "u-2", "username": "bob", "display_name": "Bob"}]},
            )
        if request.url.path == "/api/v1/messages":
            return httpx.Response(
                403,
                json={
                    "error": {
                        "code": "USER_BLOCKED",
                        "message": "No puede enviar mensajes a este usuario.",
                        "correlation_id": "cid-block-99",
                        "details": [],
                    }
                },
            )
        return httpx.Response(200, json={})

    raw_client = httpx.Client(transport=httpx.MockTransport(handler))
    http_client = GatewayHttpClient(
        base_url=gui_settings.GATEWAY_BASE_URL,
        token_store=token_store,
        logger=logging.getLogger("test_gui_http"),
        http_client=raw_client,
    )

    session = http_client.login(username="alice", password="valid-test-password")
    assert session.username == "alice"

    contacts = http_client.list_contacts()
    assert len(contacts) == 1
    assert contacts[0].username == "bob"

    with pytest.raises(GatewayApiError) as exc_info:
        http_client.send_message(conversation_id="c-1", body="hola")
    assert exc_info.value.code == "USER_BLOCKED"
    assert "cid-block-99" in exc_info.value.format_for_user()


def test_headless_controller_background_worker_emits_ui_events(gui_settings: Settings) -> None:
    """Prueba ejecucion no bloqueante del controlador hacia queue.Queue sin display X11."""
    token_store = SecureTokenStore("test_ctrl", prefer_keyring=False)
    raw_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json={"conversations": [{"conversation_id": "c-1", "title": "General"}]},
            )
        )
    )
    http_client = GatewayHttpClient(
        base_url=gui_settings.GATEWAY_BASE_URL,
        token_store=token_store,
        logger=logging.getLogger("test_ctrl"),
        http_client=raw_client,
    )
    token_store.save_tokens(username="alice", access_token="acc", refresh_token="ref")

    controller = AppController(
        settings=gui_settings,
        logger=logging.getLogger("test_ctrl"),
        token_store=token_store,
        http_client=http_client,
    )
    try:
        controller.submit_load_conversations()
        deadline = time.monotonic() + 2.0
        event = None
        while time.monotonic() < deadline:
            if not controller.event_queue.empty():
                event = controller.event_queue.get_nowait()
                break
            time.sleep(0.01)
        assert event is not None
        assert event.event_type == "conversations.loaded"
        assert event.payload["conversations"][0].title == "General"
    finally:
        controller.shutdown()
