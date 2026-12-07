"""Pruebas de integracion HTTP y WebSocket con transporte simulado."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.api.dependencies import ServiceContainer
from app.main import create_app
from app.security.jwt_auth import JwtTokenVerifier
from tests.conftest import make_test_jwt


class FakeDatabaseClient:
    """Cliente simulado de DATABASE_SERVICE_P1 para pruebas ASGI."""

    def __init__(self) -> None:
        """Inicializa estado simulado de conversaciones y mensajes."""
        now = datetime.now(tz=UTC).isoformat().replace("+00:00", "Z")
        self.conversations = {
            "conv-int-1": {
                "conversation_id": "conv-int-1",
                "conversation_type": "DIRECT",
                "created_by": "user-1",
                "title": None,
                "retention_days": 365,
                "created_at_utc": now,
                "updated_at_utc": now,
                "participants": [
                    {"user_id": "user-1", "participant_role": "OWNER", "is_active": True},
                    {"user_id": "user-2", "participant_role": "MEMBER", "is_active": True},
                ],
            }
        }
        self.messages: dict[str, dict[str, object]] = {}

    async def create_conversation(self, payload: dict[str, object], correlation_id: str) -> dict[str, object]:
        """Simula creacion en DATABASE_SERVICE_P1."""
        now = datetime.now(tz=UTC).isoformat().replace("+00:00", "Z")
        cid = str(payload["conversation_id"])
        data = {
            **payload,
            "created_at_utc": now,
            "updated_at_utc": now,
            "participants": [
                {
                    "user_id": uid,
                    "participant_role": "OWNER" if uid == payload["created_by"] else "MEMBER",
                    "is_active": True,
                }
                for uid in payload["participant_ids"]  # type: ignore[index]
            ],
        }
        self.conversations[cid] = data
        return data

    async def list_conversations(self, user_id: str, limit: int, offset: int, correlation_id: str) -> dict[str, object]:
        """Simula listado de conversaciones."""
        items = [
            c
            for c in self.conversations.values()
            if any(p["user_id"] == user_id for p in c["participants"])  # type: ignore[index]
        ]
        return {"conversations": items[offset : offset + limit]}

    async def get_conversation(self, conversation_id: str, correlation_id: str) -> dict[str, object] | None:
        """Simula lectura de conversacion."""
        return self.conversations.get(conversation_id)

    async def check_user_block(self, sender_id: str, recipient_id: str, correlation_id: str) -> bool:
        """Sin bloqueos en escenario base."""
        return False

    async def get_message_by_idempotency(
        self, conversation_id: str, sender_id: str, client_message_id: str, correlation_id: str
    ) -> dict[str, object] | None:
        """Busca por client_message_id."""
        for msg in self.messages.values():
            if (
                msg["conversation_id"] == conversation_id
                and msg["sender_id"] == sender_id
                and msg["client_message_id"] == client_message_id
            ):
                return msg
        return None

    async def create_message(self, payload: dict[str, object], correlation_id: str) -> tuple[int, dict[str, object]]:
        """Persiste mensaje simulado."""
        mid = str(payload["message_id"])
        self.messages[mid] = payload
        return 201, payload

    async def get_message(self, message_id: str, correlation_id: str) -> dict[str, object] | None:
        """Obtiene mensaje por ID."""
        return self.messages.get(message_id)

    async def update_delivery_status(self, message_id: str, payload: dict[str, object], correlation_id: str) -> dict[str, object]:
        """Actualiza recibo simulado."""
        now = datetime.now(tz=UTC).isoformat().replace("+00:00", "Z")
        return {
            "message_id": message_id,
            "recipient_user_id": payload["recipient_user_id"],
            "status": payload["status"],
            "delivered_at_utc": now,
            "read_at_utc": now if payload["status"] == "READ" else None,
            "updated_at_utc": now,
        }

    async def check_ready(self, correlation_id: str | None = None) -> bool:
        """Simula dependencia sana."""
        return True

    async def close(self) -> None:
        """Libera recursos simulados."""
        self.messages.clear()


class FakeEncryptionClient:
    """Stub HTTP de ENCRYPTION_SERVICE_P1."""

    async def encrypt_message_payload(
        self, plaintext: str, conversation_id: str, sender_id: str, correlation_id: str
    ):
        """Devuelve objeto cifrado simulado."""
        from app.domain.value_objects import EncryptedMessageBlob

        return EncryptedMessageBlob(
            encrypted_payload=f"cipher:{conversation_id}:{len(plaintext)}",
            encryption_key_version="v1",
        )

    async def check_ready(self, correlation_id: str | None = None) -> bool:
        """Simula dependencia sana."""
        return True

    async def close(self) -> None:
        """Cierre no operativo para stub."""
        return None


class FakeAuditClient:
    """Stub HTTP de AUDIT_SERVICE_P1."""

    async def record_event(self, **kwargs: object) -> None:
        """Registra evento sin salida externa."""
        return None

    async def check_ready(self, correlation_id: str | None = None) -> bool:
        """Simula dependencia sana."""
        return True

    async def close(self) -> None:
        """Cierre no operativo para stub."""
        return None


def test_http_endpoints_and_metrics(test_settings, test_jwt_secret) -> None:
    """Verifica /health/live, envio de mensaje con 10 campos obligatorios y /metrics."""
    app = create_app(test_settings)
    with TestClient(app) as client:
        fake_db = FakeDatabaseClient()
        container: ServiceContainer = app.state.container
        container.db_client = fake_db  # type: ignore[assignment]
        container.encryption_client = FakeEncryptionClient()  # type: ignore[assignment]
        container.audit_client = FakeAuditClient()  # type: ignore[assignment]
        container.jwt_verifier = JwtTokenVerifier(test_settings)
        container.conversation_service._conversation_repo._db_client = fake_db  # type: ignore[attr-defined]
        container.message_service._conversation_repo._db_client = fake_db  # type: ignore[attr-defined]
        container.message_service._message_repo._db_client = fake_db  # type: ignore[attr-defined]
        container.message_service._encryption_client = container.encryption_client
        container.message_service._audit_client = container.audit_client

        live_resp = client.get("/health/live")
        assert live_resp.status_code == 200

        token = make_test_jwt("user-1", test_jwt_secret)
        send_resp = client.post(
            "/api/v1/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "conversation_id": "conv-int-1",
                "client_message_id": "cmsg-int-1",
                "content": "Mensaje de prueba integrada",
            },
        )
        assert send_resp.status_code == 201
        body = send_resp.json()
        msg = body["message"]
        required_fields = {
            "message_id",
            "client_message_id",
            "conversation_id",
            "sender_id",
            "encrypted_payload",
            "encryption_key_version",
            "created_at",
            "server_received_at",
            "status",
            "correlation_id",
        }
        assert required_fields.issubset(msg.keys())

        metrics_resp = client.get("/metrics")
        assert metrics_resp.status_code == 200
        assert "messages_processed_total" in metrics_resp.text
        assert "active_websockets" in metrics_resp.text
